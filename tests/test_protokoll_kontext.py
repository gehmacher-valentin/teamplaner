"""Änderungsprotokoll: neue Einträge speichern ihren Kontext (Aufgabe, Projekt, Person) und
zeigen Feldnamen; ältere Einträge ohne Kontext erscheinen wie bisher."""

import pytest

from kern.models import Person, Protokolleintrag
from planung import dienste as planung
from projekte import dienste as projekte
from projekte.models import Status
from verwaltung.templatetags.verwaltung import protokoll_text
from zusammenarbeit.verlauf import verlauf_eintraege, verlauf_text

from .conftest import BL, DI, MI, MO, angemeldet

pytestmark = pytest.mark.django_db


def letzter(**filter):
    return Protokolleintrag.objects.filter(**filter).latest("id")


@pytest.fixture
def person_c(bereich_a):
    return Person.objects.create(anzeigename="Person 03", bereich=bereich_a)


def test_einteilung_zeitraum_geaendert(konten, aufgabe, person_a):
    e = planung.einteilung_anlegen(konten[BL], aufgabe=aufgabe, person=person_a, von=MO, bis=MO)
    planung.einteilung_aendern(konten[BL], e.pk, version=1, von=DI, bis=MI)
    eintrag = letzter(objekt_typ="einteilung", aktion="geaendert")
    assert eintrag.daten["kontext"]["aufgabe"] == {"id": aufgabe.pk, "name": "Hallenboden Nord"}
    assert eintrag.daten["kontext"]["projekt"]["name"] == "Neubau Lagerhalle"
    assert eintrag.daten["kontext"]["person"] == {"id": person_a.pk, "name": "Person 02"}
    zeitraum = f"Zeitraum: {MO:%d.%m.%Y} → {DI:%d.%m.}–{MI:%d.%m.%Y}"
    assert verlauf_text(eintrag) == f"hat die Einteilung von Person 02 geändert: {zeitraum}"
    # nur ein Ende geändert: das andere kommt aus dem Kontext
    planung.einteilung_aendern(konten[BL], e.pk, version=2, bis=DI)
    assert verlauf_text(letzter(objekt_typ="einteilung", aktion="geaendert")).endswith(
        f"Zeitraum: {DI:%d.%m.}–{MI:%d.%m.%Y} → {DI:%d.%m.%Y}")

    seite = angemeldet(konten[BL]).get("/protokoll/").content.decode()
    assert f'<a href="/aufgaben/{aufgabe.pk}/">„Hallenboden Nord“</a> <span class="gedaempft">(Neubau Lagerhalle)</span>' in seite
    assert "Person 02 geändert: " + zeitraum in seite
    assert f"(#{aufgabe.pk})" not in seite


def test_einteilung_person_geaendert(konten, aufgabe, person_a, person_c):
    e = planung.einteilung_anlegen(konten[BL], aufgabe=aufgabe, person=person_a, von=MO, bis=MO)
    planung.einteilung_aendern(konten[BL], e.pk, version=1, person=person_c)
    assert verlauf_text(letzter(objekt_typ="einteilung", aktion="geaendert")) == (
        "hat eine Einteilung geändert: Person: Person 02 → Person 03")


def test_aufgabe_geaendert_titel_bleibt_nach_umbenennen_und_loeschen(konten, aufgabe):
    erledigt = Status.standard_erledigt()
    projekte.aufgabe_speichern(konten[BL], aufgabe, {"status": erledigt}, None)
    eintrag = letzter(objekt_typ="aufgabe", aktion="geaendert")
    assert eintrag.daten["kontext"]["aufgabe"]["name"] == "Hallenboden Nord"
    assert protokoll_text(eintrag) == f"hat geändert: Status: Offen → {erledigt.name}"
    aufgabe.refresh_from_db()
    projekte.aufgabe_speichern(konten[BL], aufgabe, {"titel": "Hallenboden Süd"}, None)
    aufgabe.refresh_from_db()
    projekte.aufgabe_loeschen(konten[BL], aufgabe)

    seite = angemeldet(konten[BL]).get("/protokoll/").content.decode()
    # Schnappschuss je Eintrag, ohne Link, weil die Aufgabe nicht mehr existiert
    assert "„Hallenboden Nord“ <span class=\"gedaempft\">(Neubau Lagerhalle)</span>: hat geändert: Status" in seite
    assert "„Hallenboden Süd“ <span class=\"gedaempft\">(Neubau Lagerhalle)</span>: " in seite
    assert f'href="/aufgaben/{aufgabe.pk}/"' not in seite


