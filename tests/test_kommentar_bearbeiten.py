"""Eigene Kommentare bearbeiten (#145): nur die Autor:in, Erwähnungen bleiben, nur neu Erwähnte werden
benachrichtigt, alt und neu stehen im Protokoll; Löschen wird ebenfalls protokolliert."""

import json

import pytest

from kern.models import Protokolleintrag
from zusammenarbeit.models import Benachrichtigung, Erwaehnung, Kommentar

from .conftest import BL, A, L, M, P, angemeldet, nichts_geaendert

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


def zuordnung(*personen):
    return json.dumps({p.anzeigename: p.pk for p in personen})


@pytest.fixture
def kommentar(konten, aufgabe):
    """Kommentar der Mitarbeiter:in, die Planer:in erwähnt; die Aufgabe verantwortet die Bereichsleitung."""
    aufgabe.verantwortlich = konten[BL].person
    aufgabe.save(update_fields=["verantwortlich"])
    k = Kommentar.objects.create(aufgabe=aufgabe, autor=konten[M].person, text=f"Hallo @[{konten[P].pk}] bitte prüfen")
    Erwaehnung.objects.create(kommentar=k, person=konten[P].person)
    return k


def bearbeiten(konto, kommentar, text, *erwaehnte, **extra):
    return angemeldet(konto).post(f"/kommentare/{kommentar.pk}/bearbeiten/",
                                  {"text": text, "erwaehnungen": zuordnung(*erwaehnte)}, **extra)


def test_eigenen_kommentar_bearbeiten(konten, kommentar):
    p = konten[P].person
    antwort = bearbeiten(konten[M], kommentar, f"Hallo @{p.anzeigename} bitte bis Freitag prüfen", p, **HX)
    assert antwort.status_code == 200
    html = antwort.content.decode()
    assert f'id="kommentar-{kommentar.pk}"' in html and "bis Freitag" in html and "(bearbeitet)" in html
    kommentar.refresh_from_db()
    assert kommentar.text == f"Hallo @[{p.pk}] bitte bis Freitag prüfen" and kommentar.bearbeitet_am
    eintrag = Protokolleintrag.objects.get(objekt_typ="kommentar", aktion="geaendert")
    assert eintrag.objekt_id == kommentar.pk and eintrag.aufgabe_id == kommentar.aufgabe_id
    assert eintrag.daten["text"] == [f"Hallo @{p.anzeigename} bitte prüfen", f"Hallo @{p.anzeigename} bitte bis Freitag prüfen"]
    # Bestehende Erwähnung bleibt, niemand wird benachrichtigt (auch nicht die Verantwortliche)
    assert list(kommentar.erwaehnungen.values_list("person_id", flat=True)) == [p.pk]
    assert not Benachrichtigung.objects.exists()


def test_formular_mit_namen_statt_nummern(konten, kommentar):
    p = konten[P].person
    p.anzeigename = "Petra Planer"  # umbenannt seit dem Anlegen
    p.save(update_fields=["anzeigename"])
    html = angemeldet(konten[M]).get(f"/kommentare/{kommentar.pk}/bearbeiten/", **HX).content.decode()
    assert "Hallo @Petra Planer bitte prüfen</textarea>" in html
    assert f"{{&quot;Petra Planer&quot;: {p.pk}}}" in html
    assert 'data-erwaehnung-url="/personen/vorschlaege/"' in html and "data-abbrechen" in html
    # unverändert gespeichert: Erwähnung bleibt, kein Protokoll, nicht als bearbeitet markiert
    bearbeiten(konten[M], kommentar, "Hallo @Petra Planer bitte prüfen", p, **HX)
    kommentar.refresh_from_db()
    assert kommentar.text == f"Hallo @[{p.pk}] bitte prüfen" and kommentar.bearbeitet_am is None
    assert not Protokolleintrag.objects.filter(objekt_typ="kommentar").exists()


def test_neue_erwaehnung_benachrichtigt_nur_die_neue_person(konten, kommentar):
    p, lesend = konten[P].person, konten[L].person
    bearbeiten(konten[M], kommentar, f"Hallo @{p.anzeigename} und @{lesend.anzeigename}", p, lesend, **HX)
    assert set(kommentar.erwaehnungen.values_list("person_id", flat=True)) == {p.pk, lesend.pk}
    assert list(Benachrichtigung.objects.values_list("empfaenger_id", "art")) == [(lesend.pk, "erwaehnung")]


def test_entfernte_erwaehnung_ohne_benachrichtigung(konten, kommentar):
    bearbeiten(konten[M], kommentar, "Hallo, hat sich erledigt", **HX)
    assert not kommentar.erwaehnungen.exists() and not Benachrichtigung.objects.exists()


def test_gefaelschte_erwaehnung_wird_entschaerft(konten, kommentar):
    bearbeiten(konten[M], kommentar, f"Hallo @[{konten[BL].pk}]", **HX)
    kommentar.refresh_from_db()
    assert "@[" not in kommentar.text and not kommentar.erwaehnungen.exists()
    assert not Benachrichtigung.objects.exists()


def test_leerer_text_fehlermeldung(konten, kommentar):
    with nichts_geaendert(kommentar):
        antwort = bearbeiten(konten[M], kommentar, "   ", **HX)
    html = antwort.content.decode()
    assert antwort.status_code == 200 and "Zum Entfernen den Kommentar löschen." in html and "<form" in html


