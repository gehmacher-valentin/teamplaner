"""Projektmitglieder: Verantwortliche und Projektleitung automatisch aufnehmen (pro Projekt abschaltbar),
nur hinzufügen, nie entfernen."""

from datetime import date

import pytest

from kern.models import Person, Protokolleintrag
from projekte import dienste
from projekte.models import Aufgabe, Projekt, Status
from projekte.wiederholung import regel_bauen

from .conftest import BL, MI, A, M, P, angemeldet

pytestmark = pytest.mark.django_db


def aufgenommen(projekt):
    return Protokolleintrag.objects.filter(objekt_typ="projekt", objekt_id=projekt.pk, aktion="mitglied_aufgenommen")


def feld(konto, aufgabe, wert):
    aufgabe.refresh_from_db()
    return angemeldet(konto).post(f"/aufgaben/{aufgabe.pk}/feld/", {
        "feld": "verantwortlich", "wert": "" if wert is None else wert.pk, "version": aufgabe.version})


def test_neues_projekt_hat_option_an(konten):
    assert Projekt.objects.create(name="Halle 3").verantwortliche_als_mitglieder
    seite = angemeldet(konten[P]).get("/projekte/neu/").content.decode()
    assert 'name="verantwortliche_als_mitglieder"' in seite
    assert "Verantwortliche automatisch als Mitglieder aufnehmen" in seite


def test_zuweisung_ueber_feld_nimmt_auf(konten, aufgabe, person_a):
    projekt = aufgabe.projekt
    assert feld(konten[P], aufgabe, person_a).status_code == 200
    assert person_a in projekt.mitglieder.all()
    eintrag = aufgenommen(projekt).get()
    assert eintrag.daten["person"]["id"] == person_a.pk and eintrag.akteur == konten[P].person


def test_option_aus_aendert_nichts(konten, aufgabe, person_a):
    projekt = aufgabe.projekt
    projekt.verantwortliche_als_mitglieder = False
    projekt.save()
    feld(konten[P], aufgabe, person_a)
    aufgabe.refresh_from_db()
    assert aufgabe.verantwortlich == person_a
    assert not projekt.mitglieder.exists() and not aufgenommen(projekt).exists()


def test_schon_mitglied_kein_doppelter_eintrag(konten, aufgabe, person_a):
    projekt = aufgabe.projekt
    projekt.mitglieder.add(person_a)
    feld(konten[P], aufgabe, person_a)
    assert list(projekt.mitglieder.all()) == [person_a] and not aufgenommen(projekt).exists()
    # Abgeben und wieder zuweisen: weiterhin Mitglied, ein Eintrag höchstens beim ersten Aufnehmen
    feld(konten[P], aufgabe, None)
    feld(konten[P], aufgabe, person_a)
    assert list(projekt.mitglieder.all()) == [person_a] and not aufgenommen(projekt).exists()


def test_abgeben_und_loeschen_entfernt_nicht(konten, aufgabe, person_a, person_b):
    projekt = aufgabe.projekt
    feld(konten[P], aufgabe, person_a)
    feld(konten[P], aufgabe, person_b)
    assert set(projekt.mitglieder.all()) == {person_a, person_b}
    dienste.aufgabe_loeschen(konten[P], aufgabe)
    assert set(projekt.mitglieder.all()) == {person_a, person_b}


def test_beim_anlegen(konten, projekt, abschnitt, person_a):
    dienste.aufgabe_anlegen(konten[P], projekt, abschnitt, "Fundament", verantwortlich=person_a)
    assert person_a in projekt.mitglieder.all()
    dienste.aufgabe_anlegen(konten[P], projekt, abschnitt, "Ohne Verantwortliche")
    assert projekt.mitglieder.count() == 1


def test_bei_unteraufgaben(konten, aufgabe, person_a):
    antwort = angemeldet(konten[P]).post(f"/aufgaben/{aufgabe.pk}/unteraufgaben/",
                                         {"titel": "Platten", "verantwortlich": person_a.pk, "faellig_am": MI.isoformat()})
    assert antwort.status_code == 302
    assert person_a in aufgabe.projekt.mitglieder.all()


def test_mitarbeiterin_als_mitglied_nimmt_auf(konten, aufgabe, person_a):
    """Auch wer selbst nur über die Mitgliedschaft bearbeiten darf, löst das Aufnehmen aus."""
    aufgabe.projekt.mitglieder.add(konten[M].person)
    assert feld(konten[M], aufgabe, person_a).status_code == 200
    assert person_a in aufgabe.projekt.mitglieder.all()


