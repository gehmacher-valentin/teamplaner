"""Reihenfolge der Personen im Teamplaner je Ansicht: manuell gezogen oder nach Gruppe (#109)."""

import pytest

from kern.models import Gewerk, Person, PersonenSortierung, Protokolleintrag, Systemeinstellungen
from planung.models import Recht

from .conftest import BL, FR, MO, A, L, M, P, freigeben, nichts_geaendert

pytestmark = pytest.mark.django_db


def raster(client, ansicht, **params):
    return client.get("/api/planung/raster", {"ansicht": ansicht, "von": MO.isoformat(), "bis": FR.isoformat(), **params})


def namen(client, ansicht):
    return [p["name"] for p in raster(client, ansicht).json()["personen"]]


def setzen(client, ansicht, **daten):
    return client.patch(f"/api/planung/ansichten/{ansicht}/personen", daten, format="json")


@pytest.fixture
def leute(bereich_a, bereich_b, ansicht_a):
    """Vier Personen in der Ansicht A, eine davon über die Bereichsgrenze hinweg einzeln hinzugefügt."""
    erstellt = {n: Person.objects.create(anzeigename=n, bereich=bereich_a) for n in ["Person 21", "Person 22", "Person 23"]}
    erstellt["Person 31"] = Person.objects.create(anzeigename="Person 31", bereich=bereich_b)
    ansicht_a.personen.add(erstellt["Person 31"])
    return erstellt


def test_ohne_gespeicherte_reihenfolge_alphabetisch_ueber_bereiche(client_fuer, konten, leute, ansicht_a):
    daten = raster(client_fuer(konten[BL]), ansicht_a.pk).json()
    liste = [p["name"] for p in daten["personen"]]
    assert liste == sorted(liste)
    assert "Person 31" in liste  # anderer Bereich, keine Gruppierung nach Bereich
    assert daten["personen_sortierung"] == "manuell" and daten["reihenfolge_bearbeitbar"] is True


def test_manuelle_reihenfolge_speichern_und_laden(client_fuer, konten, leute, ansicht_a):
    c = client_fuer(konten[BL])
    ids = [leute["Person 31"].pk, leute["Person 23"].pk, konten[M].person_id, leute["Person 21"].pk]
    antwort = setzen(c, ansicht_a.pk, ids=ids)
    assert antwort.status_code == 200 and antwort.json()["ids"][:4] == ids
    liste = namen(c, ansicht_a.pk)
    assert liste[:4] == ["Person 31", "Person 23", "Person 01", "Person 21"]
    # ohne gespeicherte Position: hinten, alphabetisch
    rest = liste[4:]
    assert rest == sorted(rest) and "Person 22" in rest
    ansicht_a.refresh_from_db()
    assert ansicht_a.personen_reihenfolge[:4] == ids
    eintrag = Protokolleintrag.objects.get(objekt_typ="ansicht", objekt_id=ansicht_a.pk, aktion="sortiert")
    assert eintrag.daten["name"] == ansicht_a.name and eintrag.daten["reihenfolge"][:2] == ["Person 31", "Person 23"]


def test_neue_personen_landen_hinten(client_fuer, konten, leute, ansicht_a, bereich_a):
    c = client_fuer(konten[BL])
    alle_ids = [p["id"] for p in raster(c, ansicht_a.pk).json()["personen"]]
    setzen(c, ansicht_a.pk, ids=list(reversed(alle_ids)))
    neu_b = Person.objects.create(anzeigename="Person 99", bereich=bereich_a)
    neu_a = Person.objects.create(anzeigename="Person 03", bereich=bereich_a)
    ids = [p["id"] for p in raster(c, ansicht_a.pk).json()["personen"]]
    assert ids == list(reversed(alle_ids)) + [neu_a.pk, neu_b.pk]


