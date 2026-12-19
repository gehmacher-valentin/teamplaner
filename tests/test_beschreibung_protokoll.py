"""Beschreibung bearbeiten (#143): der Text wird sofort gespeichert, Protokoll und Benachrichtigung entstehen einmal
je Bearbeitung (Editor verlassen, Zeitüberschreitung, andere Änderung), nicht je Zwischenspeicherung."""

from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from kern.models import Protokolleintrag
from projekte import dienste
from projekte.models import Aufgabe, TextBearbeitung
from zusammenarbeit.models import Benachrichtigung, Benachrichtigungsart

from .conftest import BL, L, M, P, angemeldet, nichts_geaendert

pytestmark = pytest.mark.django_db


@pytest.fixture
def aufgabe_m(aufgabe, konten):
    Aufgabe.objects.filter(pk=aufgabe.pk).update(verantwortlich=konten[M].person, beschreibung="<p>Start</p>")
    return Aufgabe.objects.get(pk=aufgabe.pk)


def text_speichern(konto, aufgabe, text):
    a = Aufgabe.objects.get(pk=aufgabe.pk)
    antwort = angemeldet(konto).post(f"/aufgaben/{a.pk}/feld/", {
        "ansicht": "detail", "feld": "beschreibung", "wert": text, "version": a.version}, HTTP_HX_REQUEST="true")
    assert antwort.status_code == 200
    return antwort


def abschliessen(konto, aufgabe):
    return angemeldet(konto).post(f"/aufgaben/{aufgabe.pk}/beschreibung/fertig/")


def eintraege(aufgabe, feld="beschreibung"):
    return list(Protokolleintrag.objects.filter(objekt_typ="aufgabe", aktion="geaendert", aufgabe_id=aufgabe.pk,
                                                daten__has_key=feld).order_by("id"))


def hinweise(konto):
    return Benachrichtigung.objects.filter(empfaenger=konto.person, art=Benachrichtigungsart.AUFGABE_GEAENDERT).count()


def test_ein_eintrag_je_bearbeitung(konten, aufgabe_m):
    for text in ("<p>Start und</p>", "<p>Start und mehr</p>", "<p>Start und mehr Text</p>"):
        text_speichern(konten[P], aufgabe_m, text)
    assert Aufgabe.objects.get(pk=aufgabe_m.pk).beschreibung == "<p>Start und mehr Text</p>"  # sofort gespeichert
    assert eintraege(aufgabe_m) == [] and hinweise(konten[M]) == 0
    sitzung = TextBearbeitung.objects.get(aufgabe=aufgabe_m, konto=konten[P])
    assert sitzung.alt == "<p>Start</p>"

    assert abschliessen(konten[P], aufgabe_m).status_code == 204
    (eintrag,) = eintraege(aufgabe_m)
    assert eintrag.akteur == konten[P].person and eintrag.daten["beschreibung"] == ["…", "…"]
    assert hinweise(konten[M]) == 1
    assert not TextBearbeitung.objects.exists()
    assert abschliessen(konten[P], aufgabe_m).status_code == 204  # nichts mehr offen: nichts passiert
    assert len(eintraege(aufgabe_m)) == 1


def test_zeitueberschreitung_schliesst_ab(konten, aufgabe_m, settings):
    settings.TEAMPLANER_TEXT_SITZUNG_SEKUNDEN = 300
    text_speichern(konten[P], aufgabe_m, "<p>Neu</p>")
    jetzt = timezone.now()
    assert dienste.bearbeitungen_abschliessen(jetzt + timedelta(seconds=290)) == 0
    assert dienste.bearbeitungen_abschliessen(jetzt + timedelta(seconds=310)) == 1
    assert len(eintraege(aufgabe_m)) == 1 and hinweise(konten[M]) == 1


