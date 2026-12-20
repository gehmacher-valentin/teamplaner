"""Einstellungsbereich: ein Rahmen mit Unternavigation für persönliche Einstellungen, Team und System.

Jede Seite steht nur in der Unternavigation, wenn das Konto sie öffnen darf; geprüft wird zusätzlich
in jeder View. Kleine Einstellungen speichern sofort per HTMX, Rückmeldung als Toast.
"""

import json
from datetime import date

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Max, ProtectedError, Sum
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext
from django.views.decorators.http import require_POST

from gantt import rechte as gantt_rechte
from kern import raeume, rechte, zwei_faktor
from kern.freigaben import BEARBEITEN, SEHEN, effektive_zusammenfassung
from kern.freigaben import konten as alle_konten
from kern.hilfen import als_zahl, einstellungsseite, erfordert
from kern.models import Bereich, Farbschema, Gewerk, Raum, Rolle, Systemeinstellungen
from kern.protokoll import aenderungen, protokollieren
from notizen.models import Notiz, NotizAnhang, Ordner
from notizen.rechte import verwaiste_ordner
from planung.kalender import gesetzliche_feiertage, neue_freie_tage, zeitraeume
from planung.models import FreierTag, FreigabeStufe
from projekte import wochenbericht as wb
from projekte.models import Aufgabe, Status, Statusfarbe, Wochenbericht
from projekte.wochenbericht import darf_wochenbericht
from zusammenarbeit import mailverlauf, push
from zusammenarbeit.mail import (
    KATEGORIEN,
    MAX_VERSUCHE,
    mail_aktiv,
    mail_eingerichtet,
    wartende_verwerfen,
)
from zusammenarbeit.models import MailStatus

from . import freigaben
from .forms import BereichForm, FreigabeStufeForm, GewerkForm, RaumForm, StatusForm


def _darf_personen(konto):
    return rechte.darf_platzhalter_verwalten(konto) or rechte.darf_konten_verwalten(konto)


def _darf_ansichten(konto):
    return rechte.darf_ansichten_verwalten(konto) or gantt_rechte.darf_verwalten(konto)


def _alle(konto):
    return True


# (Gruppe, Kennung, Beschriftung, URL-Name, Recht); die Reihenfolge ist die der Unternavigation
SEITEN = [
    ("persoenlich", "profil", gettext_lazy("Profil"), "einst_profil", _alle),
    ("persoenlich", "sicherheit", gettext_lazy("Anmeldung & Sicherheit"), "einst_sicherheit", _alle),
    ("persoenlich", "benachrichtigungen", gettext_lazy("Benachrichtigungen"), "einst_benachrichtigungen", _alle),
    ("persoenlich", "wochenbericht", gettext_lazy("Wochenbericht"), "einst_wochenbericht", darf_wochenbericht),
    ("persoenlich", "darstellung", gettext_lazy("Darstellung"), "einst_darstellung", _alle),
    ("team", "personen", gettext_lazy("Personen"), "einst_personen", _darf_personen),
    ("team", "ansichten", gettext_lazy("Ansichten & Freigaben"), "einst_ansichten", _darf_ansichten),
    ("team", "rollen", gettext_lazy("Rollen & Rechte"), "einst_rollen", rechte.darf_konten_verwalten),
    ("system", "allgemein", gettext_lazy("Allgemein"), "einst_allgemein", rechte.darf_systemeinstellungen),
    ("system", "mailversand", gettext_lazy("E-Mail-Versand"), "einst_mailversand", rechte.darf_systemeinstellungen),
    ("system", "listen", gettext_lazy("Listen"), "einst_listen", rechte.darf_systemeinstellungen),
    ("system", "kalender", gettext_lazy("Kalender"), "einst_kalender", rechte.darf_systemeinstellungen),
    ("system", "speicherplatz", gettext_lazy("Speicherplatz"), "einst_speicherplatz", rechte.darf_systemeinstellungen),
    ("system", "notizordner", gettext_lazy("Notizordner"), "einst_notizordner", rechte.darf_systemeinstellungen),
    ("ueber", "ueber", gettext_lazy("Über"), "einst_ueber", _alle),
]
GRUPPEN = {"persoenlich": gettext_lazy("Persönlich"), "team": gettext_lazy("Team"), "system": gettext_lazy("System"),
           "ueber": ""}


def _hinweis_notizordner():
    anzahl = verwaiste_ordner().count()
    return anzahl, ngettext("%(n)d Notizordner ohne verwaltende Person", "%(n)d Notizordner ohne verwaltende Person",
                            anzahl) % {"n": anzahl}


# Seiten mit Hinweis in der Unternavigation: Zahl und Text, nur wenn die Zahl nicht 0 ist (#141)
HINWEISE = {"notizordner": _hinweis_notizordner}


def unternavigation(konto, aktiv):
    """Gruppen mit den erlaubten Seiten; „Über“ steht ohne Titel unter einer Trennlinie am Ende."""
    gruppen = []
    for gruppe, kennung, beschriftung, url_name, recht in SEITEN:
        if not recht(konto):
            continue
        if not gruppen or gruppen[-1]["kennung"] != gruppe:
            gruppen.append({"kennung": gruppe, "titel": GRUPPEN[gruppe], "eintraege": []})
        anzahl, hinweis = HINWEISE[kennung]() if kennung in HINWEISE else (0, "")
        gruppen[-1]["eintraege"].append({"kennung": kennung, "beschriftung": beschriftung,
                                         "url": reverse(url_name), "aktiv": kennung == aktiv,
                                         "anzahl": anzahl, "hinweis": hinweis})
    return gruppen


