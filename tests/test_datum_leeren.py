"""Nicht verpflichtende Datumsfelder haben einen ×-Knopf zum Leeren (#144): am Handy (iOS) lassen sich
Datumsfelder sonst nicht leeren. Pflichtfelder und die Fälligkeit wiederkehrender Aufgaben bekommen keinen."""

import re
from datetime import date

import pytest

from bestellungen.models import Bestellung
from projekte.models import Aufgabe

from .conftest import A, P, angemeldet

pytestmark = pytest.mark.django_db
KNOPF = "data-datum-leeren"


def felder_mit_knopf(html):
    """Namen bzw. Beschriftungen der Datumsfelder, die in einem .datumsfeld mit Knopf stehen."""
    ergebnis = []
    for block in re.findall(r'<span class="datumsfeld"[^>]*>(.*?)</button>', html, re.S):
        if KNOPF in block:
            feld = re.search(r'<input[^>]*type="date"[^>]*>', block).group(0)
            label = re.search(r'aria-label="([^"]+)"', feld)
            ergebnis.append(label.group(1) if label else re.search(r'name="([^"]+)"', feld).group(1))
    return ergebnis


def test_aufgabendetail_beginn_faellig_und_enddatum(konten, aufgabe):
    Aufgabe.objects.filter(pk=aufgabe.pk).update(beginn_am=date(2026, 12, 1), faellig_am=date(2026, 12, 18))
    seite = angemeldet(konten[P]).get(f"/aufgaben/{aufgabe.pk}/").content.decode()
    assert {"Beginn", "Fällig"} <= set(felder_mit_knopf(seite))
    assert '<span class="datumsfeld">' in seite  # gefüllt: Knopf sichtbar (kein data-leer)


def test_leeres_feld_traegt_data_leer(konten, aufgabe):
    seite = angemeldet(konten[P]).get(f"/aufgaben/{aufgabe.pk}/").content.decode()
    assert '<span class="datumsfeld" data-leer>' in seite


def test_wiederkehrend_kein_knopf_bei_faellig(konten, aufgabe):
    Aufgabe.objects.filter(pk=aufgabe.pk).update(faellig_am=date(2026, 12, 18),
                                                 wiederholung={"frequenz": "woechentlich", "intervall": 1})
    seite = angemeldet(konten[P]).get(f"/aufgaben/{aufgabe.pk}/").content.decode()
    mit_knopf = felder_mit_knopf(seite)
    assert "Fällig" not in mit_knopf and "Enddatum der Wiederholung" in mit_knopf


def test_projektliste_faellig(konten, aufgabe):
    Aufgabe.objects.filter(pk=aufgabe.pk).update(faellig_am=date(2026, 12, 18))
    seite = angemeldet(konten[P]).get(f"/projekte/{aufgabe.projekt_id}/").content.decode()
    assert "Fällig am" in felder_mit_knopf(seite)


def test_bestellungen_ohne_knopf_beim_pflichtfeld(konten):
    Bestellung.objects.create(bedarf="Schrauben", aufnahmedatum=date(2026, 12, 1), bestellt_am=date(2026, 12, 2))
    seite = angemeldet(konten[P]).get("/bestellungen/").content.decode()
    mit_knopf = felder_mit_knopf(seite)
    assert mit_knopf.count("Bestellt am") == 2 and mit_knopf.count("Liefertermin") == 2  # Zeile und neue Zeile
    assert "Aufnahmedatum" not in mit_knopf


def test_kalender_bis(konten):
    seite = angemeldet(konten[A]).get("/einstellungen/kalender/").content.decode()
    assert "bis" in felder_mit_knopf(seite)


def test_leeres_datum_wird_gespeichert(client_fuer, konten, aufgabe):
    """Was der Knopf schickt (leerer Wert), nimmt der Server an (unverändert seit vorher, zur Sicherheit)."""
    Aufgabe.objects.filter(pk=aufgabe.pk).update(faellig_am=date(2026, 12, 18))
    aufgabe.refresh_from_db()
    antwort = client_fuer(konten[P]).post(f"/aufgaben/{aufgabe.pk}/feld/", {
        "ansicht": "detail", "feld": "faellig_am", "wert": "", "version": aufgabe.version}, HTTP_HX_REQUEST="true")
    assert antwort.status_code == 200 and Aufgabe.objects.get(pk=aufgabe.pk).faellig_am is None