def test_versanddienst_schliesst_liegengebliebene_ab(konten, aufgabe_m, settings):
    text_speichern(konten[P], aufgabe_m, "<p>Neu</p>")
    TextBearbeitung.objects.update(zuletzt_am=timezone.now() - timedelta(hours=1))
    call_command("mails_versenden")
    assert len(eintraege(aufgabe_m)) == 1 and not TextBearbeitung.objects.exists()


def test_am_ende_wie_vorher_kein_eintrag(konten, aufgabe_m):
    text_speichern(konten[P], aufgabe_m, "<p>Zwischendurch</p>")
    text_speichern(konten[P], aufgabe_m, "<p>Start</p>")
    abschliessen(konten[P], aufgabe_m)
    assert eintraege(aufgabe_m) == [] and hinweise(konten[M]) == 0 and not TextBearbeitung.objects.exists()


def test_andere_person_dazwischen_reihenfolge_stimmt(konten, aufgabe_m):
    text_speichern(konten[P], aufgabe_m, "<p>Von P</p>")
    text_speichern(konten[BL], aufgabe_m, "<p>Von BL</p>")
    # Die Bearbeitung von P ist mit dem Stand vor BL abgeschlossen, BL hat jetzt eine eigene
    assert [e.akteur for e in eintraege(aufgabe_m)] == [konten[P].person]
    assert list(TextBearbeitung.objects.values_list("konto", flat=True)) == [konten[BL].pk]
    abschliessen(konten[BL], aufgabe_m)
    assert [e.akteur for e in eintraege(aufgabe_m)] == [konten[P].person, konten[BL].person]


def test_statusaenderung_waehrend_bearbeitung(konten, aufgabe_m):
    text_speichern(konten[P], aufgabe_m, "<p>Neu</p>")
    dienste.erledigt_setzen(konten[P], Aufgabe.objects.get(pk=aufgabe_m.pk), True)
    ids = list(Protokolleintrag.objects.filter(objekt_typ="aufgabe", aufgabe_id=aufgabe_m.pk, aktion="geaendert")
               .order_by("id").values_list("daten", flat=True))
    assert ["beschreibung" in d for d in ids] == [True, False]  # Beschreibung vor dem Status
    assert not TextBearbeitung.objects.exists()


def test_beschreibung_und_anderes_feld_zugleich(konten, aufgabe_m):
    a = Aufgabe.objects.get(pk=aufgabe_m.pk)
    dienste.aufgabe_speichern(konten[P], a, {"beschreibung": "<p>Neu</p>", "titel": "Neuer Titel"}, a.version)
    (titel,) = eintraege(aufgabe_m, "titel")
    assert "beschreibung" not in titel.daten and eintraege(aufgabe_m) == []
    dienste.bearbeitung_abschliessen(konten[P], aufgabe_m.pk)
    assert len(eintraege(aufgabe_m)) == 1


def test_ohne_bearbeitungsrecht_kein_abschluss(konten, aufgabe_m):
    text_speichern(konten[P], aufgabe_m, "<p>Neu</p>")
    with nichts_geaendert(Protokolleintrag, TextBearbeitung):
        assert abschliessen(konten[L], aufgabe_m).status_code == 403
        assert angemeldet(konten[P]).get(f"/aufgaben/{aufgabe_m.pk}/beschreibung/fertig/").status_code == 405


def test_editor_kennt_die_adresse(konten, aufgabe_m):
    seite = angemeldet(konten[P]).get(f"/aufgaben/{aufgabe_m.pk}/").content.decode()
    assert f'data-abschluss="/aufgaben/{aufgabe_m.pk}/beschreibung/fertig/"' in seite


def test_aufgabe_geloescht_mit_offener_bearbeitung(konten, aufgabe_m):
    text_speichern(konten[P], aufgabe_m, "<p>Neu</p>")
    dienste.aufgabe_loeschen(konten[P], Aufgabe.objects.get(pk=aufgabe_m.pk))
    assert not TextBearbeitung.objects.exists()
    assert dienste.bearbeitungen_abschliessen(timezone.now() + timedelta(days=1)) == 0