def test_teilliste_behaelt_uebrige_reihenfolge_und_ignoriert_fremde(client_fuer, konten, leute, ansicht_a, person_b):
    c = client_fuer(konten[BL])
    a, b, d = leute["Person 21"].pk, leute["Person 22"].pk, leute["Person 23"].pk
    setzen(c, ansicht_a.pk, ids=[a, b, d])
    # person_b gehört nicht zur Ansicht A: wird nicht gespeichert; nicht gesendete bleiben dahinter
    assert setzen(c, ansicht_a.pk, ids=[d, person_b.pk, d]).status_code == 200
    ansicht_a.refresh_from_db()
    assert ansicht_a.personen_reihenfolge == [d, a, b]


@pytest.mark.parametrize("rolle, recht, status", [
    (P, Recht.BEARBEITEN, 200), (P, Recht.SEHEN, 403), (M, Recht.BEARBEITEN, 403), (L, Recht.SEHEN, 403),
    (BL, None, 200), (A, None, 200),
])
def test_rechte_reihenfolge_aendern(client_fuer, konten, leute, ansicht_a, rolle, recht, status):
    if recht:
        freigeben(ansicht_a, konten[rolle], recht)
    c = client_fuer(konten[rolle])
    ids = [leute["Person 23"].pk, leute["Person 21"].pk]
    if status == 403:
        with nichts_geaendert(ansicht_a, Protokolleintrag):
            antwort = setzen(c, ansicht_a.pk, ids=ids, modus="gruppe")
        assert antwort.json()["code"] == "keine_berechtigung"
        assert raster(c, ansicht_a.pk).json()["reihenfolge_bearbeitbar"] is False
    else:
        antwort = setzen(c, ansicht_a.pk, ids=ids)
        assert raster(c, ansicht_a.pk).json()["reihenfolge_bearbeitbar"] is True
    assert antwort.status_code == status


def test_alle_personen_und_nur_ich(client_fuer, konten, leute):
    einstellungen = Systemeinstellungen.laden()
    with nichts_geaendert(einstellungen):
        assert setzen(client_fuer(konten[P]), "alle", ids=[leute["Person 22"].pk]).status_code == 403
    assert setzen(client_fuer(konten[P]), "ich", modus="gruppe").status_code == 403
    assert raster(client_fuer(konten[P]), "ich").json()["reihenfolge_bearbeitbar"] is False
    c = client_fuer(konten[BL])
    assert setzen(c, "alle", ids=[leute["Person 22"].pk, leute["Person 31"].pk]).status_code == 200
    assert namen(c, "alle")[:2] == ["Person 22", "Person 31"]
    einstellungen.refresh_from_db()
    assert einstellungen.personen_reihenfolge == [leute["Person 22"].pk, leute["Person 31"].pk]
    assert Protokolleintrag.objects.get(objekt_typ="ansicht", objekt_id=None, aktion="sortiert").daten["name"] == "Alle Personen"


def test_ungueltige_eingaben(client_fuer, konten, ansicht_a):
    c = client_fuer(konten[BL])
    with nichts_geaendert(ansicht_a):
        assert setzen(c, ansicht_a.pk, modus="zufall").status_code == 400
        assert setzen(c, ansicht_a.pk, ids="1,2").status_code == 400
        assert setzen(c, ansicht_a.pk, ids=["x"]).status_code == 400
    assert setzen(c, "999999", ids=[]).status_code == 403
    assert setzen(c, "keine-zahl", ids=[]).status_code == 403


