"""Kommentare anlegen und bearbeiten: Erwähnungen aus dem Browser übernehmen, beim Bearbeiten zurück in
lesbaren Text wandeln, Änderungen nachvollziehbar protokollieren (#145)."""

import json

from django.db import transaction
from django.utils import timezone

from kern.models import Person
from kern.protokoll import protokollieren

from .dienste import erwaehnung_benachrichtigen, kommentar_benachrichtigen
from .models import Erwaehnung, Kommentar
from .verlauf import ERWAEHNUNG

MAX_ZEICHEN = 5000


def erwaehnungen_einsetzen(text, zuordnung_roh):
    """Text aus dem Kommentarfeld und die im Browser gewählten Erwähnungen (``{"Anzeigename": id}`` als JSON)
    ergeben den gespeicherten Text mit ``@[id]`` und die erwähnten Personen. Von Hand getippte ``@[id]``
    werden entschärft: Erwähnen geht nur über die Auswahl."""
    text = ERWAEHNUNG.sub(lambda m: f"@ [{m.group(1)}]", text)
    try:
        zuordnung = json.loads(zuordnung_roh or "{}")
    except ValueError:
        zuordnung = {}
    if not isinstance(zuordnung, dict):
        zuordnung = {}
    kandidaten = {p.pk: p for p in Person.objects.filter(pk__in=[v for v in zuordnung.values() if isinstance(v, int)])
                  .select_related("konto", "erstellt_von__konto")}
    erwaehnt = []
    for name, pid in sorted(zuordnung.items(), key=lambda kv: -len(str(kv[0]))):
        person = kandidaten.get(pid)
        if person and f"@{name}" in text:
            text = text.replace(f"@{name}", f"@[{pid}]")
            erwaehnt.append(person)
    return text, erwaehnt


def _personen(text):
    ids = {int(i) for i in ERWAEHNUNG.findall(text)}
    return {p.pk: p for p in Person.objects.filter(pk__in=ids)}


def als_eingabe(kommentar):
    """Text fürs Bearbeiten: ``@[id]`` als ``@Anzeigename`` (heutiger Name) und die Zuordnung dazu, damit
    bestehende Erwähnungen beim Speichern erhalten bleiben."""
    personen = _personen(kommentar.text)
    zuordnung = {}

    def ersetzen(treffer):
        person = personen.get(int(treffer.group(1)))
        if person is None:
            return treffer.group(0)
        zuordnung[person.anzeigename] = person.pk
        return f"@{person.anzeigename}"

    return ERWAEHNUNG.sub(ersetzen, kommentar.text), zuordnung


def als_anzeige(text):
    """Lesbarer Text fürs Protokoll: Erwähnungen mit Namen statt Nummer."""
    personen = _personen(text)
    return ERWAEHNUNG.sub(lambda m: f"@{personen[int(m.group(1))].anzeigename}" if int(m.group(1)) in personen
                          else m.group(0), text)


def anlegen(konto, aufgabe, text, zuordnung_roh):
    text, erwaehnt = erwaehnungen_einsetzen(text, zuordnung_roh)
    with transaction.atomic():
        kommentar = Kommentar.objects.create(aufgabe=aufgabe, autor=konto.person, text=text)
        Erwaehnung.objects.bulk_create([Erwaehnung(kommentar=kommentar, person=p) for p in erwaehnt])
        erwaehnung_benachrichtigen(konto, kommentar, erwaehnt)
        kommentar_benachrichtigen(konto, kommentar, erwaehnt)
    return kommentar


def aendern(konto, kommentar, text, zuordnung_roh):
    """Neuer Text für einen eigenen Kommentar. Erwähnungen folgen dem neuen Stand; benachrichtigt werden nur
    neu Erwähnte, nicht die schon Erwähnten und nicht die verantwortliche Person. Ein Protokolleintrag hält
    alten und neuen Text fest (im Verlauf der Aufgabe steht nur „bearbeitet“)."""
    text, erwaehnt = erwaehnungen_einsetzen(text, zuordnung_roh)
    if text == kommentar.text:
        return kommentar
    with transaction.atomic():
        alt = kommentar.text
        kommentar.text, kommentar.bearbeitet_am = text, timezone.now()
        kommentar.save(update_fields=["text", "bearbeitet_am"])
        bisher = set(kommentar.erwaehnungen.values_list("person_id", flat=True))
        jetzt = {p.pk for p in erwaehnt}
        kommentar.erwaehnungen.exclude(person_id__in=jetzt).delete()
        neu = [p for p in erwaehnt if p.pk not in bisher]
        Erwaehnung.objects.bulk_create([Erwaehnung(kommentar=kommentar, person=p) for p in neu])
        erwaehnung_benachrichtigen(konto, kommentar, neu)
        protokollieren(konto, "kommentar", kommentar.pk, "geaendert", {"text": [als_anzeige(alt), als_anzeige(text)]},
                       aufgabe_id=kommentar.aufgabe_id)
    return kommentar


def loeschen(konto, kommentar):
    """Gelöschte Kommentare bleiben im Protokoll nachvollziehbar."""
    with transaction.atomic():
        protokollieren(konto, "kommentar", kommentar.pk, "geloescht",
                       {"text": als_anzeige(kommentar.text), "autor": kommentar.autor}, aufgabe_id=kommentar.aufgabe_id)
        kommentar.delete()
