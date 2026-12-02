"""Bild-Anhänge öffnen im Overlay (frontend/src/lib/lightbox.ts): nur Bild-Kacheln tragen ``data-lightbox``
mit Adresse und Dateiname, PDFs und andere Dateien nicht. Die Links bleiben Links in einen neuen Tab."""

import re
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from kern.models import Rolle
from notizen.models import Notiz, NotizAnhang, Ordner
from zusammenarbeit.models import Anhang

from .conftest import angemeldet
from .test_pdf_vorschau import bild_pdf

pytestmark = pytest.mark.django_db
M = Rolle.MITARBEITER


def png():
    puffer = BytesIO()
    Image.new("RGB", (10, 10), "green").save(puffer, "PNG")
    return puffer.getvalue()


def kacheln(html):
    return re.findall(r'<div class="anhang-kachel(?: [^"]*)?"[^>]*>', html)


def pruefen(html, adresse):
    zeilen = kacheln(html)
    assert len(zeilen) == 3
    mit = [z for z in zeilen if "data-lightbox" in z]
    assert len(mit) == 1 and 'data-name="Foto &quot;1&quot;.png"' in mit[0] and f'data-adresse="{adresse}"' in mit[0]
    assert re.search(rf'<a class="anhang-kachel__vorschau" href="{adresse}" target="_blank"', html)


@pytest.fixture
def medien(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


def hochladen(c, ziel):
    for name, daten, typ in (('Foto "1".png', png(), "image/png"), ("plan.pdf", bild_pdf("red"), "application/pdf"),
                             ("liste.txt", b"x", "text/plain")):
        assert c.post(ziel, {"datei": SimpleUploadedFile(name, daten, content_type=typ)}).status_code == 302


def test_aufgabe(konten, aufgabe, medien):
    c = angemeldet(konten[M])
    hochladen(c, f"/aufgaben/{aufgabe.pk}/anhaenge/")
    bild = Anhang.objects.get(content_type="image/png")
    pruefen(c.get(f"/aufgaben/{aufgabe.pk}/").content.decode(), f"/anhaenge/{bild.pk}/")


def test_notiz(konten, medien):
    ordner = Ordner.objects.create(name="Fotos", erstellt_von=konten[M].person)
    ordner.mitglieder.add(konten[M])
    notiz = Notiz.objects.create(ordner=ordner, titel="Halle", text="")
    c = angemeldet(konten[M])
    hochladen(c, f"/notizen/{notiz.pk}/anhaenge/")
    bild = NotizAnhang.objects.get(content_type="image/png")
    pruefen(c.get(f"/notizen/{notiz.pk}/").content.decode(), f"/notizen/anhaenge/{bild.pk}/")