def test_nach_gruppe(client_fuer, konten, leute, ansicht_a):
    # Gruppenreihenfolge frei festgelegt, nicht alphabetisch
    schlosser = Gewerk.objects.create(name="Schlosserei", sortierung=20)
    tischler = Gewerk.objects.create(name="Tischlerei", sortierung=10)
    leute["Person 23"].gewerke.set([schlosser])
    leute["Person 21"].gewerke.set([schlosser, tischler])  # mehrere: zählt die erste Gruppe der Reihenfolge
    leute["Person 31"].gewerke.set([tischler])
    konten[M].person.gewerke.set([schlosser])
    c = client_fuer(konten[BL])
    manuell = [leute["Person 22"].pk, leute["Person 23"].pk]
    setzen(c, ansicht_a.pk, ids=manuell)

    antwort = setzen(c, ansicht_a.pk, modus="gruppe")
    assert antwort.status_code == 200 and antwort.json()["modus"] == "gruppe"
    daten = raster(c, ansicht_a.pk).json()
    assert daten["personen_sortierung"] == "gruppe"
    liste = [p["name"] for p in daten["personen"]]
    # Tischlerei (21, 31), dann Schlosserei (01, 23), dann ohne Gruppe alphabetisch, jede Person nur einmal
    assert liste[:4] == ["Person 21", "Person 31", "Person 01", "Person 23"]
    ohne = liste[4:]
    assert ohne == sorted(ohne) and "Person 22" in ohne and len(liste) == len(set(liste))

    # Gruppenreihenfolge ändern wirkt sofort
    Gewerk.objects.filter(pk=schlosser.pk).update(sortierung=5)
    assert namen(c, ansicht_a.pk)[:4] == ["Person 01", "Person 21", "Person 23", "Person 31"]

    # zurück auf manuell: die gespeicherte Reihenfolge gilt wieder
    ansicht_a.refresh_from_db()
    assert ansicht_a.personen_reihenfolge[:2] == manuell
    setzen(c, ansicht_a.pk, modus=PersonenSortierung.MANUELL)
    assert namen(c, ansicht_a.pk)[:2] == ["Person 22", "Person 23"]
    eintrag = Protokolleintrag.objects.filter(objekt_typ="ansicht", aktion="geaendert").latest("id")
    assert eintrag.daten["personen_sortierung"] == ["gruppe", "manuell"]


def test_gruppen_in_listen_sortierbar(client_fuer, konten):
    erste, zweite = Gewerk.objects.create(name="Elektrik"), Gewerk.objects.create(name="Montage")
    c = client_fuer(konten[A])
    assert "data-reihenfolge=\"/einstellungen/listen/gewerk/reihenfolge/\"" in c.get("/einstellungen/listen/").content.decode()
    neu = [zweite.pk, erste.pk]
    assert c.post("/einstellungen/listen/gewerk/reihenfolge/", {"ids": neu}, content_type="application/json").status_code == 204
    assert list(Gewerk.objects.values_list("pk", flat=True)) == neu
    assert Protokolleintrag.objects.get(objekt_typ="gewerk", aktion="sortiert").daten == {"reihenfolge": ["Montage", "Elektrik"]}
    # neue Gruppen ans Ende
    c.post("/einstellungen/listen/gewerk/neu/", {"neu-name": "Außendienst"}, HTTP_HX_REQUEST="true")
    assert list(Gewerk.objects.values_list("name", flat=True)) == ["Montage", "Elektrik", "Außendienst"]


def test_modus_im_ansicht_formular(client_fuer, konten, bereich_a, ansicht_a):
    c = client_fuer(konten[BL])
    url = f"/einstellungen/ansichten/teamplaner/{ansicht_a.pk}/"
    assert 'name="personen_sortierung"' in c.get(url).content.decode()
    ansicht_a.personen_reihenfolge = [konten[M].person_id]
    ansicht_a.save()
    c.post(url, {"name": "Bereich A", "bereiche": [bereich_a.pk], "wochen": 2, "personen_sortierung": "gruppe"})
    ansicht_a.refresh_from_db()
    assert ansicht_a.personen_sortierung == "gruppe" and ansicht_a.personen_reihenfolge == [konten[M].person_id]
    # ohne das Feld bleibt der bisherige Modus
    c.post(url, {"name": "Bereich A", "bereiche": [bereich_a.pk], "wochen": 2})
    ansicht_a.refresh_from_db()
    assert ansicht_a.personen_sortierung == "gruppe"
