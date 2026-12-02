"""Einträge ins Änderungsprotokoll schreiben."""

from datetime import date, datetime
from decimal import Decimal

from django.apps import apps

from .models import Protokolleintrag

# Schlüssel im ``daten``-JSON für den Kontext des Eintrags (Aufgabe, Projekt, Person ...).
# Ältere Einträge haben ihn nicht und werden wie bisher dargestellt.
KONTEXT = "kontext"


def _json(wert):
    if isinstance(wert, (date, datetime)):
        return wert.isoformat()
    if isinstance(wert, Decimal):
        return str(wert)
    if hasattr(wert, "pk"):
        return {"id": wert.pk, "name": str(wert)}
    if isinstance(wert, dict):
        return {k: _json(v) for k, v in wert.items()}
    return wert


def _aufgabe_kontext(aufgabe_id):
    """Titel und Projekt der Aufgabe als Schnappschuss, damit der Eintrag auch nach
    Umbenennen oder Löschen lesbar bleibt."""
    aufgabe = (apps.get_model("projekte", "Aufgabe").objects.select_related("projekt")
               .only("titel", "projekt__name").filter(pk=aufgabe_id).first())
    if aufgabe is None:
        return {}
    return {"aufgabe": {"id": aufgabe.pk, "name": aufgabe.titel},
            "projekt": {"id": aufgabe.projekt_id, "name": aufgabe.projekt.name}}


def protokollieren(akteur, objekt_typ, objekt_id, aktion, daten=None, aufgabe_id=None, kontext=None):
    """``akteur`` ist ein Konto oder eine Person (oder None für Systemaktionen).

    ``kontext``: Angaben, die das geänderte Objekt beschreiben, ohne selbst geändert zu sein
    (z. B. die Person einer Einteilung). Mit ``aufgabe_id`` kommen Titel und Projekt der Aufgabe dazu.
    Beides steht unter ``daten["kontext"]``.
    """
    person = getattr(akteur, "person", akteur)
    daten = {k: _json(v) for k, v in (daten or {}).items()}
    kontext = {**(_aufgabe_kontext(aufgabe_id) if aufgabe_id else {}), **(kontext or {})}
    if kontext:
        daten[KONTEXT] = _json(kontext)
    return Protokolleintrag.objects.create(
        akteur=person,
        objekt_typ=objekt_typ,
        objekt_id=objekt_id,
        aktion=aktion,
        aufgabe_id=aufgabe_id,
        daten=daten,
    )


def aenderungen(alt, neu):
    """Dict ``{feld: [alt, neu]}`` für alle geänderten Felder."""
    return {
        feld: [_json(alt.get(feld)), _json(wert)]
        for feld, wert in neu.items()
        if alt.get(feld) != wert
    }