def test_verlauf_in_der_aufgabe_ohne_kontext_text(konten, aufgabe, person_a):
    planung.einteilung_anlegen(konten[BL], aufgabe=aufgabe, person=person_a, von=MO, bis=MO)
    texte = [e["text"] for e in verlauf_eintraege(konten[BL], aufgabe) if e["art"] != "kommentar"]
    assert texte == [f"hat die Aufgabe auf Person 02, {MO:%d.%m.%Y} eingeplant."]


def test_alte_eintraege_wie_bisher(konten, aufgabe):
    einteilung = Protokolleintrag.objects.create(
        objekt_typ="einteilung", objekt_id=1, aktion="geaendert", aufgabe_id=aufgabe.pk,
        daten={"von": ["2026-12-04", "2026-11-30"], "bis": ["2026-12-04", "2026-11-30"]})
    assert protokoll_text(einteilung) == (
        f"hat eine Einteilung geändert: 04.12.2026 → 30.11.2026; 04.12.2026 → 30.11.2026 (#{aufgabe.pk})")
    status = Protokolleintrag.objects.create(
        objekt_typ="aufgabe", objekt_id=aufgabe.pk, aktion="geaendert", aufgabe_id=aufgabe.pk,
        daten={"status": [{"id": 1, "name": "Offen"}, {"id": 2, "name": "Erledigt"}]})
    assert protokoll_text(status) == f"hat geändert: Status: Offen → Erledigt (#{aufgabe.pk})"
    seite = angemeldet(konten[BL]).get("/protokoll/").content.decode()
    assert f"(#{aufgabe.pk})" in seite and "„Hallenboden Nord“" not in seite


def test_andere_typen_mit_feldnamen(konten, person_a, person_c):
    a = planung.abwesenheit_anlegen(konten[BL], person=person_a, von=MO, bis=DI)
    assert protokoll_text(letzter(objekt_typ="abwesenheit")) == f"Abwesenheit angelegt: Person 02, {MO:%d.%m.}–{DI:%d.%m.%Y}"
    planung.abwesenheit_aendern(konten[BL], a.pk, version=1, bis=MI)
    assert protokoll_text(letzter(objekt_typ="abwesenheit", aktion="geaendert")) == (
        f"Abwesenheit geändert: Person 02; Zeitraum: {MO:%d.%m.}–{DI:%d.%m.%Y} → {MO:%d.%m.}–{MI:%d.%m.%Y}")
    f = planung.freitext_anlegen(konten[BL], person=person_a, von=MO, bis=MO, text="Schulung")
    planung.freitext_aendern(konten[BL], f.pk, version=1, text="Messe", person=person_c)
    assert protokoll_text(letzter(objekt_typ="freitext", aktion="geaendert")) == (
        "Freitext geändert: Person: Person 02 → Person 03; Text: „Schulung“ → „Messe“")

    konto = Protokolleintrag.objects.create(objekt_typ="konto", objekt_id=1, aktion="geaendert",
                                            daten={"person": {"id": 1, "name": "X"}, "email": ["a@b.test", "c@d.test"],
                                                   "darf_tagesfreigabe": [False, True]})
    assert protokoll_text(konto) == ("Konto geändert: Person: X; E-Mail: a@b.test → c@d.test; "
                                     "Darf die Tagesfreigabe setzen: False → True")
    freier_tag = Protokolleintrag.objects.create(objekt_typ="freiertag", aktion="angelegt",
                                                 daten={"von": "2026-12-24", "bis": "2026-12-31",
                                                        "bezeichnung": "Betriebsurlaub", "tage": 5})
    assert protokoll_text(freier_tag) == (
        "Freier Tag angelegt: Zeitraum: 24.12.–31.12.2026; Bezeichnung: Betriebsurlaub; Tage: 5")


def test_reihenfolge_der_personen_lesbar():
    from kern.models import Protokolleintrag
    from verwaltung.templatetags.verwaltung import protokoll_text

    eintrag = Protokolleintrag(objekt_typ="teamplaneransicht", objekt_id=1, aktion="geaendert",
                               daten={"personen_sortierung": ["manuell", "gruppe"]})
    assert protokoll_text(eintrag).endswith("Reihenfolge der Personen: Manuell → Nach Gruppe")