def verwaltungsseite(konto):
    """Ziel von „Einstellungen“ unter „Verwaltung“: die erste erlaubte Team- oder System-Seite."""
    for gruppe, _kennung, _beschriftung, url_name, recht in SEITEN:
        if gruppe in {"team", "system"} and recht(konto):
            return reverse(url_name)
    return None


def seite(request, vorlage, aktiv, **kontext):
    """Seite im Einstellungsrahmen; Team- und System-Seiten markieren „Einstellungen“ unter „Verwaltung“."""
    gruppe = next(g for g, k, *_rest in SEITEN if k == aktiv)
    return einstellungsseite(request, vorlage, aktiv, verwaltung=gruppe in {"team", "system"}, **kontext)


def gespeichert(request, antwort=None):
    """Antwort auf das sofortige Speichern: nichts austauschen, „Gespeichert“ als Toast."""
    messages.success(request, _("Gespeichert"))
    return antwort or HttpResponse(status=204)


@login_required
def start(request):
    return redirect("einst_profil")


# ---------- Persönlich ----------

@login_required
def profil(request):
    return seite(request, "kern/einst_profil.html", "profil")


def zwei_faktor_kontext(konto):
    return {"eingerichtet": zwei_faktor.aktiv(konto), "pflicht": zwei_faktor.pflicht(konto),
            "seit": konto.totp_seit, "uebrig": zwei_faktor.ersatzcodes_uebrig(konto)}


