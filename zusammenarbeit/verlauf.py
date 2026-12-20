"""Verlauf einer Aufgabe: Kommentare und protokollierte Änderungen als lesbare Einträge."""

import re

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from kern import rechte
from kern.models import Person, Protokolleintrag
from kern.protokoll import KONTEXT
from planung import rechte as planungsrechte

ERWAEHNUNG = re.compile(r"@\[(\d+)\]")

FELDNAMEN = {
    "titel": gettext_lazy("Titel"), "abschnitt": gettext_lazy("Abschnitt"), "verantwortlich": gettext_lazy("Verantwortlich"),
    "gewerk": gettext_lazy("Gruppe"), "raum": gettext_lazy("Raum"), "beginn_am": gettext_lazy("Beginn"), "faellig_am": gettext_lazy("Fällig"),
    "status": gettext_lazy("Status"), "wiederholung": gettext_lazy("Wiederholung"),
    "schaetzung_personentage": gettext_lazy("Schätzung"), "eltern": gettext_lazy("Hauptaufgabe"),
    "person": gettext_lazy("Person"), "zeitraum": gettext_lazy("Zeitraum"), "text": gettext_lazy("Text"),
}


def wert_text(wert):
    if wert in (None, ""):
        return "–"
    if isinstance(wert, dict):
        return wert.get("name", "")
    if isinstance(wert, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", wert):
        return f"{wert[8:10]}.{wert[5:7]}.{wert[:4]}"
    return str(wert)


def zeitraum_text(daten):
    von, bis = wert_text(daten.get("von")), wert_text(daten.get("bis"))
    return von if von == bis else f"{von[:6]}–{bis}"


def kontext(eintrag):
    """Gespeicherter Kontext des Eintrags (neuere Einträge), sonst leeres Dict."""
    k = eintrag.daten.get(KONTEXT)
    return k if isinstance(k, dict) else {}


def zeitraum_aenderung_teile(d, k):
    """Geänderte Felder einer Einteilung, Abwesenheit oder eines Freitexts mit Feldnamen;
    ``von`` und ``bis`` als ein Zeitraum (das unveränderte Ende kommt aus dem Kontext ``k``)."""
    teile = []
    if "person" in d:
        alt, neu = d["person"]
        teile.append(f"{FELDNAMEN['person']}: {wert_text(alt)} → {wert_text(neu)}")
    if "von" in d or "bis" in d:
        alt = {f: d[f][0] if f in d else k.get(f) for f in ("von", "bis")}
        neu = {f: d[f][1] if f in d else k.get(f) for f in ("von", "bis")}
        teile.append(f"{FELDNAMEN['zeitraum']}: {zeitraum_text(alt)} → {zeitraum_text(neu)}")
    if "text" in d:
        alt, neu = d["text"]
        teile.append(f"{FELDNAMEN['text']}: „{alt}“ → „{neu}“")
    return teile


def verlauf_text(eintrag):
    d = {k: v for k, v in eintrag.daten.items() if k != KONTEXT}
    if eintrag.objekt_typ == "aufgabe":
        if eintrag.aktion == "angelegt":
            if d.get("wiederholung_von"):
                return _("hat die Aufgabe angelegt (Wiederholung von „%(titel)s“).") % {
                    "titel": wert_text(d["wiederholung_von"])}
            return _("hat die Aufgabe angelegt.")
        if eintrag.aktion == "geaendert":
            teile = []
            for feld, (alt, neu) in d.items():
                if feld == "beschreibung":
                    teile.append(_("Beschreibung bearbeitet"))
                elif feld in FELDNAMEN:
                    teile.append(f"{FELDNAMEN[feld]}: {wert_text(alt)} → {wert_text(neu)}")
            return _("hat geändert: %(teile)s") % {"teile": "; ".join(teile)}
    if eintrag.objekt_typ == "einteilung":
        person = wert_text(d.get("person"))
        if eintrag.aktion == "angelegt":
            return _("hat die Aufgabe auf %(person)s, %(zeitraum)s eingeplant.") % {"person": person, "zeitraum": zeitraum_text(d)}
        if eintrag.aktion == "geloescht":
            return _("hat die Einteilung von %(person)s (%(zeitraum)s) entfernt.") % {"person": person, "zeitraum": zeitraum_text(d)}
        k = kontext(eintrag)
        if not k:  # ältere Einträge ohne Kontext: wie bisher
            teile = [f"{wert_text(a)} → {wert_text(n)}" for _feld, (a, n) in d.items()]
            return _("hat eine Einteilung geändert: %(teile)s") % {"teile": "; ".join(teile)}
        teile = "; ".join(zeitraum_aenderung_teile(d, k))
        if "person" in d:
            return _("hat eine Einteilung geändert: %(teile)s") % {"teile": teile}
        return _("hat die Einteilung von %(person)s geändert: %(teile)s") % {
            "person": wert_text(k.get("person")), "teile": teile}
    if eintrag.objekt_typ == "unteraufgabe":
        texte = {"angelegt": _("hat die Unteraufgabe „%(t)s“ angelegt."), "erledigt": _("hat „%(t)s“ erledigt."),
                 "wieder_offen": _("hat „%(t)s“ wieder geöffnet."), "geloescht": _("hat die Unteraufgabe „%(t)s“ gelöscht."),
                 "hierher": _("hat „%(t)s“ hierher als Unteraufgabe verschoben."),
                 "weg": _("hat die Unteraufgabe „%(t)s“ woandershin verschoben.")}
        return texte.get(eintrag.aktion, eintrag.aktion) % {"t": d.get("titel", "")}
    if eintrag.objekt_typ == "abhaengigkeit":
        werte = {"vorher": wert_text(d.get("vorher")), "nachher": wert_text(d.get("nachher"))}
        if eintrag.aktion == "angelegt":
            return _("hat festgelegt: „%(vorher)s“ vor „%(nachher)s“.") % werte
        return _("hat die Abhängigkeit „%(vorher)s“ vor „%(nachher)s“ entfernt.") % werte
    if eintrag.objekt_typ == "anhang":
        if eintrag.aktion == "angelegt":
            return _("hat „%(name)s“ angehängt.") % {"name": d.get("name", "")}
        return _("hat den Anhang „%(name)s“ entfernt.") % {"name": d.get("name", "")}
    return f"{eintrag.objekt_typ} {eintrag.aktion}"


def _einteilung_sichtbar(konto, eintrag, sichtbar):
    if eintrag.objekt_typ != "einteilung":
        return True
    if sichtbar is None:
        return True
    person = eintrag.daten.get("person") or kontext(eintrag).get("person") or {}
    if isinstance(person, list):  # Person geändert: nur, wenn beide sichtbar sind
        return all(isinstance(p, dict) and p.get("id") in sichtbar for p in person)
    return isinstance(person, dict) and person.get("id") in sichtbar


def kommentar_eintrag(konto, k, personen=None):
    """Ein Kommentar im Verlauf; ``personen`` ({id: Person}) für die Namen der Erwähnten."""
    if personen is None:
        ids = {int(i) for i in ERWAEHNUNG.findall(k.text)}
        personen = {p.pk: p for p in Person.objects.filter(pk__in=ids).select_related("konto", "erstellt_von")}
    platzhalter = [personen[int(i)] for i in dict.fromkeys(ERWAEHNUNG.findall(k.text))
                   if int(i) in personen and personen[int(i)].ist_platzhalter]
    eigener = k.autor_id == konto.person_id
    return {"art": "kommentar", "zeit": k.erstellt_am, "kommentar": k, "personen": personen, "platzhalter": platzhalter,
            "darf_loeschen": eigener or rechte.ist_admin(konto),
            # Umformulieren nur die Autor:in selbst, solange sie kommentieren darf; Admins nicht (#145)
            "darf_bearbeiten": eigener and rechte.darf_abschliessen_und_kommentieren(konto)}


def verlauf_eintraege(konto, aufgabe):
    """Kommentare und Änderungen chronologisch. Einteilungen von Personen,
    die das Konto im Teamplaner nicht sehen darf, werden ausgelassen."""
    sichtbar = planungsrechte.sichtbare_personen_ids(konto)
    kommentare = list(aufgabe.kommentare.select_related("autor__konto"))
    erwaehnte_ids = {int(i) for k in kommentare for i in ERWAEHNUNG.findall(k.text)}
    personen = {p.pk: p for p in Person.objects.filter(pk__in=erwaehnte_ids).select_related("konto", "erstellt_von")}
    eintraege = [kommentar_eintrag(konto, k, personen) for k in kommentare]
    # Bearbeitete und gelöschte Kommentare stehen nur im Protokoll: im Verlauf wäre das Lärm (#145)
    for p in Protokolleintrag.objects.filter(aufgabe_id=aufgabe.pk).exclude(objekt_typ="kommentar").select_related("akteur"):
        if _einteilung_sichtbar(konto, p, sichtbar):
            eintraege.append({"art": "verlauf", "zeit": p.zeitpunkt, "akteur": p.akteur, "text": verlauf_text(p)})
    return sorted(eintraege, key=lambda e: e["zeit"])