@pytest.mark.parametrize("rolle", [A, BL, P, L])
def test_fremder_kommentar_nicht_bearbeitbar(konten, kommentar, rolle):
    c = angemeldet(konten[rolle])
    with nichts_geaendert(kommentar):
        assert c.post(f"/kommentare/{kommentar.pk}/bearbeiten/", {"text": "Anders"}, **HX).status_code == 403
        assert c.get(f"/kommentare/{kommentar.pk}/bearbeiten/", **HX).status_code == 403
    html = c.get(f"/aufgaben/{kommentar.aufgabe_id}/").content.decode()
    assert f"/kommentare/{kommentar.pk}/bearbeiten/" not in html


def test_admin_darf_fremde_loeschen_aber_nicht_bearbeiten(konten, kommentar):
    html = angemeldet(konten[A]).get(f"/aufgaben/{kommentar.aufgabe_id}/").content.decode()
    assert f"/kommentare/{kommentar.pk}/loeschen/" in html and f"/kommentare/{kommentar.pk}/bearbeiten/" not in html


def test_herabgestuft_auf_lesend(konten, kommentar):
    konten[M].rolle = L
    konten[M].save(update_fields=["rolle"])
    c = angemeldet(konten[M])
    with nichts_geaendert(kommentar):
        assert c.post(f"/kommentare/{kommentar.pk}/bearbeiten/", {"text": "Anders"}, **HX).status_code == 403
    assert f"/kommentare/{kommentar.pk}/bearbeiten/" not in c.get(f"/aufgaben/{kommentar.aufgabe_id}/").content.decode()


def test_knoepfe_mit_beschriftung(konten, kommentar):
    html = angemeldet(konten[M]).get(f"/aufgaben/{kommentar.aufgabe_id}/").content.decode()
    teil = html[html.index(f'id="kommentar-{kommentar.pk}"'):]
    assert 'aria-label="Kommentar bearbeiten"' in teil and 'aria-label="Kommentar löschen"' in teil
    assert "knopf--symbol" in teil


def test_ohne_javascript(konten, kommentar):
    c = angemeldet(konten[M])
    antwort = c.get(f"/kommentare/{kommentar.pk}/bearbeiten/")
    assert antwort.status_code == 302
    assert antwort["Location"] == f"/aufgaben/{kommentar.aufgabe_id}/?kommentar_bearbeiten={kommentar.pk}#kommentar-{kommentar.pk}"
    html = c.get(antwort["Location"]).content.decode()
    assert "data-kommentar-bearbeiten" in html and "bitte prüfen</textarea>" in html
    antwort = bearbeiten(konten[M], kommentar, "Neu ohne JS")
    assert antwort["Location"] == f"/aufgaben/{kommentar.aufgabe_id}/#kommentar-{kommentar.pk}"
    kommentar.refresh_from_db()
    assert kommentar.text == "Neu ohne JS"


def test_abbrechen_liefert_den_kommentar(konten, kommentar):
    html = angemeldet(konten[M]).get(f"/kommentare/{kommentar.pk}/", **HX).content.decode()
    assert f'id="kommentar-{kommentar.pk}"' in html and "bitte prüfen" in html and "<textarea" not in html


def test_seitenleiste(konten, kommentar):
    c = angemeldet(konten[M])
    html = c.get(f"/kommentare/{kommentar.pk}/bearbeiten/?seitenleiste={kommentar.aufgabe_id}", **HX).content.decode()
    assert f'name="seitenleiste" value="{kommentar.aufgabe_id}"' in html and "?seitenleiste=1" in html
    antwort = c.post(f"/kommentare/{kommentar.pk}/bearbeiten/",
                     {"text": "In der Seitenleiste", "seitenleiste": kommentar.aufgabe_id}, **HX)
    html = antwort.content.decode()
    assert "In der Seitenleiste" in html and 'hx-target="#seitenleiste-inhalt"' in html  # Löschen bleibt in der Leiste


def test_bearbeiten_nicht_im_verlauf_der_aufgabe(konten, kommentar):
    bearbeiten(konten[M], kommentar, "Geändert", **HX)
    html = angemeldet(konten[M]).get(f"/aufgaben/{kommentar.aufgabe_id}/").content.decode()
    assert html.count('class="verlauf"') == Protokolleintrag.objects.filter(aufgabe_id=kommentar.aufgabe_id).exclude(
        objekt_typ="kommentar").count()


def test_loeschen_wird_protokolliert(konten, kommentar):
    angemeldet(konten[M]).post(f"/kommentare/{kommentar.pk}/loeschen/")
    assert not Kommentar.objects.exists()
    eintrag = Protokolleintrag.objects.get(objekt_typ="kommentar", aktion="geloescht")
    assert eintrag.daten["text"] == f"Hallo @{konten[P].person.anzeigename} bitte prüfen"
    assert eintrag.aufgabe_id == kommentar.aufgabe_id


def test_im_admin_protokoll_sichtbar(konten, kommentar):
    bearbeiten(konten[M], kommentar, "Neuer Text", **HX)
    html = angemeldet(konten[A]).get("/protokoll/").content.decode()
    assert "Kommentar geändert" in html and "Neuer Text" in html
