"""JPEGs mit Multi-Picture-Segment (Pillow: „MPO“, z. B. iPhone-Fotos mit HDR-Gain-Map) sind Bilder:
Inhaltstyp ``image/jpeg``, Vorschau in der Kachel, Anzeige im Browser statt Download. Ältere, als
``application/octet-stream`` gespeicherte Anhänge korrigiert der Befehl ``anhang_typen``.

Die MPO-Datei entsteht hier mit Pillow (rotes Hauptbild, blaues Zweitbild).
"""

from io import BytesIO, StringIO

import pytest
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from PIL import Image

from kern.models import Rolle
from notizen.models import Notiz, NotizAnhang, Ordner
from zusammenarbeit.anhaenge import dateityp
from zusammenarbeit.models import Anhang

from .conftest import angemeldet
from .test_pdf_vorschau import bild_pdf

pytestmark = pytest.mark.django_db
M, L, P = Rolle.MITARBEITER, Rolle.LESEND, Rolle.PLANER


def mpo():
    rot, blau = Image.new("RGB", (40, 30), "red"), Image.new("RGB", (40, 30), "blue")
    puffer = BytesIO()
    rot.save(puffer, "MPO", save_all=True, append_images=[blau])
    daten = puffer.getvalue()
    with Image.open(BytesIO(daten)) as b:
        assert daten[:3] == b"\xff\xd8\xff" and b.format == "MPO"  # wirklich der Fall aus der Praxis
    return daten


def hochladen(client, ziel, daten=None, name="IMG_0815.JPG"):
    datei = SimpleUploadedFile(name, daten if daten is not None else mpo(), content_type="image/jpeg")
    return client.post(ziel, {"datei": datei})


@pytest.fixture
def medien(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def notiz(konten):
    ordner = Ordner.objects.create(name="Fotos", erstellt_von=konten[P].person)
    ordner.mitglieder.add(konten[M], konten[L])
    return Notiz.objects.create(ordner=ordner, titel="Halle", text="")


def test_dateityp():
    assert dateityp(SimpleUploadedFile("a.jpg", mpo(), content_type="image/jpeg")) == "image/jpeg"
    assert dateityp(SimpleUploadedFile("a.jpg", mpo(), content_type="")) == "image/jpeg"
    # Angabe statt der des Browsers (gespeicherte Dateien)
    assert dateityp(BytesIO(mpo()), angabe="application/octet-stream") == "image/jpeg"
    assert dateityp(BytesIO(b"Hallo"), angabe="application/octet-stream") == "application/octet-stream"


def test_aufgabe_mpo_mit_vorschau_und_inline(konten, aufgabe, medien):
    c = angemeldet(konten[M])
    assert hochladen(c, f"/aufgaben/{aufgabe.pk}/anhaenge/").status_code == 302
    anhang = Anhang.objects.get()
    assert anhang.content_type == "image/jpeg" and anhang.hat_vorschau
    antwort = angemeldet(konten[L]).get(f"/anhaenge/{anhang.pk}/")
    assert antwort.status_code == 200 and antwort["Content-Type"] == "image/jpeg"
    assert "attachment" not in antwort.get("Content-Disposition", "")
    with Image.open(BytesIO(b"".join(antwort.streaming_content))) as b:
        assert b.convert("RGB").getpixel((20, 15))[0] > 200  # das erste (rote) Bild
    seite = c.get(f"/aufgaben/{aufgabe.pk}/").content.decode()
    assert f'<img src="/anhaenge/{anhang.pk}/"' in seite


def test_notiz_mpo_mit_vorschau_und_inline(konten, notiz, medien):
    assert hochladen(angemeldet(konten[M]), f"/notizen/{notiz.pk}/anhaenge/").status_code == 302
    anhang = NotizAnhang.objects.get()
    assert anhang.content_type == "image/jpeg" and anhang.hat_vorschau
    antwort = angemeldet(konten[L]).get(f"/notizen/anhaenge/{anhang.pk}/")
    assert antwort["Content-Type"] == "image/jpeg" and "attachment" not in antwort.get("Content-Disposition", "")
    seite = angemeldet(konten[L]).get(f"/notizen/{notiz.pk}/").content.decode()
    assert f'<img src="/notizen/anhaenge/{anhang.pk}/"' in seite


def test_befehl_korrigiert_alte_anhaenge(konten, aufgabe, notiz, medien):
    person = konten[M].person

    def alt(modell, daten, name, **ziel):
        return modell.objects.create(datei=ContentFile(daten, name=name), dateiname=name, groesse=len(daten),
                                     content_type="application/octet-stream", hochgeladen_von=person, **ziel)

    foto = alt(Anhang, mpo(), "foto.jpg", aufgabe=aufgabe)
    pdf = alt(Anhang, bild_pdf("red"), "plan.pdf", aufgabe=aufgabe)
    zip_ = alt(Anhang, b"PK\x03\x04 kein Bild", "a.zip", aufgabe=aufgabe)
    fehlt = alt(Anhang, mpo(), "weg.jpg", aufgabe=aufgabe)
    (medien / fehlt.datei.name).unlink()
    text = Anhang.objects.create(aufgabe=aufgabe, datei=ContentFile(b"Hallo", name="a.txt"), dateiname="a.txt",
                                 groesse=5, content_type="text/plain", hochgeladen_von=person)
    notiz_foto = alt(NotizAnhang, mpo(), "n.jpg", notiz=notiz)

    ausgabe = StringIO()
    call_command("anhang_typen", stdout=ausgabe)
    assert "Aufgaben: 2 Anhänge korrigiert, 1 PDF-Vorschauen erzeugt, 1 Dateien fehlen" in ausgabe.getvalue()
    assert "Notizen: 1 Anhänge korrigiert, 0 PDF-Vorschauen erzeugt, 0 Dateien fehlen" in ausgabe.getvalue()
    for anhang in (foto, pdf, zip_, fehlt, text, notiz_foto):
        anhang.refresh_from_db()
    assert foto.content_type == "image/jpeg" and foto.hat_vorschau and not foto.vorschau
    assert notiz_foto.content_type == "image/jpeg" and notiz_foto.hat_vorschau
    assert pdf.content_type == "application/pdf" and pdf.vorschau
    assert zip_.content_type == fehlt.content_type == "application/octet-stream"
    assert text.content_type == "text/plain"
    antwort = angemeldet(konten[L]).get(f"/anhaenge/{foto.pk}/")
    assert antwort["Content-Type"] == "image/jpeg" and "attachment" not in antwort.get("Content-Disposition", "")

    # Ein zweiter Lauf ändert nichts mehr
    ausgabe = StringIO()
    call_command("anhang_typen", stdout=ausgabe)
    assert "Aufgaben: 0 Anhänge korrigiert, 0 PDF-Vorschauen erzeugt, 1 Dateien fehlen" in ausgabe.getvalue()
