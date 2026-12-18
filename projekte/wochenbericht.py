"""Wochenbericht: Änderungen der letzten 7 Tage in ausgewählten Projekten (ab Planer:in).

Webansicht und E-Mail entstehen bei jedem Aufbau neu aus dem Änderungsprotokoll (``kern.Protokolleintrag``),
Momentaufnahmen gibt es nicht. Gespeichert werden nur die Einstellungen (``projekte.models.Wochenbericht``).
Rolle und Sichtbarkeit der Projekte werden bei jedem Aufbau neu geprüft: Projekte, die die Person nicht mehr
sehen darf, und archivierte Projekte fallen heraus.

Die E-Mail verschickt der Dienst ``mails_versenden`` an den gewählten Wochentagen ab 6:00 Uhr (Ortszeit des
Servers), immer über die letzten 7 Tage; bei mehreren Wochentagen überschneiden sich die Berichte gewollt.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import formats, timezone, translation
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from kern import rechte
from kern.models import Protokolleintrag
from kern.protokoll import KONTEXT
from zusammenarbeit import mail

from .models import Aufgabe, Projekt, Status, Wochenbericht

TAGE = 7
VERSAND_UHRZEIT = time(6, 0)
# Kürzel der Wochentage für die Einstellungsseite, 0 = Montag wie datetime.weekday()
# Farbpunkt der Projekte in der E-Mail (ohne Stylesheet): Werte wie --pf-*-bar in frontend/src/styles/app.css
MAILFARBEN = {"bernstein": "#e69f00", "blau": "#0072b2", "gruen": "#a6d96a", "violett": "#cc79a7", "rot": "#d55e00",
              "petrol": "#3f8a83", "oliv": "#e8d83a", "grau": "#4a504c"}
WOCHENTAGE = [gettext_lazy("Mo"), gettext_lazy("Di"), gettext_lazy("Mi"), gettext_lazy("Do"), gettext_lazy("Fr"),
              gettext_lazy("Sa"), gettext_lazy("So")]


def darf_wochenbericht(konto):
    """Einstellungen, Webansicht und Versand: ab Planer:in."""
    return rechte.darf_planen(konto)


def sichtbare_projekte(konto):
    """Aktive Projekte, die ``konto`` sehen kann (wie die Navigation): alle ab Planer:in, sonst die eigenen."""
    projekte = Projekt.objects.aktiv()
    if not rechte.darf_projekte_verwalten(konto):
        projekte = projekte.mit_mitglied(konto.person)
    return projekte.order_by(*Projekt._meta.ordering)


def einstellung(konto):
    """Gespeicherte Einstellungen oder ungespeicherte Vorgabe (Bericht aus)."""
    return Wochenbericht.objects.filter(konto=konto).first() or Wochenbericht(konto=konto)


def eingeschaltet(konto):
    """Menüpunkt und Webansicht: Bericht eingeschaltet und Rolle ab Planer:in."""
    return darf_wochenbericht(konto) and Wochenbericht.objects.filter(konto=konto, aktiv=True).exists()


def gewaehlte_ids(einst, sichtbar_ids):
    """IDs der Projekte im Bericht: gewählte und, mit ``neue_projekte``, alle seit dem letzten Speichern der
    Auswahl sichtbar gewordenen, jeweils nur solange sichtbar."""
    if einst.pk is None:
        return set(sichtbar_ids) if einst.neue_projekte else set()
    gewaehlt = set(einst.projekte.values_list("pk", flat=True))
    if einst.neue_projekte:
        gewaehlt |= set(sichtbar_ids) - set(einst.bekannte_projekte.values_list("pk", flat=True))
    return gewaehlt & set(sichtbar_ids)


def auswahl_speichern(einst, ids, sichtbar_ids):
    """Neue Auswahl unter den sichtbaren Projekten. Gewählte Projekte, die gerade nicht sichtbar sind, bleiben
    gewählt; alle sichtbaren gelten danach als bekannt (nicht mehr „neu“)."""
    sichtbar_ids = set(sichtbar_ids)
    bisher = set(einst.projekte.values_list("pk", flat=True))
    bekannt = set(einst.bekannte_projekte.values_list("pk", flat=True))
    einst.projekte.set((bisher - sichtbar_ids) | (set(ids) & sichtbar_ids))
    einst.bekannte_projekte.set(bekannt | sichtbar_ids)


# ---------- Bericht berechnen ----------

@dataclass
class Zeile:
    """Eine Zeile des Berichts. ``aufgabe`` fehlt bei gelöschten Aufgaben (dann kein Link)."""

    titel: str
    projekt: Projekt
    pfad: list
    zeitpunkt: datetime | None = None
    akteur: object = None
    aufgabe: Aufgabe | None = None
    vorher: date | None = None  # Verschoben: erste Fälligkeit vorher
    nachher: date | None = None  # Verschoben: Fälligkeit nach der letzten Verschiebung
    anzahl: int = 0  # Verschoben: Zahl der Verschiebungen im Zeitraum
    seit_tagen: int = 0  # Überfällig
    erledigt_am: datetime | None = None  # Wieder geöffnet: wann es zuvor erledigt war

    @property
    def breadcrumb(self):
        return " / ".join([self.projekt.name, *self.pfad])

    @property
    def url(self):
        return self.aufgabe.get_absolute_url() if self.aufgabe else ""


# Reihenfolge der Abschnitte und Kacheln: (Schlüssel, Titel, Kachel-Beschriftung)
ABSCHNITTE = [
    ("erledigt", gettext_lazy("Erledigt"), gettext_lazy("erledigt")),
    ("neu", gettext_lazy("Neu angelegt"), gettext_lazy("neu angelegt")),
    ("ueberfaellig", gettext_lazy("Überfällig"), gettext_lazy("überfällig")),
    ("verschoben", gettext_lazy("Verschobene Fälligkeiten"), gettext_lazy("verschoben")),
    ("wieder", gettext_lazy("Wieder geöffnet"), gettext_lazy("wieder geöffnet")),
    ("geloescht", gettext_lazy("Gelöscht"), gettext_lazy("gelöscht")),
]
# Ereignisse im Zeitraum; „Überfällig“ ist ein Zustand und zählt nicht als Änderung
EREIGNISSE = ("erledigt", "neu", "verschoben", "wieder", "geloescht")


@dataclass
class Bericht:
    beginn: datetime
    ende: datetime
    projekte: list
    erledigt: list = field(default_factory=list)
    neu: list = field(default_factory=list)
    ueberfaellig: list = field(default_factory=list)
    verschoben: list | None = field(default_factory=list)  # None: per Filter abgeschaltet
    wieder: list = field(default_factory=list)
    geloescht: list = field(default_factory=list)

    @property
    def hat_aenderungen(self):
        return any(getattr(self, s) for s in EREIGNISSE)

    @property
    def abschnitte(self):
        """Abschnitte in fester Reihenfolge, abgeschaltete fehlen: dicts mit schluessel, titel, kachel, zeilen."""
        return [{"schluessel": s, "titel": titel, "kachel": kachel, "zeilen": getattr(self, s)}
                for s, titel, kachel in ABSCHNITTE if getattr(self, s) is not None]


def _status_erledigt(wert, erledigt_ids):
    """Status aus dem Protokoll (``{"id", "name"}``) als erledigt/offen; None, wenn unbekannt."""
    if isinstance(wert, dict) and wert.get("id") in erledigt_ids[0] | erledigt_ids[1]:
        return wert["id"] in erledigt_ids[1]
    return None


def _pfade(aufgaben):
    """Titel der Hauptaufgaben über jeder Aufgabe, von oben nach unten (wie ``Aufgabe.vorfahren``), mit wenigen
    Abfragen für alle zusammen."""
    titel, eltern = {}, {}
    offen = {a.eltern_id for a in aufgaben if a.eltern_id}
    while offen:
        neu = list(Aufgabe.objects.filter(pk__in=offen).values_list("pk", "titel", "eltern_id"))
        for pk, t, e in neu:
            titel[pk], eltern[pk] = t, e
        offen = {e for _pk, _t, e in neu if e and e not in titel}
    pfade = {}
    for a in aufgaben:
        kette, pk = [], a.eltern_id
        while pk in titel:
            kette.append(titel[pk])
            pk = eltern[pk]
        pfade[a.pk] = kette[::-1]
    return pfade


def _als_datum(wert):
    """Fälligkeit aus dem Protokoll (ISO-Text) als ``date``; None, wenn leer oder unlesbar."""
    try:
        return date.fromisoformat(str(wert)[:10]) if wert else None
    except ValueError:
        return None


def _kontext(eintrag, schluessel):
    wert = (eintrag.daten.get(KONTEXT) or {}).get(schluessel)
    return wert if isinstance(wert, dict) else {}


def bericht(einst, jetzt=None):
    """Bericht über die letzten 7 Tage bis ``jetzt`` für die Einstellungen ``einst``."""
    jetzt = jetzt or timezone.now()
    beginn = jetzt - timedelta(days=TAGE)
    heute = timezone.localdate(jetzt)
    sichtbar = list(sichtbare_projekte(einst.konto)) if darf_wochenbericht(einst.konto) else []
    ids = gewaehlte_ids(einst, {p.pk for p in sichtbar})
    projekte = [p for p in sichtbar if p.pk in ids]
    projekt_nach_id = {p.pk: p for p in projekte}
    rang = {p.pk: i for i, p in enumerate(projekte)}
    b = Bericht(beginn=beginn, ende=jetzt, projekte=projekte, verschoben=[] if einst.verschobene else None)
    if not projekte:
        return b

    eintraege = list(
        Protokolleintrag.objects.filter(objekt_typ="aufgabe", aktion__in=["angelegt", "geaendert", "geloescht"],
                                        zeitpunkt__gt=beginn, zeitpunkt__lte=jetzt)
        # Einträge ohne Kontext stammen aus der Zeit, bevor das Protokoll das Projekt festhielt
        .filter(Q(daten__kontext__projekt__id__in=list(ids)) | ~Q(daten__has_key=KONTEXT))
        .select_related("akteur__konto").order_by("zeitpunkt", "id"))
    aufgaben = {a.pk: a for a in Aufgabe.objects.filter(pk__in={e.aufgabe_id for e in eintraege}, projekt_id__in=ids)
                .select_related("status", "verantwortlich__konto")}
    status = (set(Status.objects.filter(ist_erledigt=False).values_list("pk", flat=True)),
              set(Status.objects.filter(ist_erledigt=True).values_list("pk", flat=True)))

    angelegt, erledigt, wieder, verschiebungen, geloescht = {}, {}, {}, {}, []
    for e in eintraege:
        if e.aktion == "geloescht":
            geloescht.append(e)
            continue
        if e.aufgabe_id not in aufgaben:  # gelöscht, anderes oder nicht gewähltes Projekt
            continue
        if e.aktion == "angelegt":
            angelegt.setdefault(e.aufgabe_id, e)
            continue
        if isinstance(e.daten.get("status"), list) and len(e.daten["status"]) == 2:
            alt, neu = (_status_erledigt(w, status) for w in e.daten["status"])
            if alt is False and neu is True:
                erledigt[e.aufgabe_id] = e  # jeweils das letzte Abhaken bzw. Wieder-Öffnen
            elif alt is True and neu is False:
                wieder[e.aufgabe_id] = e
        faellig = e.daten.get("faellig_am")
        if isinstance(faellig, list) and len(faellig) == 2 and faellig[0] and faellig[0] != faellig[1]:
            verschiebungen.setdefault(e.aufgabe_id, []).append(e)

    def passt(aufgabe):
        return einst.unteraufgaben or not aufgabe.eltern_id

    pfade = _pfade(list(aufgaben.values()))

    def zeile(aufgabe, eintrag=None, **werte):
        return Zeile(titel=aufgabe.titel, projekt=projekt_nach_id[aufgabe.projekt_id], pfad=pfade.get(aufgabe.pk, []),
                     aufgabe=aufgabe, zeitpunkt=eintrag.zeitpunkt if eintrag else None,
                     akteur=eintrag.akteur if eintrag else None, **werte)

    # Erledigt und wieder geöffnet: nur, wenn das der Stand jetzt ist
    b.erledigt = [zeile(aufgaben[pk], e) for pk, e in erledigt.items()
                  if aufgaben[pk].status.ist_erledigt and passt(aufgaben[pk])]
    b.neu = [zeile(aufgaben[pk], e) for pk, e in angelegt.items() if passt(aufgaben[pk])]
    if b.verschoben is not None:
        for pk, liste in verschiebungen.items():
            if not passt(aufgaben[pk]):
                continue
            b.verschoben.append(zeile(aufgaben[pk], liste[-1], vorher=_als_datum(liste[0].daten["faellig_am"][0]),
                                      nachher=_als_datum(liste[-1].daten["faellig_am"][1]), anzahl=len(liste)))
    wieder = {pk: e for pk, e in wieder.items() if not aufgaben[pk].status.ist_erledigt and passt(aufgaben[pk])}
    zuvor = _zuvor_erledigt(wieder, status)
    b.wieder = [zeile(aufgaben[pk], e, erledigt_am=zuvor.get(pk)) for pk, e in wieder.items()]
    b.geloescht = _geloeschte(geloescht, projekt_nach_id, einst.unteraufgaben)

    ueberfaellig = list(Aufgabe.objects.filter(projekt_id__in=ids, status__ist_erledigt=False, faellig_am__lt=heute)
                        .select_related("status", "verantwortlich__konto"))
    if not einst.unteraufgaben:
        ueberfaellig = [a for a in ueberfaellig if not a.eltern_id]
    pfade.update(_pfade(ueberfaellig))
    b.ueberfaellig = sorted((zeile(a, seit_tagen=(heute - a.faellig_am).days) for a in ueberfaellig),
                            key=lambda z: (rang[z.projekt.pk], z.aufgabe.faellig_am, z.titel.lower()))

    # Innerhalb eines Abschnitts nach Projekt, dann Zeitpunkt (neueste zuerst)
    for s in ("erledigt", "neu", "verschoben", "wieder", "geloescht"):
        zeilen = getattr(b, s)
        if zeilen:
            zeilen.sort(key=lambda z: (rang[z.projekt.pk], -z.zeitpunkt.timestamp(), z.titel.lower()))
    return b


def _zuvor_erledigt(wieder, status):
    """Zu jeder wieder geöffneten Aufgabe der Zeitpunkt des letzten Abhakens davor (auch vor dem Zeitraum)."""
    if not wieder:
        return {}
    ergebnis = {}
    for e in (Protokolleintrag.objects.filter(objekt_typ="aufgabe", aktion="geaendert", aufgabe_id__in=list(wieder),
                                              daten__has_key="status").order_by("zeitpunkt", "id")):
        werte = e.daten["status"]
        if not (isinstance(werte, list) and len(werte) == 2):
            continue
        alt, neu = (_status_erledigt(w, status) for w in werte)
        if alt is False and neu is True and e.zeitpunkt < wieder[e.aufgabe_id].zeitpunkt:
            ergebnis[e.aufgabe_id] = e.zeitpunkt
    return ergebnis


def _geloeschte(eintraege, projekt_nach_id, unteraufgaben):
    """Gelöschte Aufgaben aus dem Protokoll: Titel, Projekt und Pfad stehen im Eintrag selbst."""
    zeilen = []
    ohne_pfad = {e.aufgabe_id for e in eintraege if "pfad" not in e.daten}
    # Ältere Einträge ohne Pfad: Unteraufgabe war es, wenn die Hauptaufgabe einen Eintrag dazu bekam
    unter = set(Protokolleintrag.objects.filter(objekt_typ="unteraufgabe", aktion="geloescht", objekt_id__in=ohne_pfad)
                .values_list("objekt_id", flat=True)) if ohne_pfad else set()
    for e in eintraege:
        projekt = projekt_nach_id.get(_kontext(e, "projekt").get("id"))
        if projekt is None:
            continue
        pfad = e.daten.get("pfad") if isinstance(e.daten.get("pfad"), list) else []
        if not unteraufgaben and (pfad or e.aufgabe_id in unter):
            continue
        zeilen.append(Zeile(titel=e.daten.get("titel") or _kontext(e, "aufgabe").get("name", ""), projekt=projekt,
                            pfad=[str(t) for t in pfad], zeitpunkt=e.zeitpunkt, akteur=e.akteur))
    return zeilen


# ---------- E-Mail ----------

def zeitraum_kurz(b):
    """„10.–17.12.“, über Monats- oder Jahresgrenzen „28.11.–5.12.“ bzw. „28.12.2026–4.1.2027“."""
    von, bis = timezone.localdate(b.beginn), timezone.localdate(b.ende)
    if von.year != bis.year:
        return f"{formats.date_format(von, 'j.n.Y')}–{formats.date_format(bis, 'j.n.Y')}"
    if von.month != bis.month:
        return f"{formats.date_format(von, 'j.n.')}–{formats.date_format(bis, 'j.n.')}"
    return f"{von.day}.–{formats.date_format(bis, 'j.n.')}"


def betreff(b):
    """Kurzfassung, z. B. „Wochenbericht: 7 erledigt, 4 überfällig (10.–17.12.)“."""
    if b.hat_aenderungen:
        teile = [_("%(n)s erledigt") % {"n": len(b.erledigt)}]
    else:
        teile = [_("keine Änderungen")]
    if b.ueberfaellig or b.hat_aenderungen:
        teile.append(_("%(n)s überfällig") % {"n": len(b.ueberfaellig)})
    return _("Wochenbericht: %(kurz)s (%(zeitraum)s)") % {"kurz": ", ".join(teile), "zeitraum": zeitraum_kurz(b)}


def _datum(wert, mit_zeit=True):
    if wert is None:
        return ""
    if isinstance(wert, datetime):
        return formats.date_format(timezone.localtime(wert), "D d.m. H:i" if mit_zeit else "d.m.")
    heute = timezone.localdate()
    return formats.date_format(wert, "d.m." if wert.year == heute.year else "d.m.Y")


def _zeile_text(schluessel, z):
    """Zeile unter dem Titel: Pfad, Person, Datum (Text und HTML der E-Mail)."""
    teile = [z.breadcrumb]
    if schluessel == "neu":
        teile.append(z.aufgabe.verantwortlich.anzeigename if z.aufgabe.verantwortlich else _("nicht zugewiesen"))
        teile.append(_("fällig %(datum)s") % {"datum": _datum(z.aufgabe.faellig_am)} if z.aufgabe.faellig_am
                     else _("ohne Fälligkeit"))
    elif schluessel == "ueberfaellig":
        teile.append(z.aufgabe.verantwortlich.anzeigename if z.aufgabe.verantwortlich else _("nicht zugewiesen"))
        teile.append(_("fällig %(datum)s") % {"datum": _datum(z.aufgabe.faellig_am)})
    elif schluessel == "verschoben":
        teile.append(f"{_datum(z.vorher)} → {_datum(z.nachher) or '–'}")
        wer = z.akteur.anzeigename if z.akteur else _("System")
        teile.append(_("%(n)s× verschoben, zuletzt %(wer)s") % {"n": z.anzahl, "wer": wer} if z.anzahl > 1 else wer)
    else:
        teile.append(z.akteur.anzeigename if z.akteur else _("System"))
        teile.append(_datum(z.zeitpunkt))
    return teile


def mail_inhalt(b, konto):
    """Betreff, Text- und HTML-Teil der E-Mail in der Sprache von ``konto``."""
    with translation.override(konto.sprache):
        bericht_url = mail.absolute_url(reverse("wochenbericht"))
        einstellungen_url = mail.absolute_url(reverse("einst_wochenbericht"))
        abschnitte = [{**a, "zeilen": [{"z": z, "url": mail.absolute_url(z.url) if z.url else "",
                                        "farbe": MAILFARBEN.get(z.projekt.farbe, MAILFARBEN["grau"]),
                                        "teile": _zeile_text(a["schluessel"], z)} for z in a["zeilen"]]}
                      for a in b.abschnitte]
        zeitraum = (f"{formats.date_format(timezone.localdate(b.beginn), 'd.m.')} – "
                    f"{formats.date_format(timezone.localdate(b.ende), 'd.m.Y')}")
        titel = _("Wochenbericht")
        kopf = betreff(b)
        zeilen = [f"{titel} {zeitraum}", ""]
        if not b.hat_aenderungen:
            zeilen += [_("Keine Änderungen in den letzten 7 Tagen."),
                       _("Projekte & Filter anpassen: %(link)s") % {"link": einstellungen_url + "#projekte"}, ""]
        else:
            zeilen.append(" · ".join(f"{len(a['zeilen'])} {a['kachel']}" for a in abschnitte))
        for a in abschnitte:
            if not a["zeilen"] or (not b.hat_aenderungen and a["schluessel"] != "ueberfaellig"):
                continue
            zeilen += ["", f"{str(a['titel']).upper()} ({len(a['zeilen'])})"]
            for r in a["zeilen"]:
                zeilen.append(f"- {r['z'].titel}" + (" " + _("(gelöscht)") if not r["url"] else ""))
                zeilen.append("  " + " · ".join(r["teile"]))
                if r["url"]:
                    zeilen.append(f"  {r['url']}")
        zeilen += ["", _("Wochenbericht in Tagora öffnen: %(link)s") % {"link": bericht_url}, "", "-- ",
                   _("Projekte & Filter ändern: %(link)s") % {"link": einstellungen_url + "#projekte"},
                   _("Zustellung ändern: %(link)s") % {"link": einstellungen_url + "#zustellung"}]
        html = mail.html_mail(kopf, "mail/wochenbericht.html", titel=titel, zeitraum=zeitraum, bericht=b,
                              abschnitte=abschnitte, bericht_url=bericht_url, einstellungen_url=einstellungen_url)
        return kopf, "\n".join(zeilen), html


def versandtermin(jetzt):
    """Heutiger Versandzeitpunkt (6:00 Ortszeit des Servers) oder None, wenn er noch nicht erreicht ist."""
    lokal = timezone.localtime(jetzt)
    termin = lokal.replace(hour=VERSAND_UHRZEIT.hour, minute=VERSAND_UHRZEIT.minute, second=0, microsecond=0)
    return termin if lokal >= termin else None


def wochenberichte_versenden(jetzt=None):
    """Reiht die heute fälligen Wochenberichte in den Postausgang ein (Dienst ``mails_versenden``).

    Fällig: eingeschaltet mit E-Mail, heutiger Wochentag gewählt, 6:00 Uhr erreicht und heute noch nicht
    verschickt. Läuft der Dienst um 6:00 nicht, kommt der Bericht nach, sobald er wieder läuft (am selben Tag).
    Ist die Rolle unter Planer:in gesunken oder das Konto deaktiviert, geht nichts hinaus. Gibt die Zahl der
    eingereihten Berichte zurück."""
    if not mail.mail_aktiv():
        return 0
    jetzt = jetzt or timezone.now()
    termin = versandtermin(jetzt)
    if termin is None:
        return 0
    anzahl = 0
    with transaction.atomic():
        faellig = (Wochenbericht.objects.select_for_update(skip_locked=True, of=("self",))
                   .filter(aktiv=True, mail=True, wochentage__contains=[termin.weekday()])
                   .filter(Q(letzter_versand__isnull=True) | Q(letzter_versand__lt=termin))
                   .select_related("konto__person"))
        for einst in faellig:
            konto = einst.konto
            if not konto.is_active or konto.email_entfernt or not darf_wochenbericht(konto):
                continue
            kopf, text, html = mail_inhalt(bericht(einst, jetzt), konto)
            mail.wochenbericht_einreihen(konto, kopf, text, html)
            einst.letzter_versand = jetzt
            einst.save(update_fields=["letzter_versand"])
            anzahl += 1
    return anzahl
