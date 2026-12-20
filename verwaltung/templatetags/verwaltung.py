"""Template-Helfer der Verwaltung: Protokolltext und Unternavigation der Einstellungen."""

from django import template
from django.utils.translation import gettext_lazy

from kern.models import PersonenSortierung
from kern.protokoll import KONTEXT
from verwaltung.einstellungen import unternavigation
from zusammenarbeit.verlauf import (
    FELDNAMEN,
    kontext,
    verlauf_text,
    wert_text,
    zeitraum_aenderung_teile,
    zeitraum_text,
)

register = template.Library()


OBJEKTE = {
    "konto": gettext_lazy("Konto"), "abwesenheit": gettext_lazy("Abwesenheit"), "freitext": gettext_lazy("Freitext"), "platzhalter": gettext_lazy("Platzhalter"),
    "ansicht": gettext_lazy("Teamplaner-Ansicht"), "gantt_ansicht": gettext_lazy("Gantt-Ansicht"), "projekt": gettext_lazy("Projekt"), "status": gettext_lazy("Status"),
    "gewerk": gettext_lazy("Gruppe"), "bereich": gettext_lazy("Bereich"), "raum": gettext_lazy("Raum"), "freiertag": gettext_lazy("Freier Tag"), "tag": gettext_lazy("Tag"),
    "notizordner": gettext_lazy("Notizordner"), "tagesfreigabe": gettext_lazy("Tagesfreigabe"), "freigabestufe": gettext_lazy("Freigabestufe"),
    "einstellungen": gettext_lazy("Einstellungen"), "bestellung": gettext_lazy("Bestellung"),
    "benachrichtigung": gettext_lazy("Benachrichtigung"), "systemmail": gettext_lazy("System-Mail"),
    "kommentar": gettext_lazy("Kommentar"),
}
AKTIONEN = {
    "angelegt": gettext_lazy("angelegt"), "geaendert": gettext_lazy("geändert"), "geloescht": gettext_lazy("gelöscht"),
    "deaktiviert": gettext_lazy("deaktiviert"), "reaktiviert": gettext_lazy("reaktiviert"), "archivieren": gettext_lazy("archiviert"),
    "archiviert": gettext_lazy("archiviert"), "wiederherstellen": gettext_lazy("wiederhergestellt"), "wiederhergestellt": gettext_lazy("wiederhergestellt"),
    "link_erzeugt": gettext_lazy("Passwort-Link erzeugt"), "passwort_gesetzt": gettext_lazy("Passwort festgelegt"),
    "link_per_mail": gettext_lazy("Passwort-Link per E-Mail an die Person geschickt"),
    "passwort_zurueckgesetzt": gettext_lazy("Passwort zurückgesetzt"),
    "email_wechsel_angefordert": gettext_lazy("Wechsel der E-Mail-Adresse angefordert"),
    "email_wechsel_abgebrochen": gettext_lazy("Wechsel der E-Mail-Adresse abgebrochen"),
    "passwort_geaendert": gettext_lazy("Passwort geändert"),
    "aus_platzhalter": gettext_lazy("aus Platzhalter angelegt"),
    "foto_entfernt": gettext_lazy("Foto entfernt"),
    "zwei_faktor_eingerichtet": gettext_lazy("Zwei-Faktor-Anmeldung eingerichtet"),
    "zwei_faktor_ausgeschaltet": gettext_lazy("Zwei-Faktor-Anmeldung ausgeschaltet"),
    "zwei_faktor_zurueckgesetzt": gettext_lazy("Zwei-Faktor-Anmeldung zurückgesetzt"),
    "ersatzcodes_erneuert": gettext_lazy("Ersatzcodes erneuert"),
    "daten_entfernt": gettext_lazy("persönliche Daten nach der Frist entfernt"),
    "reset_angefordert": gettext_lazy("Passwort-Link per E-Mail angefordert"),
    "projekt_hinzugefuegt": gettext_lazy("Projekt hinzugefügt"),
    "projekt_entfernt": gettext_lazy("Projekt entfernt"),
    "mail_erneut": gettext_lazy("E-Mail erneut eingereiht"),
    "mitglied_aufgenommen": gettext_lazy("Mitglied automatisch aufgenommen"),
    "verwaist": gettext_lazy("ohne verwaltende Person"),
    "zusammengefuehrt": gettext_lazy("zusammengeführt"),
}
# Lesbare Feldnamen der übrigen Typen (Konto, Bestellung, Einstellungen ...); unbekannte Schlüssel
# erscheinen mit Leerzeichen statt Unterstrichen
PROTOKOLL_FELDNAMEN = {
    **FELDNAMEN,
    "von": gettext_lazy("Von"), "bis": gettext_lazy("Bis"), "name": gettext_lazy("Name"), "vorher": gettext_lazy("Vorher"),
    "email": gettext_lazy("E-Mail"), "rolle": gettext_lazy("Rolle"), "bereich": gettext_lazy("Bereich"),
    "bereiche": gettext_lazy("Bereiche"), "personen": gettext_lazy("Personen"), "freigaben": gettext_lazy("Freigaben"),
    "mitglieder": gettext_lazy("Mitglieder"), "notizen": gettext_lazy("Notizen"), "datum": gettext_lazy("Datum"),
    "stufe": gettext_lazy("Stufe"), "prioritaet": gettext_lazy("Priorität"), "beginn": gettext_lazy("Beginn"),
    "ende": gettext_lazy("Ende"), "projekt": gettext_lazy("Projekt"), "tage": gettext_lazy("Tage"),
    "bezeichnung": gettext_lazy("Bezeichnung"), "reihenfolge": gettext_lazy("Reihenfolge"),
    "anzeigename": gettext_lazy("Anzeigename"), "notiz": gettext_lazy("Notiz"),
    "weiterleiten_an": gettext_lazy("Weiterleiten an"), "systemkonto": gettext_lazy("Systemkonto"),
    "darf_tagesfreigabe": gettext_lazy("Darf die Tagesfreigabe setzen"), "organisation": gettext_lazy("Organisationsname"),
    "freigabe_name": gettext_lazy("Name der Tagesfreigabe"), "freigabe_zeile": gettext_lazy("Tagesfreigabe"),
    "mail_versand": gettext_lazy("E-Mail-Versand"),
    "feier_animation_standard": gettext_lazy("Feieranimation für neue Konten"), "prio": gettext_lazy("Prio"), "bedarf": gettext_lazy("Bedarf"),
    "aufnahmedatum": gettext_lazy("Aufnahmedatum"), "eingetragen_von": gettext_lazy("Eingetragen von"),
    "bestellt_am": gettext_lazy("Bestellt am"), "bestellt_von": gettext_lazy("Bestellt von"),
    "lieferant": gettext_lazy("Lieferant"), "liefertermin": gettext_lazy("Liefertermin"),
    "personen_sortierung": gettext_lazy("Reihenfolge der Personen"),
}
# Gespeicherte Auswahlwerte, die im Protokoll mit ihrer Bezeichnung erscheinen
PROTOKOLL_WERTE = {"personen_sortierung": dict(PersonenSortierung.choices)}


