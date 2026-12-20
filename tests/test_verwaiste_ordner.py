"""Notizordner ohne verwaltende Person: Liste und Hinweis für Admins, Protokoll bei der Bereinigung (#141)."""

from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from kern.models import Protokolleintrag
from notizen.models import Notiz, NotizAnhang, Ordner
from notizen.rechte import verwaiste_ordner, verwaltende_konten
from verwaltung.aufraeumen import aufraeumen

from .conftest import BL, A, L, M, P, angemeldet, konto_anlegen, nichts_geaendert

pytestmark = pytest.mark.django_db
URL = "/einstellungen/notizordner/"
HINWEIS = "Notizordner ohne verwaltende Person"


def ordner_mit(name, *konten, bereiche=()):
    o = Ordner.objects.create(name=name)
    o.mitglieder.add(*konten)
    o.bereiche.add(*bereiche)
    return o


def namen(qs):
    return set(qs.values_list("name", flat=True))


def test_verwaist_nur_lesende_archivierte_und_admins(konten):
    ordner_mit("Lesend", konten[L])
    ordner_mit("Admin", konten[A])
    archiviert = ordner_mit("Archiviert", konten[BL])
    konten[BL].person.archivieren()
    ordner_mit("Niemand")
    ordner_mit("Mitarbeit", konten[M], konten[L])
    assert namen(verwaiste_ordner()) == {"Lesend", "Admin", "Archiviert", "Niemand"}
    assert archiviert in verwaiste_ordner()


def test_bereiche(konten, bereich_a, bereich_b):
    ordner_mit("Leerer Bereich", bereiche=[bereich_b])
    ordner_mit("Bereich mit Mitarbeit", bereiche=[bereich_a])
    konto_anlegen("Person 12", bereich_b, "lesend")
    ordner_mit("Bereich nur lesend", bereiche=[bereich_b])
    assert namen(verwaiste_ordner()) == {"Leerer Bereich", "Bereich nur lesend"}


def test_gleiche_definition_wie_das_formular(konten, bereich_a, bereich_b):
    """#140 (Formular) und #141 (Liste) zählen dieselben Konten als verwaltend."""
    faelle = [([konten[L]], []), ([konten[A]], []), ([konten[M]], []), ([], [bereich_a]), ([], [bereich_b]),
              ([konten[L], konten[P]], [bereich_b])]
    for i, (mitglieder, bereiche) in enumerate(faelle):
        o = ordner_mit(f"Fall {i}", *mitglieder, bereiche=bereiche)
        assert (o in verwaiste_ordner()) == (not verwaltende_konten(mitglieder, bereiche)), o.name


# --- Seite ---

