"""Notizen und Anhänge bleiben nicht im Browser-Cache (``Cache-Control: no-store``), beim Abmelden leert
``Clear-Site-Data`` den Cache, damit auf gemeinsam genutzten Rechnern nichts über „Zurück“ wieder auftaucht."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from notizen.models import Notiz, NotizAnhang, Ordner
from zusammenarbeit.models import Anhang

from .conftest import M, P, angemeldet
from .test_pdf_vorschau import bild_pdf

pytestmark = pytest.mark.django_db


def ohne_cache(antwort):
    return "no-store" in antwort.get("Cache-Control", "")


@pytest.fixture
def medien(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def ordner(konten):
    o = Ordner.objects.create(name="Intern", erstellt_von=konten[P].person)
    o.mitglieder.add(konten[P], konten[M])
    return o


def test_notiz_seiten(konten, ordner, medien):
    c = angemeldet(konten[P])
    notiz = Notiz.objects.create(ordner=ordner, titel="Geheim", text="")
    privat = Notiz.objects.create(besitzer=konten[P].person, titel="Privat", text="")
    for adresse in ("/notizen/", f"/notizen/ordner/{ordner.pk}/", f"/notizen/{notiz.pk}/", f"/notizen/{privat.pk}/",
                    f"/notizen/neu/?ordner={ordner.pk}", "/notizen/ordner/neu/",
                    f"/notizen/ordner/{ordner.pk}/bearbeiten/"):
        antwort = c.get(adresse)
        assert antwort.status_code == 200 and ohne_cache(antwort), adresse
    antwort = c.post("/notizen/speichern/", {"notiz": notiz.pk, "ordner": "", "version": notiz.version,
                                             "titel": "Geheim", "text": "neu"}, HTTP_HX_REQUEST="true")
    assert antwort.status_code == 200 and ohne_cache(antwort)
    for pfad in ("start", "anwesend"):
        antwort = c.post(f"/notizen/{notiz.pk}/{pfad}/", "{}", content_type="application/json")
        assert ohne_cache(antwort), pfad


def test_notiz_anhaenge(konten, ordner, medien):
    c = angemeldet(konten[M])
    notiz = Notiz.objects.create(ordner=ordner, titel="Pläne", text="")
    antwort = c.post(f"/notizen/{notiz.pk}/anhaenge/",
                     {"datei": SimpleUploadedFile("p.pdf", bild_pdf("red"), content_type="application/pdf")})
    assert ohne_cache(antwort)
    anhang = NotizAnhang.objects.get()
    for adresse in (f"/notizen/anhaenge/{anhang.pk}/", f"/notizen/anhaenge/{anhang.pk}/vorschau/"):
        antwort = c.get(adresse)
        assert antwort.status_code == 200 and ohne_cache(antwort), adresse


def test_aufgaben_anhaenge(konten, aufgabe, medien):
    c = angemeldet(konten[M])
    c.post(f"/aufgaben/{aufgabe.pk}/anhaenge/",
           {"datei": SimpleUploadedFile("p.pdf", bild_pdf("red"), content_type="application/pdf")})
    anhang = Anhang.objects.get()
    for adresse in (f"/anhaenge/{anhang.pk}/", f"/anhaenge/{anhang.pk}/vorschau/"):
        antwort = c.get(adresse)
        assert antwort.status_code == 200 and antwort["Cache-Control"] == "no-store", adresse


def test_abmelden_leert_den_browser_cache(konten):
    c = angemeldet(konten[M])
    antwort = c.post("/abmelden/")
    assert antwort.status_code == 302 and antwort["Clear-Site-Data"] == '"cache"'
    assert "_auth_user_id" not in c.session