def test_wiederholung_nimmt_verantwortliche_auf(konten, aufgabe, person_a):
    """Die Folgeaufgabe übernimmt die verantwortliche Person und nimmt sie auf (hier war sie, direkt
    in der Datenbank gesetzt, noch kein Mitglied)."""
    projekt = aufgabe.projekt
    aufgabe.verantwortlich = person_a
    aufgabe.faellig_am = date(2026, 10, 19)
    aufgabe.wiederholung = regel_bauen("woechentlich", 1, (), None, aufgabe.faellig_am)
    aufgabe.save()
    dienste.erledigt_setzen(konten[P], aufgabe, True)
    folge = Aufgabe.objects.get(wiederholt_von=aufgabe)
    assert folge.verantwortlich == person_a and person_a in projekt.mitglieder.all()


def test_projektleitung_beim_anlegen(konten):
    leitung = konten[BL].person
    angemeldet(konten[P]).post("/projekte/neu/", {"name": "Halle 3", "farbe": "blau", "projektleitung": leitung.pk,
                                                 "verantwortliche_als_mitglieder": "on"})
    projekt = Projekt.objects.get(name="Halle 3")
    assert list(projekt.mitglieder.all()) == [leitung] and aufgenommen(projekt).count() == 1


def test_projektleitung_beim_anlegen_ohne_option(konten):
    angemeldet(konten[P]).post("/projekte/neu/", {"name": "Halle 3", "farbe": "blau",
                                                 "projektleitung": konten[BL].person.pk})
    projekt = Projekt.objects.get(name="Halle 3")
    assert not projekt.verantwortliche_als_mitglieder and not projekt.mitglieder.exists()


def bearbeiten(konto, projekt, **extra):
    daten = {"name": projekt.name, "farbe": projekt.farbe, **extra}
    return angemeldet(konto).post(f"/projekte/{projekt.pk}/bearbeiten/", daten)


def test_projektleitung_aendern(konten, projekt, person_a):
    """Fixture: Projektleitung gesetzt, aber noch kein Mitglied. Nur die Änderung nimmt auf."""
    bearbeiten(konten[P], projekt, projektleitung=projekt.projektleitung_id, verantwortliche_als_mitglieder="on")
    assert not projekt.mitglieder.exists()
    assert bearbeiten(konten[P], projekt, projektleitung=person_a.pk, verantwortliche_als_mitglieder="on").status_code == 302
    assert list(projekt.mitglieder.all()) == [person_a]
    # Projektleitung im Formular wieder aus den Mitgliedern genommen: bleibt draußen, solange sie gleich bleibt
    bearbeiten(konten[P], projekt, projektleitung=person_a.pk, verantwortliche_als_mitglieder="on")
    assert not projekt.mitglieder.exists()


def test_projektleitung_aendern_ohne_option(konten, projekt, person_a):
    bearbeiten(konten[P], projekt, projektleitung=person_a.pk)
    projekt.refresh_from_db()
    assert projekt.projektleitung == person_a and not projekt.mitglieder.exists()


def test_nachtraeglich_einschalten_zieht_nicht_nach(konten, aufgabe, person_a):
    projekt = aufgabe.projekt
    projekt.verantwortliche_als_mitglieder = False
    projekt.save()
    feld(konten[P], aufgabe, person_a)
    bearbeiten(konten[A], projekt, projektleitung=projekt.projektleitung_id, verantwortliche_als_mitglieder="on")
    projekt.refresh_from_db()
    assert projekt.verantwortliche_als_mitglieder and not projekt.mitglieder.exists()
    # Künftige Zuweisungen wirken wieder
    neu = Person.objects.create(anzeigename="Person 12", bereich=person_a.bereich)
    andere = Aufgabe.objects.create(projekt=projekt, titel="Dach", status=Status.standard_offen())
    feld(konten[P], andere, neu)
    assert list(projekt.mitglieder.all()) == [neu]


def test_ausschalten_aendert_bestehende_mitglieder_nicht(konten, aufgabe, person_a):
    projekt = aufgabe.projekt
    feld(konten[P], aufgabe, person_a)
    bearbeiten(konten[P], projekt, projektleitung=projekt.projektleitung_id, mitglieder=[person_a.pk])
    projekt.refresh_from_db()
    assert not projekt.verantwortliche_als_mitglieder and list(projekt.mitglieder.all()) == [person_a]