def feldname(schluessel):
    return PROTOKOLL_FELDNAMEN.get(schluessel) or schluessel.replace("_", " ").capitalize()


@register.simple_tag
def protokoll_text(eintrag):
    """Lesbare Zusammenfassung eines Protokolleintrags. Bei neueren Einträgen zu Aufgaben zeigt die
    Vorlage Titel und Projekt aus dem Kontext davor, ältere behalten „(#id)“."""
    k = kontext(eintrag)
    if eintrag.objekt_typ in {"aufgabe", "einteilung", "unteraufgabe", "anhang", "abhaengigkeit"}:
        text = verlauf_text(eintrag)
        if eintrag.aufgabe_id and "aufgabe" not in k:
            text += f" (#{eintrag.aufgabe_id})"
        return text
    d = {schluessel: wert for schluessel, wert in eintrag.daten.items() if schluessel != KONTEXT}
    kopf = f"{OBJEKTE.get(eintrag.objekt_typ, eintrag.objekt_typ)} {AKTIONEN.get(eintrag.aktion, eintrag.aktion)}"
    if eintrag.objekt_typ in {"abwesenheit", "freitext"}:
        if eintrag.aktion != "geaendert":
            text = f"{kopf}: {wert_text(d.get('person'))}, {zeitraum_text(d)}"
            return f"{text}, „{d.get('text', '')}“" if eintrag.objekt_typ == "freitext" else text
        if k:
            teile = zeitraum_aenderung_teile(d, k)
            if "person" not in d:
                teile.insert(0, wert_text(k.get("person")))
            return f"{kopf}: {'; '.join(teile)}"
    teile = []
    if "von" in d and "bis" in d and not isinstance(d["von"], list) and not isinstance(d["bis"], list):
        # fester Zeitraum (z. B. freie Tage) als ein Feld
        teile.append(f"{FELDNAMEN['zeitraum']}: {zeitraum_text(d)}")
        d = {schluessel: wert for schluessel, wert in d.items() if schluessel not in ("von", "bis")}
    for schluessel, wert in d.items():
        name = feldname(schluessel)
        if schluessel in PROTOKOLL_WERTE:
            bezeichnung = PROTOKOLL_WERTE[schluessel]
            wert = [bezeichnung.get(w, w) for w in wert] if isinstance(wert, list) else bezeichnung.get(wert, wert)
        if isinstance(wert, list) and len(wert) == 2 and eintrag.aktion == "geaendert":
            teile.append(f"{name}: {wert_text(wert[0])} → {wert_text(wert[1])}")
        elif isinstance(wert, list):
            teile.append(f"{name}: {', '.join(map(str, wert)) or '–'}")
        elif isinstance(wert, dict) and "name" not in wert:
            teile.append(f"{name}: {', '.join(f'{k}={v}' for k, v in wert.items()) or '–'}")
        else:
            teile.append(f"{name}: {wert_text(wert)}")
    return f"{kopf}: {'; '.join(teile)}" if teile else kopf


@register.inclusion_tag("kern/_einst_nav.html", takes_context=True)
def einstellungen_nav(context):
    """Unternavigation des Einstellungsbereichs: nur Seiten, die das Konto öffnen darf."""
    return {"gruppen": unternavigation(context["request"].user, context.get("einst_aktiv"))}
