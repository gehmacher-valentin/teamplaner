"""Feieranimation: nur wenn eingeschaltet und nur beim Erledigen; sichere Weiterleitung."""

import importlib

import pytest
from django.apps import apps
from django.test import Client

from kern.models import Konto, Protokolleintrag, Rolle, Systemeinstellungen

from .conftest import angemeldet as eingeloggt

pytestmark = pytest.mark.django_db


def angemeldet(konto, feiern):
    konto.feier_animation = feiern
    konto.save(update_fields=["feier_animation"])
    c = Client()
    c.force_login(konto)
    return c


def test_standard_ist_an(konten):
    assert Systemeinstellungen.laden().feier_animation_standard is True
    assert konten[Rolle.MITARBEITER].feier_animation is True


@pytest.mark.parametrize("vorgabe", [True, False])
def test_neues_konto_uebernimmt_vorgabe(bereich_a, vorgabe):
    Systemeinstellungen.objects.update_or_create(pk=1, defaults={"feier_animation_standard": vorgabe})
    konto = Konto.objects.anlegen("neu@example.test", anzeigename="Person 50", bereich=bereich_a)
    konto.refresh_from_db()
    assert konto.feier_animation is vorgabe


def test_vorgabe_aendert_bestehende_konten_nicht(konten):
    konto = konten[Rolle.MITARBEITER]
    eingeloggt(konten[Rolle.ADMIN]).post("/einstellungen/allgemein/", {"feld": "feier_animation_standard"})
    assert Systemeinstellungen.laden().feier_animation_standard is False
    konto.refresh_from_db()
    assert konto.feier_animation is True
    eintrag = Protokolleintrag.objects.get(objekt_typ="einstellungen", aktion="geaendert")
    assert eintrag.daten == {"feier_animation_standard": [True, False]}


def test_vorgabe_nur_fuer_admin(konten):
    antwort = eingeloggt(konten[Rolle.BEREICHSLEITUNG]).post("/einstellungen/allgemein/", {"feld": "feier_animation_standard"})
    assert antwort.status_code == 403
    assert Systemeinstellungen.laden().feier_animation_standard is True


def test_datenmigration_schaltet_alle_konten_ein(konten):
    Konto.objects.update(feier_animation=False)
    migration = importlib.import_module("kern.migrations.0014_feier_animation_standard")
    migration.alle_konten_feiern(apps, None)
    assert set(Konto.objects.values_list("feier_animation", flat=True)) == {True}


def test_htmx_ausloeser_nur_wenn_eingeschaltet(konten, aufgabe):
    c = angemeldet(konten[Rolle.MITARBEITER], True)
    antwort = c.post(f"/aufgaben/{aufgabe.pk}/erledigt/", {"erledigt": "1", "zeile": "1"}, HTTP_HX_REQUEST="true")
    assert antwort["HX-Trigger"] == "feiern"
    # Wieder öffnen feiert nicht
    antwort = c.post(f"/aufgaben/{aufgabe.pk}/erledigt/", {"erledigt": "0", "zeile": "1"}, HTTP_HX_REQUEST="true")
    assert "HX-Trigger" not in antwort


def test_ausgeschaltet_kein_ausloeser(konten, aufgabe):
    c = angemeldet(konten[Rolle.MITARBEITER], False)
    antwort = c.post(f"/aufgaben/{aufgabe.pk}/erledigt/", {"erledigt": "1", "zeile": "1"}, HTTP_HX_REQUEST="true")
    assert "HX-Trigger" not in antwort


def test_nach_weiterleitung_einmal_abgespielt(konten, aufgabe):
    c = angemeldet(konten[Rolle.MITARBEITER], True)
    seite = c.post(f"/aufgaben/{aufgabe.pk}/erledigt/", {"erledigt": "1"}, follow=True).content.decode()
    assert 'data-feiern="1"' in seite
    assert 'data-feiern="1"' not in c.get(f"/aufgaben/{aufgabe.pk}/").content.decode()


def test_keine_weiterleitung_auf_fremde_seiten(konten, aufgabe):
    c = angemeldet(konten[Rolle.MITARBEITER], False)
    antwort = c.post(f"/aufgaben/{aufgabe.pk}/erledigt/", {"erledigt": "1", "weiter": "https://boese.example/"})
    assert antwort.url == f"/aufgaben/{aufgabe.pk}/"
    antwort = c.post(f"/aufgaben/{aufgabe.pk}/erledigt/", {"erledigt": "0", "weiter": "/meine-aufgaben/"})
    assert antwort.url == "/meine-aufgaben/"