def test_seite_zeigt_verwaiste_mit_zahlen(konten, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    o = ordner_mit("Altes Labor", konten[L])
    ordner_mit("Gepflegter Ordner", konten[M])
    notiz = Notiz.objects.create(ordner=o, titel="Messwerte", text="x")
    NotizAnhang.objects.create(notiz=notiz, datei=SimpleUploadedFile("a.txt", b"x" * 2048), dateiname="a.txt",
                               groesse=2048, hochgeladen_von=konten[L].person)
    html = angemeldet(konten[A]).get(URL).content.decode()
    assert "Altes Labor" in html and "Gepflegter Ordner" not in html
    zeile = html[html.index(f'id="notizordner-{o.pk}"'):]
    assert konten[L].person.anzeigename in zeile[:zeile.index("Freigeben")]
    assert f'href="/notizen/ordner/{o.pk}/bearbeiten/"' in zeile
    assert f'action="/notizen/ordner/{o.pk}/loeschen/"' in zeile
    assert "2.0 KB" in zeile or "2,0 KB" in zeile or "2 KB" in zeile


def test_niemand_und_alle_ordner(konten):
    ordner_mit("Leer")
    ordner_mit("Gepflegter Ordner", konten[M])
    c = angemeldet(konten[A])
    html = c.get(URL).content.decode()
    assert "Leer" in html and "niemand" in html and "Gepflegter Ordner" not in html
    html = c.get(URL + "?alle=1").content.decode()
    assert "Leer" in html and "Gepflegter Ordner" in html and "ohne Verwaltung" in html


def test_ohne_verwaiste_ordner(konten):
    ordner_mit("Gepflegter Ordner", konten[M])
    html = angemeldet(konten[A]).get(URL).content.decode()
    assert "Alle Gruppenordner haben eine verwaltende Person." in html


@pytest.mark.parametrize("rolle", [BL, P, M, L])
def test_seite_nur_fuer_admins(konten, rolle):
    assert angemeldet(konten[rolle]).get(URL).status_code == 403


# --- Hinweis in der Unternavigation ---

def test_hinweis_fuer_admins(konten):
    ordner_mit("Leer")
    ordner_mit("Lesend", konten[L])
    html = angemeldet(konten[A]).get("/einstellungen/profil/").content.decode()
    assert f"2 {HINWEIS}" in html and '<span class="einst-nav__zahl" aria-hidden="true">2</span>' in html


def test_kein_hinweis_ohne_verwaiste(konten):
    ordner_mit("Gepflegter Ordner", konten[M])
    html = angemeldet(konten[A]).get("/einstellungen/profil/").content.decode()
    assert HINWEIS not in html and "einst-nav__zahl" not in html


@pytest.mark.parametrize("rolle", [BL, P, M, L])
def test_kein_hinweis_fuer_andere(konten, rolle):
    ordner_mit("Leer")
    html = angemeldet(konten[rolle]).get("/einstellungen/profil/").content.decode()
    assert HINWEIS not in html and "/einstellungen/notizordner/" not in html


# --- Freigeben und Löschen aus der Liste ---

def test_admin_gibt_wieder_frei(konten):
    o = ordner_mit("Lesend", konten[L])
    antwort = angemeldet(konten[A]).post(f"/notizen/ordner/{o.pk}/bearbeiten/",
                                         {"name": o.name, "mitglieder": [konten[L].pk, konten[M].pk]})
    assert antwort.status_code == 302
    assert o not in verwaiste_ordner()


def test_loeschen_aus_der_liste(konten, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    o = ordner_mit("Weg", konten[L])
    notiz = Notiz.objects.create(ordner=o, titel="Notiz", text="x")
    NotizAnhang.objects.create(notiz=notiz, datei=SimpleUploadedFile("a.txt", b"x"), dateiname="a.txt", groesse=1,
                               hochgeladen_von=konten[L].person)
    antwort = angemeldet(konten[A]).post(f"/notizen/ordner/{o.pk}/loeschen/", {"weiter": URL + "?alle=1"})
    assert antwort.status_code == 302 and antwort["Location"] == URL + "?alle=1"
    assert not Ordner.objects.exists() and not Notiz.objects.exists() and not NotizAnhang.objects.exists()
    assert Protokolleintrag.objects.filter(objekt_typ="notizordner", aktion="geloescht").exists()


def test_loeschen_fremdes_ziel_wird_ignoriert(konten):
    o = ordner_mit("Weg", konten[L])
    antwort = angemeldet(konten[A]).post(f"/notizen/ordner/{o.pk}/loeschen/", {"weiter": "https://example.org/"})
    assert antwort["Location"] == "/notizen/"


@pytest.mark.parametrize("rolle", [BL, P, M, L])
def test_loeschen_verwaister_ordner_nur_admin(konten, rolle):
    o = ordner_mit("Fremd", konten[L])
    with nichts_geaendert(o):
        antwort = angemeldet(konten[rolle]).post(f"/notizen/ordner/{o.pk}/loeschen/", {"weiter": URL})
    assert antwort.status_code == 403


# --- Bereinigung ---

def test_bereinigung_protokolliert_verwaiste_ordner(konten):
    konto = konten[M]
    verwaist = ordner_mit("Nur noch lesend", konto, konten[L])
    bleibt = ordner_mit("Mit Planer:in", konto, konten[P])
    konto.person.archivieren()
    type(konto.person).objects.filter(pk=konto.person.pk).update(archiviert_am=timezone.now() - timedelta(days=91))
    assert aufraeumen()["deaktivierte_konten"] == 1
    eintraege = Protokolleintrag.objects.filter(objekt_typ="notizordner", aktion="verwaist")
    assert list(eintraege.values_list("objekt_id", flat=True)) == [verwaist.pk]
    assert eintraege.get().daten["name"] == "Nur noch lesend"
    assert bleibt not in verwaiste_ordner()
