"""Persönliche To-do-Liste unter „Meine Aufgaben“ (#147)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from kern.models import Protokolleintrag
from projekte.models import ToDo
from verwaltung.aufraeumen import aufraeumen

from .conftest import BL, A, L, M, P, angemeldet, nichts_geaendert

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}
SEITE = "/meine-aufgaben/"


def todo(konto, titel, datum=None, erledigt_vor=None):
    return ToDo.objects.create(besitzer=konto.person, titel=titel, datum=datum,
                               erledigt_am=timezone.now() - erledigt_vor if erledigt_vor is not None else None)


def karte(html):
    anfang = html.index('id="karte-todo"')
    return html[anfang:html.index("</section>", anfang)]


def test_anlegen_mit_und_ohne_datum_reihenfolge(konten):
    c = angemeldet(konten[M])
    heute = timezone.localdate()
    c.post("/todos/", {"titel": "  Ohne   Datum "}, **HX)
    c.post("/todos/", {"titel": "Später", "datum": (heute + timedelta(days=5)).isoformat()}, **HX)
    antwort = c.post("/todos/", {"titel": "Bald", "datum": (heute + timedelta(days=1)).isoformat()}, **HX)
    html = antwort.content.decode()
    assert 'id="karte-todo"' in html and "autofocus" in html  # Fokus bleibt für den nächsten Eintrag
    assert html.index('value="Bald"') < html.index('value="Später"') < html.index('value="Ohne Datum"')
    assert '<span class="zaehler" id="todo-zaehler" data-zaehler>3</span>' in html
    assert not Protokolleintrag.objects.exists()


def test_leerer_titel_legt_nichts_an(konten):
    angemeldet(konten[M]).post("/todos/", {"titel": "   "}, **HX)
    assert not ToDo.objects.exists()


def test_vergangenes_datum_rot_abgehakt_nicht(konten):
    gestern = timezone.localdate() - timedelta(days=3)
    offen = todo(konten[M], "Überfällig", gestern)
    html = karte(angemeldet(konten[M]).get(SEITE).content.decode())
    zeile = html[html.index(f'id="todo-{offen.pk}"'):]
    assert "faellig--ueberfaellig" in zeile[:zeile.index('class="todo__loeschen"')]
    antwort = angemeldet(konten[M]).post(f"/todos/{offen.pk}/erledigt/", {"erledigt": "1"}, **HX)
    zeile = antwort.content.decode()
    assert "data-erledigt" in zeile and "faellig--ueberfaellig" not in zeile and "aufgabe-titel--erledigt" in zeile


def test_abhaken_einblenden_zuruecknehmen(konten):
    t = todo(konten[M], "Schrauben kaufen")
    c = angemeldet(konten[M])
    c.post(f"/todos/{t.pk}/erledigt/", {"erledigt": "1"}, **HX)
    t.refresh_from_db()
    assert t.erledigt_am is not None
    html = karte(c.get(SEITE).content.decode())
    assert "Schrauben kaufen" not in html and "Abgeschlossene einblenden (1)" in html and "data-nur-offen" in html
    assert '<span class="zaehler" id="todo-zaehler" data-zaehler>0</span>' in html
    html = karte(c.get(SEITE + "?todos=alle").content.decode())
    assert "Schrauben kaufen" in html and "Abgeschlossene ausblenden (1)" in html and "data-nur-offen" not in html
    assert 'aria-pressed="true"' in html
    c.post(f"/todos/{t.pk}/erledigt/", {"erledigt": "0"}, **HX)
    t.refresh_from_db()
    assert t.erledigt_am is None


def test_titel_und_datum_aendern(konten):
    t = todo(konten[M], "Alt")
    c = angemeldet(konten[M])
    c.post(f"/todos/{t.pk}/", {"feld": "titel", "wert": "Neu"}, **HX)
    c.post(f"/todos/{t.pk}/", {"feld": "titel", "wert": "   "}, **HX)  # leer: bleibt
    c.post(f"/todos/{t.pk}/", {"feld": "datum", "wert": "2027-01-15"}, **HX)
    t.refresh_from_db()
    assert t.titel == "Neu" and t.datum.isoformat() == "2027-01-15"
    c.post(f"/todos/{t.pk}/", {"feld": "datum", "wert": ""}, **HX)
    t.refresh_from_db()
    assert t.datum is None
    assert c.post(f"/todos/{t.pk}/", {"feld": "besitzer", "wert": "1"}, **HX).status_code == 400


def test_loeschen(konten):
    t = todo(konten[M], "Weg")
    todo(konten[M], "Bleibt")
    antwort = angemeldet(konten[M]).post(f"/todos/{t.pk}/loeschen/", **HX)
    assert antwort.status_code == 200 and 'id="todo-zaehler" data-zaehler hx-swap-oob="true">1<' in antwort.content.decode()
    assert list(ToDo.objects.values_list("titel", flat=True)) == ["Bleibt"]


@pytest.mark.parametrize("rolle", [A, BL, P, L])
def test_fremde_todos_404(konten, rolle):
    t = todo(konten[M], "Privat")
    c = angemeldet(konten[rolle])
    with nichts_geaendert(t):
        for url, daten in ((f"/todos/{t.pk}/", {"feld": "titel", "wert": "x"}),
                           (f"/todos/{t.pk}/erledigt/", {"erledigt": "1"}), (f"/todos/{t.pk}/loeschen/", {})):
            assert c.post(url, daten, **HX).status_code == 404
    assert "Privat" not in c.get(SEITE).content.decode()


def test_lesende_fuehren_eine_liste(konten):
    c = angemeldet(konten[L])
    c.post("/todos/", {"titel": "Auch lesend"}, **HX)
    assert ToDo.objects.get().besitzer == konten[L].person


def test_ohne_js_zurueck_zur_seite(konten):
    c = angemeldet(konten[M])
    antwort = c.post("/todos/", {"titel": "Ohne JS", "weiter": "/meine-aufgaben/?todos=alle"})
    assert antwort.status_code == 302 and antwort["Location"] == "/meine-aufgaben/?todos=alle"
    t = ToDo.objects.get()
    assert c.post(f"/todos/{t.pk}/erledigt/", {"erledigt": "1", "weiter": "https://example.org/"})["Location"] == SEITE


def test_karte_auch_mit_platzhaltern_und_umschalter(konten, platzhalter):
    """Die Karte steht außerhalb der Spalten, die der Umschalter ausblendet."""
    platzhalter.weiterleiten_an.add(konten[M].person)
    todo(konten[M], "Immer sichtbar")
    for zustand in ("", "?zugewiesen=platzhalter"):
        html = angemeldet(konten[M]).get(SEITE + zustand).content.decode()
        raster = html[html.index('id="meine-raster"'):]
        assert raster.index('class="meine-raster__spalte meine-raster__platzhalter"') < raster.index('id="karte-todo"')
        assert "Immer sichtbar" in karte(html)


def test_nicht_in_der_suche(konten):
    todo(konten[M], "Geheimwort4711")
    html = angemeldet(konten[M]).get("/suche/?q=Geheimwort4711").content.decode()
    assert "0 Treffer für „Geheimwort4711“" in html


def test_bereinigung_deaktivierter_konten(konten):
    konto = konten[M]
    todo(konto, "Weg mit der Person")
    konto.person.archivieren()
    type(konto.person).objects.filter(pk=konto.person.pk).update(archiviert_am=timezone.now() - timedelta(days=91))
    aufraeumen()
    assert not ToDo.objects.exists()


def test_aufbewahrung_dreissig_tage(konten):
    todo(konten[M], "Vor 31 Tagen", erledigt_vor=timedelta(days=31))
    todo(konten[M], "Vor 29 Tagen", erledigt_vor=timedelta(days=29))
    todo(konten[M], "Offen mit altem Datum", datum=timezone.localdate() - timedelta(days=400))
    assert aufraeumen()["todos"] == 1
    assert set(ToDo.objects.values_list("titel", flat=True)) == {"Vor 29 Tagen", "Offen mit altem Datum"}
