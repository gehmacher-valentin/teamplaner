"""Name, Favicons, App-Icons und Symbol im Kopf (Quelle: docs/marke)."""

import json
from pathlib import Path

import pytest
from django.conf import settings
from django.test import Client
from PIL import Image

from .conftest import BL, angemeldet

pytestmark = pytest.mark.django_db

STATIC = Path(settings.BASE_DIR) / "static"
ICON_LINKS = [
    'rel="icon" href="/static/favicon.ico"',
    'rel="icon" href="/static/favicon.svg"',
    'rel="apple-touch-icon" href="/static/apple-touch-icon.png"',
    'rel="manifest" href="/static/manifest.json"',
]


def test_seiten_verweisen_auf_icons_und_symbol(konten):
    inhalt = angemeldet(konten[BL]).get("/teamplaner/").content.decode()
    for link in ICON_LINKS:
        assert link in inhalt
    assert 'src="/static/marke/symbol-ohne-kachel.svg"' in inhalt
    assert 'alt="">Tagora</a>' in inhalt and "– Tagora</title>" in inhalt


def test_anmeldung_verweist_auf_icons_und_symbol():
    inhalt = Client().get("/anmelden/").content.decode()
    for link in ICON_LINKS:
        assert link in inhalt
    assert 'src="/static/marke/symbol.svg"' in inhalt
    assert 'alt="">Tagora</div>' in inhalt and "– Tagora</title>" in inhalt


@pytest.mark.parametrize(("datei", "groesse"), [
    ("apple-touch-icon.png", (180, 180)),
    ("marke/icon-192.png", (192, 192)),
    ("marke/icon-512.png", (512, 512)),
    ("marke/icon-maskable-512.png", (512, 512)),
])
def test_png_icons_haben_angegebene_groesse(datei, groesse):
    with Image.open(STATIC / datei) as bild:
        assert bild.size == groesse


def test_favicon_ico_enthaelt_16_32_48():
    with Image.open(STATIC / "favicon.ico") as bild:
        assert {(16, 16), (32, 32), (48, 48)} <= set(bild.info["sizes"])


def test_manifest_nennt_nur_vorhandene_icons():
    manifest = json.loads((STATIC / "manifest.json").read_text())
    for icon in manifest["icons"]:
        with Image.open(STATIC / icon["src"]) as bild:
            assert f"{bild.size[0]}x{bild.size[1]}" == icon["sizes"]