@login_required
def benachrichtigungen(request):
    mail = request.user.mail_einstellungen or {}
    push_werte = request.user.push_einstellungen or {}
    kategorien = [
        {"schluessel": schluessel, "titel": titel,
         "ereignisse": [{"art": str(art), "beschreibung": beschreibung, "an": bool(mail.get(str(art))),
                         "push": bool(push_werte.get(str(art)))}
                        for art, beschreibung in arten]}
        for schluessel, titel, arten in KATEGORIEN
    ]
    for k in kategorien:
        for kanal, feld in (("mail", "an"), ("push", "push")):
            an = [e[feld] for e in k["ereignisse"]]
            k[f"{kanal}_alle"] = all(an)
            k[f"{kanal}_teilweise"] = not all(an) and any(an)
    return seite(request, "kern/einst_benachrichtigungen.html", "benachrichtigungen",
                 kategorien=kategorien, mail_aktiv=mail_aktiv(), kein_smtp=not mail_eingerichtet(),
                 # E-Mail erst nach so vielen Minuten ungelesen (#139); aufgerundet, 0: ohne Wartezeit
                 mail_minuten=-(-settings.TEAMPLANER_MAIL_VERZOEGERUNG_SEKUNDEN // 60),
                 push_schluessel=push.oeffentlicher_schluessel(),
                 push_geraete=push.geraete(request.user, request.session.session_key))


@require_POST
@login_required
def benachrichtigung_speichern(request):
    """Ein Ereignis oder eine ganze Kategorie an/aus, für E-Mail (``kanal`` fehlt oder „mail“) oder
    Push – immer nur für das eigene Konto. Ohne Mailversand gibt es für E-Mail nichts einzustellen;
    gespeicherte Werte bleiben für später erhalten. Push lässt sich auch ohne Gerät einstellen."""
    kanal = request.POST.get("kanal", "mail")
    if kanal not in ("mail", "push") or (kanal == "mail" and not mail_aktiv()):
        return HttpResponse(status=400)
    feld = "mail_einstellungen" if kanal == "mail" else "push_einstellungen"
    konto = request.user
    an = request.POST.get("an") == "1"
    arten = {str(art) for _s, _t, liste in KATEGORIEN for art, _b in liste}
    kategorie = request.POST.get("kategorie")
    if kategorie:
        betroffen = next(([str(a) for a, _b in liste] for s, _t, liste in KATEGORIEN if s == kategorie), None)
    else:
        betroffen = [request.POST.get("art")] if request.POST.get("art") in arten else None
    if not betroffen:
        return HttpResponse(status=400)
    werte = dict(getattr(konto, feld) or {})
    for art in betroffen:
        if an:
            werte[art] = True
        else:
            werte.pop(art, None)
    setattr(konto, feld, werte)
    konto.save(update_fields=[feld])
    return gespeichert(request)


@login_required
def darstellung(request):
    return seite(request, "kern/einst_darstellung.html", "darstellung", sprachen=settings.LANGUAGES,
                 farbschemata=Farbschema.choices)


DARSTELLUNG_SCHALTER = {"feier_animation", "gantt_unteraufgaben_offen"}


@require_POST
@login_required
def darstellung_speichern(request):
    """Sprache, Farbschema, Feieranimation, Unteraufgaben im Gantt – sofort, nur das eigene Konto."""
    konto = request.user
    feld = request.POST.get("feld")
    if feld == "farbschema":
        wert = request.POST.get("wert")
        if wert not in Farbschema.values:
            return HttpResponse(status=400)
        konto.farbschema = wert
        konto.save(update_fields=["farbschema"])
        antwort = HttpResponse(status=204)
        antwort["HX-Refresh"] = "true"  # data-theme steht am <html>
        return antwort
    if feld == "sprache":
        sprache = request.POST.get("wert")
        if sprache not in dict(settings.LANGUAGES):
            return HttpResponse(status=400)
        konto.sprache = sprache
        konto.save(update_fields=["sprache"])
        translation.activate(sprache)  # Meldung schon in der neuen Sprache
        messages.success(request, _("Gespeichert"))
        antwort = HttpResponse(status=204)
        antwort["HX-Refresh"] = "true"  # die ganze Oberfläche gleich in der neuen Sprache
        return antwort
    if feld not in DARSTELLUNG_SCHALTER:
        return HttpResponse(status=400)
    setattr(konto, feld, request.POST.get("an") == "1")
    konto.save(update_fields=[feld])
    return gespeichert(request)


# ---------- Wochenbericht (projekte.wochenbericht) ----------

def _wochenbericht_kontext(konto):
    einst = wb.einstellung(konto)
    sichtbar = list(wb.sichtbare_projekte(konto).select_related("projektleitung"))
    gewaehlt = wb.gewaehlte_ids(einst, {p.pk for p in sichtbar})
    return {"wb": einst, "wb_projekte": [{"projekt": p, "an": p.pk in gewaehlt} for p in sichtbar],
            "wb_anzahl": len(gewaehlt), "wb_sichtbar": len(sichtbar),
            "wb_wochentage": [{"nr": i, "kurz": kurz, "an": i in (einst.wochentage or [])}
                              for i, kurz in enumerate(wb.WOCHENTAGE)],
            "zustellungen": [("web", _("Nur Webansicht")), ("mail", _("Webansicht und E-Mail"))],
            "mail_aktiv": mail_aktiv(), "kein_smtp": not mail_eingerichtet()}


@erfordert(darf_wochenbericht)
def wochenbericht(request):
    """Alle Einstellungen zum Wochenbericht; speichern sofort (``wochenbericht_speichern``)."""
    return seite(request, "kern/einst_wochenbericht.html", "wochenbericht", **_wochenbericht_kontext(request.user))


WOCHENBERICHT_SCHALTER = {"aktiv", "neue_projekte", "unteraufgaben", "verschobene"}


@require_POST
@erfordert(darf_wochenbericht)
def wochenbericht_speichern(request):
    """Eine Einstellung des eigenen Wochenberichts: Schalter (``feld`` + ``an``), Zustellung (``wert`` web/mail),
    Wochentag (``tag`` 0-6 + ``an``), ein Projekt (``projekt`` + ``an``) oder alle/keine Projekte (``wert``).
    Projekte nur aus den sichtbaren. Wird die E-Mail eingeschaltet, kommt der erste Bericht zum nächsten Termin."""
    konto = request.user
    feld = request.POST.get("feld")
    an = request.POST.get("an") == "1"
    with transaction.atomic():
        einst, neu = Wochenbericht.objects.select_for_update().get_or_create(konto=konto)
        sichtbar_ids = set(wb.sichtbare_projekte(konto).values_list("pk", flat=True))
        if neu:  # Vorgabe wie auf der Seite angezeigt: alle sichtbaren Projekte
            wb.auswahl_speichern(einst, sichtbar_ids, sichtbar_ids)
        mail_vorher = einst.aktiv and einst.mail
        if feld in WOCHENBERICHT_SCHALTER:
            setattr(einst, feld, an)
        elif feld == "zustellung" and request.POST.get("wert") in ("web", "mail"):
            einst.mail = request.POST["wert"] == "mail"
        elif feld == "wochentag" and als_zahl(request.POST.get("tag")) in range(7):
            tage = set(einst.wochentage or [])
            tage = tage | {int(request.POST["tag"])} if an else tage - {int(request.POST["tag"])}
            einst.wochentage = sorted(tage)
        elif feld == "projekt" and als_zahl(request.POST.get("projekt")) in sichtbar_ids:
            ids = wb.gewaehlte_ids(einst, sichtbar_ids)
            pk = int(request.POST["projekt"])
            wb.auswahl_speichern(einst, ids | {pk} if an else ids - {pk}, sichtbar_ids)
        elif feld == "projekte" and request.POST.get("wert") in ("alle", "keine"):
            wb.auswahl_speichern(einst, sichtbar_ids if request.POST["wert"] == "alle" else set(), sichtbar_ids)
        else:
            return HttpResponse(status=400)
        if einst.aktiv and einst.mail and not mail_vorher:
            einst.letzter_versand = timezone.now()
        einst.save()
    if feld in ("projekt", "projekte"):
        vorlage = "kern/_wochenbericht_anzahl.html" if feld == "projekt" else "kern/_wochenbericht_projekte.html"
        return gespeichert(request, render(request, vorlage, _wochenbericht_kontext(konto)))
    antwort = gespeichert(request)
    if feld == "aktiv":
        antwort["HX-Refresh"] = "true"  # Menüpunkt „Wochenbericht“ erscheint bzw. verschwindet
    return antwort


# ---------- System ----------

@erfordert(rechte.darf_systemeinstellungen)
def allgemein(request):
    """Globale Einstellungen, alle speichern sofort: Organisationsname, Tagesfreigabe, E-Mail-Versand,
    Feieranimation für neue Konten."""
    objekt = Systemeinstellungen.laden()
    if request.method == "POST":
        feld = request.POST.get("feld")
        if feld in {"organisation", "freigabe_name"}:
            wert = " ".join(request.POST.get("wert", "").split())
            if len(wert) > Systemeinstellungen._meta.get_field(feld).max_length:
                return HttpResponse(status=400)
        elif feld in {"freigabe_zeile", "feier_animation_standard"} or (feld == "mail_versand" and mail_eingerichtet()):
            wert = request.POST.get("an") == "1"
        else:
            return HttpResponse(status=400)
        alt = {feld: getattr(objekt, feld)}
        with transaction.atomic():
            setattr(objekt, feld, wert)
            objekt.save(update_fields=[feld])
            if feld == "mail_versand" and not wert:
                wartende_verwerfen()
            diff = aenderungen(alt, {feld: wert})
            if diff:
                protokollieren(request.user, "einstellungen", objekt.pk, "geaendert", diff)
        return gespeichert(request)
    return seite(request, "kern/einst_allgemein.html", "allgemein", einstellungen=objekt,
                 mail_aktiv=mail_aktiv(), kein_smtp=not mail_eingerichtet())


# Offene und aufgegebene E-Mails zuerst: das ist, was auf der Seite gesucht wird
_MAIL_REIHENFOLGE = {MailStatus.FEHLER: 0, MailStatus.OFFEN: 1, MailStatus.GESENDET: 2, MailStatus.GELESEN: 3}
MAIL_JE_SEITE = 50
MAIL_HOECHSTENS = 2000


def _hilfe_neuer_link(konto, ziel, versand):
    """Was bei einer aufgegebenen Einladung oder einem Passwort-Link an ``ziel`` hilft: ``link`` (auf der
    Seite der Person erzeugen) oder, wenn ``konto`` das dort nicht kann, der Grund."""
    if not ziel.is_active:
        return "deaktiviert"
    if ziel.email_entfernt:
        return "ohne_adresse"
    if rechte.darf_anmeldung_zuruecksetzen(konto, ziel):
        return "link"
    if rechte.darf_link_mailen(konto, ziel):
        return "link" if versand else "ohne_versand"
    if ziel.pk == konto.pk:
        return "eigenes"
    return "schutzfrist" if rechte.in_schutzfrist(ziel) else ""


@erfordert(rechte.darf_systemeinstellungen)
def mailversand(request):
    """Postausgang für Admins ohne Zugang zum Server: was offen ist, was fehlschlug, was verschickt
    wurde. Dieselben Angaben wie ``mail_protokoll`` auf der Kommandozeile, nie Betreff oder Text."""
    status = request.GET.get("status", "")
    if status not in mailverlauf.STATUS:
        status = ""
    eintraege = mailverlauf.verlauf(tage=settings.TEAMPLANER_AUFBEWAHRUNG_TAGE, status=status or None, limit=MAIL_HOECHSTENS)
    if not status:
        eintraege.sort(key=lambda e: _MAIL_REIHENFOLGE[e.status])  # stabil: je Status weiter neueste zuerst
    blatt = Paginator(eintraege, MAIL_JE_SEITE).get_page(request.GET.get("seite"))
    versand = mail_aktiv()
    zeilen = []
    for e in blatt:
        ziel = e.neuer_link_fuer
        zeilen.append({"e": e, "hilfe": _hilfe_neuer_link(request.user, ziel, versand) if ziel else "",
                       "schutz_bis": ziel.admin_bis + rechte.ADMIN_SCHUTZFRIST if ziel and ziel.admin_bis else None})
    return seite(request, "kern/einst_mailversand.html", "mailversand", zahlen=mailverlauf.zahlen(), seite=blatt,
                 zeilen=zeilen, filter_status=status, statusliste=[(s.value, s.label) for s in mailverlauf.STATUS],
                 kein_smtp=not mail_eingerichtet(), mail_aktiv=versand, max_versuche=MAX_VERSUCHE,
                 tage=settings.TEAMPLANER_AUFBEWAHRUNG_TAGE)


@require_POST
@erfordert(rechte.darf_systemeinstellungen)
def mailversand_erneut(request, pk):
    """Aufgegebene Benachrichtigung wieder einreihen."""
    with transaction.atomic():
        b = mailverlauf.erneut_versuchen(pk)
        if b is not None:
            protokollieren(request.user, "benachrichtigung", b.pk, "mail_erneut", {"person": b.empfaenger})
    return _nach_erneut(request, b is not None)


@require_POST
@erfordert(rechte.darf_systemeinstellungen)
def mailversand_hinweis_erneut(request, pk):
    """Aufgegebenen Sicherheitshinweis wieder einreihen. Einladung und Passwort-Link nicht: ihr Text ist nach
    dem Aufgeben gelöscht, dort hilft ein neuer Link auf der Seite der Person."""
    with transaction.atomic():
        m = mailverlauf.hinweis_erneut_versuchen(pk)
        if m is not None:
            protokollieren(request.user, "systemmail", m.pk, "mail_erneut", {"person": m.konto.person} if m.konto else {})
    return _nach_erneut(request, m is not None)


def _nach_erneut(request, eingereiht):
    if not eingereiht:
        messages.error(request, _("Diese E-Mail ist nicht mehr aufgegeben."))
    else:
        messages.success(request, _("Die E-Mail wird erneut verschickt."))
    return redirect("einst_mailversand")


@erfordert(rechte.darf_systemeinstellungen)
def notizordner(request):
    """Gruppenordner, die niemand mehr verwalten kann (#141), auf Wunsch alle: freigeben oder löschen.
    Admins sehen und verwalten alle Ordner (``notizen.rechte``), auch ohne Mitglied zu sein."""
    alle = request.GET.get("alle") == "1"
    verwaist = set(verwaiste_ordner().values_list("pk", flat=True))
    liste = list((Ordner.objects.all() if alle else Ordner.objects.filter(pk__in=verwaist))
                 .prefetch_related("mitglieder__person", "bereiche").order_by("name"))
    ids = [o.pk for o in liste]
    notizen = {z["ordner"]: z for z in Notiz.objects.filter(ordner__in=ids).values("ordner")
               .annotate(anzahl=Count("id"), zuletzt=Max("geaendert_am"))}
    anhaenge = {z["notiz__ordner"]: z for z in NotizAnhang.objects.filter(notiz__ordner__in=ids).values("notiz__ordner")
                .annotate(anzahl=Count("id"), groesse=Sum("groesse"))}
    for o in liste:
        o.verwaist = o.pk in verwaist
        o.notizen_anzahl = notizen.get(o.pk, {}).get("anzahl", 0)
        o.zuletzt = notizen.get(o.pk, {}).get("zuletzt")
        o.anhaenge_anzahl = anhaenge.get(o.pk, {}).get("anzahl", 0)
        o.anhaenge_groesse = anhaenge.get(o.pk, {}).get("groesse") or 0
    return seite(request, "kern/einst_notizordner.html", "notizordner",
                 ordner=liste, alle=alle, anzahl_verwaist=len(verwaist))


@login_required
def ueber(request):
    return seite(request, "kern/einst_ueber.html", "ueber", version=settings.TEAMPLANER_VERSION,
                 quellcode=settings.TEAMPLANER_QUELLCODE)


# Anzeige der Rechtematrix (gleich wie tests/test_rechte.py)
RECHTEMATRIX = [
    (gettext_lazy("Feiertage, Status, Systemeinstellungen"), "ja nein nein nein nein", ""),
    (gettext_lazy("Benutzerkonten anlegen und deaktivieren"), "ja ja nein nein nein",
     gettext_lazy("Bestehende Konten nur mit niedrigerer Rolle als der eigenen; Admins können andere Admins herabstufen und deaktivieren")),
    (gettext_lazy("Rollen vergeben"), "ja ja nein nein nein", gettext_lazy("Bereichsleitung bis maximal zur eigenen Rolle")),
    (gettext_lazy("Projekte anlegen, bearbeiten, archivieren"), "ja ja ja nein nein", ""),
    (gettext_lazy("Aufgaben anlegen und bearbeiten"), "ja ja ja eigene nein", gettext_lazy("Mitarbeiter:innen: in Projekten, in denen sie Mitglied sind")),
    (gettext_lazy("Aufgaben abschließen, kommentieren"), "ja ja ja ja nein", ""),
    (gettext_lazy("Teamplaner-Ansichten anlegen und freigeben"), "ja ja nein nein nein", ""),
    (gettext_lazy("Teamplaner: einteilen, Abwesenheiten"), "ja ja freigabe nein nein", gettext_lazy("Planer:innen: in Ansichten mit Freigabe „bearbeiten“")),
    (gettext_lazy("Platzhalter anlegen, bearbeiten, archivieren"), "ja ja ja nein nein", ""),
    (gettext_lazy("Lesekalender"), "ja ja freigabe freigabe freigabe", gettext_lazy("freigegebene Ansichten; die eigene Einteilung immer")),
    (gettext_lazy("Änderungsprotokoll einsehen"), "ja ja nein nein nein", ""),
    (gettext_lazy("Protokoll: erledigte Aufgaben einsehen"), "ja ja ja nein nein", ""),
    (gettext_lazy("Tagesfreigabe einrichten"), "ja nein nein nein nein", ""),
    (gettext_lazy("Bestellungen eintragen und ändern"), "ja ja ja ja nein", gettext_lazy("Löschen: eigene Zeilen, ab Planer:in alle")),
]


@erfordert(rechte.darf_konten_verwalten)
def rollen(request):
    return seite(request, "kern/einst_rollen.html", "rollen", rechtematrix=RECHTEMATRIX, rollen=list(Rolle))


# ---------- Listen: Status, Gewerke, Bereiche, Räume, Freigabestufen ----------

def _listen():
    def aufgaben_je(feld):
        def verwendung():
            anzahl = dict(Aufgabe.objects.filter(**{f"{feld}__isnull": False}).values_list(feld)
                          .annotate(n=Count("id")).values_list(feld, "n"))
            return lambda obj: anzahl.get(obj.pk, 0)
        return verwendung

    def aufgaben_text(n):
        return ngettext("%(n)s Aufgabe", "%(n)s Aufgaben", n) % {"n": n}

    return {
        # Art: Modell, Formular, Titel, ziehbar, Verwendung (Zähler), Text zur Verwendung, Löschen gesperrt
        "status": (Status, StatusForm, gettext_lazy("Status"), True, aufgaben_je("status"), aufgaben_text, True),
        "gewerk": (Gewerk, GewerkForm, gettext_lazy("Gruppe"), True,
                   lambda: (lambda obj: obj.personen.count()),
                   lambda n: ngettext("%(n)s Person", "%(n)s Personen", n) % {"n": n}, False),
        "bereich": (Bereich, BereichForm, gettext_lazy("Bereiche"), True,
                    lambda: (lambda obj: obj.personen.count()),
                    lambda n: ngettext("%(n)s Person", "%(n)s Personen", n) % {"n": n}, True),
        # Verwendete Räume lassen sich löschen; die Aufgaben haben danach keinen Raum mehr (SET_NULL)
        "raum": (Raum, RaumForm, gettext_lazy("Räume"), True, aufgaben_je("raum"), aufgaben_text, False),
        "freigabestufe": (FreigabeStufe, FreigabeStufeForm, gettext_lazy("Freigabestufen"), True,
                          lambda: (lambda obj: obj.tage.count()),
                          lambda n: ngettext("%(n)s Tag", "%(n)s Tage", n) % {"n": n}, True),
    }


def _frage(art, objekt, anzahl):
    """Rückfrage beim Löschen mit der Verwendung."""
    namen = {"status": _("Status „%(name)s“ löschen?"), "gewerk": _("Gruppe „%(name)s“ löschen?"),
             "bereich": _("Bereich „%(name)s“ löschen?"), "raum": _("Raum „%(name)s“ löschen?"),
             "freigabestufe": _("Freigabestufe „%(name)s“ löschen?")}
    text = namen[art] % {"name": objekt}
    if anzahl and art == "gewerk":
        text += " " + ngettext("Es ist %(n)s Person zugeordnet.", "Es ist %(n)s Personen zugeordnet.", anzahl) % {"n": anzahl}
    if anzahl and art == "raum":
        text += " " + ngettext("%(n)s Aufgabe hat danach keinen Raum mehr.",
                               "%(n)s Aufgaben haben danach keinen Raum mehr.", anzahl) % {"n": anzahl}
    return text


def _liste_kontext(art, neu_form=None, fokus=False):
    modell, formklasse, titel, ziehbar, verwendung, verwendung_text, gesperrt = _listen()[art]
    zaehlen = verwendung()
    eintraege = []
    for obj in modell.objects.all():
        anzahl = zaehlen(obj)
        eintraege.append({"objekt": obj, "anzahl": anzahl, "verwendung": verwendung_text(anzahl),
                          "gesperrt": gesperrt and anzahl > 0})
    return {"art": art, "titel": titel, "ziehbar": ziehbar, "eintraege": eintraege,
            "neu_form": neu_form or formklasse(prefix="neu"), "fokus": fokus, "farben": _farben(art)}


def _farben(art):
    return list(Statusfarbe.choices) if art == "status" else []


def _art_oder_404(art):
    if art not in _listen():
        raise Http404
    return _listen()[art]


@erfordert(rechte.darf_systemeinstellungen)
def listen(request):
    return seite(request, "kern/einst_listen.html", "listen", listen=[_liste_kontext(art) for art in _listen()])


def _eintrag_kontext(art, objekt, **extra):
    kontext = _liste_kontext(art)
    eintrag = next(e for e in kontext["eintraege"] if e["objekt"].pk == objekt.pk)
    return {"art": art, "e": eintrag, "ziehbar": kontext["ziehbar"], "farben": kontext["farben"], **extra}


@erfordert(rechte.darf_systemeinstellungen)
def liste_eintrag(request, art, pk):
    """Eine Zeile anzeigen (GET ?ansicht=zeile|bearbeiten|frage) oder speichern (POST, sofort)."""
    modell, formklasse, *_rest = _art_oder_404(art)
    objekt = get_object_or_404(modell, pk=pk)
    if request.method == "POST":
        alt = str(objekt)
        form = formklasse(request.POST, instance=objekt, prefix=f"e{pk}")
        if not form.is_valid():
            objekt.refresh_from_db()
            antwort = render(request, "kern/_listen_bearbeiten.html", _eintrag_kontext(art, objekt, form=form))
            antwort["HX-Retarget"] = f"#eintrag-{art}-{pk}"
            antwort["HX-Reswap"] = "outerHTML"
            antwort["X-Fehler"] = "1"
            return antwort
        if form.has_changed():
            gespeichert_obj = form.save()
            daten = {"name": str(gespeichert_obj)}
            if alt != str(gespeichert_obj):
                daten["vorher"] = alt
            protokollieren(request.user, art, pk, "geaendert", daten)
            return gespeichert(request)
        return HttpResponse(status=204)
    ansicht = request.GET.get("ansicht")
    if ansicht == "bearbeiten":
        return render(request, "kern/_listen_bearbeiten.html",
                      _eintrag_kontext(art, objekt, form=formklasse(instance=objekt, prefix=f"e{pk}")))
    kontext = _eintrag_kontext(art, objekt)
    if ansicht == "frage" and not kontext["e"]["gesperrt"]:
        kontext["frage"] = _frage(art, objekt, kontext["e"]["anzahl"])
    if ansicht == "zusammenfuehren" and art == "raum":
        # Erst das Ziel wählen, dann die Rückfrage mit der Verwendung (#146)
        ziel = Raum.objects.exclude(pk=objekt.pk).filter(pk=als_zahl(request.GET.get("ziel"))).first()
        kontext["zusammenfuehren"] = {"ziele": Raum.objects.exclude(pk=objekt.pk), "ziel": ziel}
        if ziel is not None:
            n = kontext["e"]["anzahl"]
            kontext["zusammenfuehren"]["frage"] = _("„%(quelle)s“ mit „%(ziel)s“ zusammenführen?") % {
                "quelle": objekt, "ziel": ziel} + " " + (ngettext(
                    "%(n)s Aufgabe bekommt „%(ziel)s“.", "%(n)s Aufgaben bekommen „%(ziel)s“.", n) % {"n": n, "ziel": ziel}
                    if n else _("Keine Aufgabe ist betroffen."))
    return render(request, "kern/_listen_zeile.html", kontext)


@require_POST
@erfordert(rechte.darf_systemeinstellungen)
def raum_zusammenfuehren(request, pk):
    """Raum in einen anderen überführen: Aufgaben umhängen, Quelle löschen, protokollieren (#146)."""
    quelle = get_object_or_404(Raum, pk=pk)
    ziel = get_object_or_404(Raum.objects.exclude(pk=quelle.pk), pk=als_zahl(request.POST.get("ziel")))
    name = quelle.name
    anzahl = raeume.zusammenfuehren(request.user, quelle, ziel)
    messages.success(request, ngettext("„%(quelle)s“ mit „%(ziel)s“ zusammengeführt, %(n)s Aufgabe umgehängt.",
                                       "„%(quelle)s“ mit „%(ziel)s“ zusammengeführt, %(n)s Aufgaben umgehängt.", anzahl)
                     % {"quelle": name, "ziel": ziel, "n": anzahl})
    return render(request, "kern/_listen.html", {"l": _liste_kontext("raum")})


@require_POST
@erfordert(rechte.darf_systemeinstellungen)
def liste_neu(request, art):
    _modell, formklasse, *_rest = _art_oder_404(art)
    form = formklasse(request.POST, prefix="neu")
    if form.is_valid():
        objekt = form.save(commit=False)
        if hasattr(objekt, "sortierung"):  # neue Einträge ans Ende der Reihenfolge
            letzte = type(objekt).objects.aggregate(m=Max("sortierung"))["m"] or 0
            objekt.sortierung = letzte + 10
        objekt.save()
        protokollieren(request.user, art, objekt.pk, "angelegt", {"name": str(objekt)})
        return gespeichert(request, render(request, "kern/_listen.html", {"l": _liste_kontext(art, fokus=True)}))
    antwort = render(request, "kern/_listen.html", {"l": _liste_kontext(art, neu_form=form, fokus=True)})
    antwort["X-Fehler"] = "1"
    return antwort


@require_POST
@erfordert(rechte.darf_systemeinstellungen)
def liste_loeschen(request, art, pk):
    modell, *_rest = _art_oder_404(art)
    objekt = get_object_or_404(modell, pk=pk)
    if _eintrag_kontext(art, objekt)["e"]["gesperrt"]:
        messages.error(request, _("„%(name)s“ wird noch verwendet und kann nicht gelöscht werden.") % {"name": objekt})
    else:
        try:
            with transaction.atomic():
                objekt.delete()
            protokollieren(request.user, art, pk, "geloescht", {"name": str(objekt)})
            messages.success(request, _("„%(name)s“ gelöscht.") % {"name": objekt})
        except (ProtectedError, IntegrityError):
            messages.error(request, _("„%(name)s“ wird noch verwendet und kann nicht gelöscht werden.") % {"name": objekt})
    return render(request, "kern/_listen.html", {"l": _liste_kontext(art)})


@require_POST
@erfordert(rechte.darf_systemeinstellungen)
def liste_sortieren(request, art):
    """Neue Reihenfolge von Status, Gruppen, Bereichen, Räumen oder Freigabestufen (gezogen bzw. per Pfeiltasten); wirkt überall."""
    modell, _formklasse, _titel, ziehbar, *_rest = _art_oder_404(art)
    try:
        ids = [int(i) for i in json.loads(request.body).get("ids", [])]
    except (ValueError, TypeError, AttributeError):
        return HttpResponse(status=400)
    if not ziehbar or sorted(ids) != sorted(modell.objects.values_list("pk", flat=True)):
        return HttpResponse(status=400)
    with transaction.atomic():
        for i, pk in enumerate(ids):
            modell.objects.filter(pk=pk).update(sortierung=(i + 1) * 10)
    protokollieren(request.user, art, None, "sortiert", {"reihenfolge": [str(o) for o in modell.objects.all()]})
    return gespeichert(request)


# ---------- Ansichten & Freigaben ----------

@login_required
def ansichten(request):
    """Teamplaner- und Gantt-Ansichten auf einer Seite mit Reitern, je nur mit dem passenden Recht."""
    erlaubt = {art: werte for art, werte in freigaben.arten().items() if werte[3](request.user)}
    if not erlaubt:
        raise PermissionDenied
    art = request.GET.get("art") if request.GET.get("art") in erlaubt else next(iter(erlaubt))
    ansicht_modell, freigabe_modell, _typ, _recht, url_name = erlaubt[art]
    vorrang = {"teamplaner": ("bereiche", "personen"), "gantt": ("projekte",)}[art]
    liste = list(ansicht_modell.objects.prefetch_related(*vorrang, "freigaben__konto__person", "bereich_freigaben__bereich"))
    konten = alle_konten()
    for a in liste:
        a.freigegeben = [f for f in a.freigaben.all() if f.recht in (SEHEN, BEARBEITEN)]
        a.bereich_freigegeben = list(a.bereich_freigaben.all())
        # Effektiv: auch wer über den Bereich sieht oder bearbeitet
        a.zusammenfassung = effektive_zusammenfassung(konten, {f.konto_id: f.recht for f in a.freigegeben},
                                                      {f.bereich_id: f.recht for f in a.bereich_freigegeben})
        a.inhalt = ([b.name for b in a.bereiche.all()] + [p.anzeigename for p in a.personen.all()]
                    if art == "teamplaner" else [p.name for p in a.projekte.all()])
    reiter = [{"art": k, "titel": _("Teamplaner") if k == "teamplaner" else _("Gantt-Diagramm"),
               "anzahl": werte[0].objects.count(), "aktiv": k == art} for k, werte in erlaubt.items()]
    neu_url = reverse("ansicht_neu" if art == "teamplaner" else "gantt_ansicht_neu")
    return seite(request, "kern/einst_ansichten.html", "ansichten", art=art, reiter=reiter, ansichten=liste,
                 url_name=url_name, neu_url=neu_url)


@require_POST
@login_required
def ansichten_sortieren(request, art):
    """Reihenfolge der Ansichten per Ziehen statt über eine Zahl."""
    if art not in freigaben.arten():
        raise Http404
    ansicht_modell, _f, typ, recht, _u = freigaben.arten()[art]
    if not recht(request.user):
        raise PermissionDenied
    try:
        ids = [int(i) for i in json.loads(request.body).get("ids", [])]
    except (ValueError, TypeError, AttributeError):
        return HttpResponse(status=400)
    if sorted(ids) != sorted(ansicht_modell.objects.values_list("pk", flat=True)):
        return HttpResponse(status=400)
    with transaction.atomic():
        for i, pk in enumerate(ids):
            ansicht_modell.objects.filter(pk=pk).update(sortierung=(i + 1) * 10)
    protokollieren(request.user, typ, None, "sortiert", {"reihenfolge": [a.name for a in ansicht_modell.objects.all()]})
    return gespeichert(request)


# ---------- Kalender: freie Tage als Zeitraum, mit den Feiertagen in einer Jahresliste ----------

HOECHSTENS_TAGE = 366


def _jahresliste(heute):
    freie = list(FreierTag.objects.all())
    alle = {heute.year, heute.year + 1} | {t.datum.year for t in freie}
    # Laufendes und nächstes Jahr zuerst, dann spätere, dann vergangene (neueste zuerst)
    jahre = sorted(j for j in alle if j >= heute.year) + sorted((j for j in alle if j < heute.year), reverse=True)
    liste = []
    for jahr in jahre:
        zeilen = [{"art": "gesetzlich", "von": d, "bis": d, "bezeichnung": name}
                  for d, name in gesetzliche_feiertage(jahr).items()]
        eigene = zeitraeume([t for t in freie if t.datum.year == jahr])
        zeilen += [{"art": "frei", **z} for z in eigene]
        zeilen.sort(key=lambda z: (z["von"], z["art"] != "gesetzlich"))
        for z in zeilen:
            z["vorbei"] = z["bis"] < heute
        liste.append({"jahr": jahr, "zeilen": zeilen, "offen": jahr >= heute.year,
                      "gesetzlich": len(gesetzliche_feiertage(jahr)), "frei": sum(len(z["tage"]) for z in eigene)})
    return liste


@erfordert(rechte.darf_systemeinstellungen)
def kalender(request):
    """Freie Tage eintragen: von, bis (leer = ein Tag), Bezeichnung."""
    eingabe = {"von": "", "bis": "", "bezeichnung": ""}
    fehler = None
    if request.method == "POST":
        eingabe = {k: request.POST.get(k, "").strip() for k in eingabe}
        try:
            von = date.fromisoformat(eingabe["von"])
            bis = date.fromisoformat(eingabe["bis"]) if eingabe["bis"] else von
        except ValueError:
            von = bis = None
        if von is None:
            fehler = _("Bitte ein gültiges Datum eingeben.")
        elif bis < von:
            fehler = _("„Bis“ liegt vor „Von“.")
        elif (bis - von).days >= HOECHSTENS_TAGE:
            fehler = _("Höchstens ein Jahr auf einmal.")
        elif not eingabe["bezeichnung"]:
            fehler = _("Bitte eine Bezeichnung eingeben.")
        if fehler is None:
            vorhanden = set(FreierTag.objects.filter(datum__range=(von, bis)).values_list("datum", flat=True))
            neu = neue_freie_tage(von, bis, vorhanden)
            FreierTag.objects.bulk_create(FreierTag(datum=d, bezeichnung=eingabe["bezeichnung"][:100]) for d in neu)
            if neu:
                protokollieren(request.user, "freiertag", None, "angelegt", {
                    "von": von, "bis": bis, "bezeichnung": eingabe["bezeichnung"], "tage": len(neu)})
                messages.success(request, ngettext("%(n)s freier Tag eingetragen.", "%(n)s freie Tage eingetragen.",
                                                   len(neu)) % {"n": len(neu)})
            else:
                messages.info(request, _("Keine neuen Tage – im Zeitraum ist schon alles frei."))
            return redirect("einst_kalender")
    return seite(request, "kern/einst_kalender.html", "kalender", jahre=_jahresliste(timezone.localdate()),
                 eingabe=eingabe, fehler=fehler)


@require_POST
@erfordert(rechte.darf_systemeinstellungen)
def kalender_zeitraum(request):
    """Einen Zeitraum als Ganzes umbenennen oder löschen."""
    try:
        von, bis = date.fromisoformat(request.POST.get("von", "")), date.fromisoformat(request.POST.get("bis", ""))
    except ValueError:
        return HttpResponse(status=400)
    tage = FreierTag.objects.filter(datum__range=(von, bis), bezeichnung=request.POST.get("alt", ""))
    anzahl = tage.count()
    if not anzahl:
        return redirect("einst_kalender")
    if request.POST.get("aktion") == "loeschen":
        tage.delete()
        protokollieren(request.user, "freiertag", None, "geloescht",
                       {"von": von, "bis": bis, "bezeichnung": request.POST.get("alt"), "tage": anzahl})
        messages.success(request, ngettext("%(n)s freier Tag gelöscht.", "%(n)s freie Tage gelöscht.", anzahl) % {"n": anzahl})
    else:
        neu = request.POST.get("bezeichnung", "").strip()[:100]
        if not neu:
            messages.error(request, _("Bitte eine Bezeichnung eingeben."))
        else:
            tage.update(bezeichnung=neu)
            protokollieren(request.user, "freiertag", None, "geaendert",
                           {"von": von, "bis": bis, "bezeichnung": [request.POST.get("alt"), neu]})
            messages.success(request, _("Gespeichert."))
    return redirect("einst_kalender")


@require_POST
@erfordert(rechte.darf_systemeinstellungen)
def kalender_tag(request, pk):
    """Einen einzelnen freien Tag aus einem Zeitraum entfernen."""
    tag = get_object_or_404(FreierTag, pk=pk)
    tag.delete()
    protokollieren(request.user, "freiertag", pk, "geloescht", {"name": str(tag)})
    messages.success(request, _("„%(name)s“ gelöscht.") % {"name": tag})
    return redirect("einst_kalender")
