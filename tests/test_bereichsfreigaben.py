"""Freigaben an ganze Bereiche: Teamplaner- und Gantt-Ansichten, Notizordner und Projektmitglieder.

Bereichsfreigaben werden beim Prüfen über ``person.bereich`` aufgelöst (gelten für neue Personen im Bereich
sofort, enden beim Bereichswechsel) und sind ausschließlich additiv: effektiv gilt das höchste Recht aus
Person und Bereich, „Bearbeiten“ erst ab Planer:in.
"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from gantt import rechte as gantt_rechte
from gantt.models import GanttAnsicht, GanttBereichFreigabe, GanttFreigabe
from kern import freigaben as kern_freigaben
from kern import rechte as kern_rechte
from kern.models import Konto, Person, Protokolleintrag, Rolle
from notizen import rechte as notiz_rechte
from notizen.models import Notiz, Ordner
from planung import rechte as planung_rechte
from planung.models import AnsichtBereichFreigabe, AnsichtFreigabe, Recht, TeamplanerAnsicht
from projekte.models import Aufgabe, Projekt, Status

from .conftest import BL, DO, MI, A, L, M, P, angemeldet, konto_anlegen, nichts_geaendert

pytestmark = pytest.mark.django_db


def neu_geladen(konto):
    """Wie bei der nächsten Anfrage: Konto samt Person frisch aus der Datenbank."""
    return Konto.objects.select_related("person").get(pk=konto.pk)


def bereich_wechseln(konto, bereich):
    Person.objects.filter(pk=konto.person_id).update(bereich=bereich)
    return neu_geladen(konto)


# --- Ansichten: Teamplaner und Gantt mit denselben Regeln ---

ARTEN = {
    "teamplaner": (TeamplanerAnsicht, AnsichtFreigabe, AnsichtBereichFreigabe, planung_rechte.freigaben),
    "gantt": (GanttAnsicht, GanttFreigabe, GanttBereichFreigabe, gantt_rechte.freigaben),
}


@pytest.fixture(params=list(ARTEN))
def art(request):
    ansicht_modell, freigabe_modell, bereich_modell, freigaben = ARTEN[request.param]

    class Art:
        name = request.param
        ansicht = ansicht_modell.objects.create(name="Montage")

        @staticmethod
        def fuer_bereich(bereich, recht, ansicht=None):
            return bereich_modell.objects.create(ansicht=ansicht or Art.ansicht, bereich=bereich, recht=recht)

        @staticmethod
        def fuer_konto(konto, recht):
            return freigabe_modell.objects.create(ansicht=Art.ansicht, konto=konto, recht=recht)

        @staticmethod
        def recht(konto):
            return freigaben(konto).get(Art.ansicht.pk)

    return Art


@pytest.mark.parametrize("rolle", [P, M, L])
def test_bereichsfreigabe_gilt_fuer_alle_im_bereich(art, konten, bereich_a, bereich_b, rolle):
    art.fuer_bereich(bereich_a, Recht.SEHEN)
    assert art.recht(konten[rolle]) == Recht.SEHEN
    andere = konto_anlegen("Person 12", bereich_b, rolle)
    assert art.recht(andere) is None


def test_neue_person_im_bereich_hat_das_recht_sofort(art, konten, bereich_a):
    art.fuer_bereich(bereich_a, Recht.BEARBEITEN)
    neu = konto_anlegen("Person 13", bereich_a, Rolle.PLANER)
    assert art.recht(neu) == Recht.BEARBEITEN
    assert not art.ansicht.freigaben.exists()  # nichts in die Konto-Freigaben kopiert


def test_bereichswechsel_entzieht_das_recht(art, konten, bereich_a, bereich_b):
    art.fuer_bereich(bereich_a, Recht.SEHEN)
    assert art.recht(bereich_wechseln(konten[M], bereich_b)) is None
    # Mit eigener Freigabe bleibt die eigene
    art.fuer_konto(konten[P], Recht.SEHEN)
    assert art.recht(bereich_wechseln(konten[P], bereich_b)) == Recht.SEHEN
    # Wechsel in einen freigegebenen Bereich gibt das Recht dort
    art.fuer_bereich(bereich_b, Recht.BEARBEITEN)
    assert art.recht(neu_geladen(konten[P])) == Recht.BEARBEITEN


@pytest.mark.parametrize("person, bereich, rolle, erwartet", [
    (Recht.SEHEN, Recht.BEARBEITEN, P, Recht.BEARBEITEN),
    (Recht.BEARBEITEN, Recht.SEHEN, P, Recht.BEARBEITEN),
    (None, Recht.SEHEN, P, Recht.SEHEN),
    (Recht.SEHEN, None, P, Recht.SEHEN),
    # „Bearbeiten“ unter Planer:in wird „Sehen“, auch über den Bereich
    (None, Recht.BEARBEITEN, M, Recht.SEHEN),
    (None, Recht.BEARBEITEN, L, Recht.SEHEN),
    (Recht.SEHEN, Recht.BEARBEITEN, M, Recht.SEHEN),
])
def test_maximum_aus_person_und_bereich(art, konten, bereich_a, person, bereich, rolle, erwartet):
    if person:
        art.fuer_konto(konten[rolle], person)
    if bereich:
        art.fuer_bereich(bereich_a, bereich)
    assert art.recht(konten[rolle]) == erwartet


def test_archiviertes_konto_bekommt_nichts(art, konten, bereich_a):
    art.fuer_bereich(bereich_a, Recht.BEARBEITEN)
    konten[P].person.archivieren()
    assert art.recht(neu_geladen(konten[P])) is None


@pytest.mark.parametrize("rolle", [A, BL])
def test_admin_und_bereichsleitung_unveraendert(art, konten, bereich_b, rolle):
    art.fuer_bereich(bereich_b, Recht.SEHEN)  # nicht ihr Bereich: trotzdem alles
    assert art.recht(konten[rolle]) == Recht.BEARBEITEN


def test_abfragen_unabhaengig_von_der_zahl_der_ansichten(art, konten, bereich_a, django_assert_num_queries):
    konto = neu_geladen(konten[P])
    art.fuer_bereich(bereich_a, Recht.SEHEN)
    with django_assert_num_queries(2):
        art.recht(konto)
    modell = type(art.ansicht)
    for i in range(5):
        art.fuer_bereich(bereich_a, Recht.SEHEN, ansicht=modell.objects.create(name=f"Ansicht {i}"))
    with django_assert_num_queries(2):
        assert len([r for r in ARTEN[art.name][3](konto).values() if r]) == 6


# --- Teamplaner: wen man sieht und einteilt ---

def test_teamplaner_sehen_und_einteilen_ueber_bereich(konten, bereich_a, ansicht_b, person_a, person_b):
    AnsichtBereichFreigabe.objects.create(ansicht=ansicht_b, bereich=bereich_a, recht=Recht.BEARBEITEN)
    planer, mitarbeiter = konten[P], konten[M]
    assert planung_rechte.darf_einteilen(planer, person_b) and not planung_rechte.darf_einteilen(planer, person_a)
    assert planung_rechte.darf_sehen(mitarbeiter, person_b) and not planung_rechte.darf_einteilen(mitarbeiter, person_b)
    assert planung_rechte.hat_planungsansicht(planer)
    assert list(planung_rechte.sichtbare_ansichten(mitarbeiter)) == [ansicht_b]
    # Seiten und API
    assert angemeldet(planer).get("/api/planung/ansichten").status_code == 200
    assert str(ansicht_b.pk) in [a["id"] for a in angemeldet(mitarbeiter).get("/api/planung/ansichten").json()["ansichten"]]


# --- Formular der Ansicht ---

def test_formular_speichert_bereichsfreigaben_und_protokolliert(konten, bereich_a, bereich_b, ansicht_a):
    c = angemeldet(konten[BL])
    seite = c.get(f"/einstellungen/ansichten/teamplaner/{ansicht_a.pk}/").content.decode()
    assert f'name="freigabe-bereich-{bereich_a.pk}"' in seite and "data-bereich-freigabe" in seite
    c.post(f"/einstellungen/ansichten/teamplaner/{ansicht_a.pk}/", {
        "name": "Bereich A", "bereiche": [bereich_a.pk], "wochen": 2,
        f"freigabe-bereich-{bereich_a.pk}": "bearbeiten", f"freigabe-bereich-{bereich_b.pk}": "unsinn",
        f"freigabe-{konten[M].pk}": "sehen",
    })
    assert dict(AnsichtBereichFreigabe.objects.values_list("bereich_id", "recht")) == {bereich_a.pk: Recht.BEARBEITEN}
    assert dict(AnsichtFreigabe.objects.values_list("konto_id", "recht")) == {konten[M].pk: Recht.SEHEN}
    eintrag = Protokolleintrag.objects.filter(objekt_typ="ansicht", objekt_id=ansicht_a.pk).latest("id")
    assert eintrag.daten["bereichsfreigaben"] == {"Bereich A": [None, "bearbeiten"]}
    # Hinweis an den Personen und effektive Zusammenfassung (Admin/Bereichsleitung zählen nicht)
    seite = c.get(f"/einstellungen/ansichten/teamplaner/{ansicht_a.pk}/").content.decode()
    assert "über Bereich Bereich A" in seite
    assert "<span data-zahl-sehen>2</span>" in seite and "<span data-zahl-bearbeiten>1</span>" in seite
    # Entfernen
    c.post(f"/einstellungen/ansichten/teamplaner/{ansicht_a.pk}/", {"name": "Bereich A", "bereiche": [bereich_a.pk],
                                                                    "wochen": 2})
    assert not AnsichtBereichFreigabe.objects.exists() and not AnsichtFreigabe.objects.exists()


def test_formular_gantt_neu_mit_bereich(konten, bereich_a, projekt):
    angemeldet(konten[BL]).post("/einstellungen/ansichten/gantt/neu/", {
        "name": "Bereich A 2026", "projekte": [projekt.pk], f"freigabe-bereich-{bereich_a.pk}": "sehen"})
    ansicht = GanttAnsicht.objects.get(name="Bereich A 2026")
    assert dict(GanttBereichFreigabe.objects.values_list("ansicht_id", "bereich_id")) == {ansicht.pk: bereich_a.pk}
    assert gantt_rechte.hat_gantt(konten[L])


@pytest.mark.parametrize("rolle", [P, M, L])
def test_formular_bereichsfreigabe_nur_mit_verwaltungsrecht(konten, bereich_a, ansicht_a, rolle):
    with nichts_geaendert(AnsichtBereichFreigabe, ansicht_a):
        antwort = angemeldet(konten[rolle]).post(f"/einstellungen/ansichten/teamplaner/{ansicht_a.pk}/", {
            "name": "Bereich A", "bereiche": [bereich_a.pk], "wochen": 2, f"freigabe-bereich-{bereich_a.pk}": "sehen"})
    assert antwort.status_code == 403


def test_liste_der_ansichten_zaehlt_effektiv(konten, bereich_a, ansicht_a):
    AnsichtBereichFreigabe.objects.create(ansicht=ansicht_a, bereich=bereich_a, recht=Recht.SEHEN)
    seite = angemeldet(konten[BL]).get("/einstellungen/ansichten/").content.decode()
    assert "3 sehen · 0 bearbeiten" in seite  # Planer:in, Mitarbeiter:in, Lesend


def test_personenseite_zeigt_freigabe_ueber_bereich(konten, bereich_a, ansicht_a):
    AnsichtBereichFreigabe.objects.create(ansicht=ansicht_a, bereich=bereich_a, recht=Recht.BEARBEITEN)
    seite = angemeldet(konten[BL]).get(f"/einstellungen/personen/{konten[M].pk}/").content.decode()
    assert "über Bereich Bereich A: Sehen" in seite  # „Bearbeiten“ wirkt erst ab Planer:in
    seite = angemeldet(konten[BL]).get(f"/einstellungen/personen/{konten[P].pk}/").content.decode()
    assert "über Bereich Bereich A: Bearbeiten" in seite


def test_personenwert_kann_bereich_nicht_senken(konten, bereich_a, ansicht_a):
    """„keine Freigabe“ auf der Personenseite entfernt nur die eigene Freigabe; die des Bereichs gilt weiter."""
    AnsichtBereichFreigabe.objects.create(ansicht=ansicht_a, bereich=bereich_a, recht=Recht.SEHEN)
    AnsichtFreigabe.objects.create(ansicht=ansicht_a, konto=konten[M], recht=Recht.SEHEN)
    antwort = angemeldet(konten[BL]).post(f"/einstellungen/personen/{konten[M].pk}/freigabe/", {
        "art": "teamplaner", "ansicht": ansicht_a.pk, "recht": ""}, HTTP_HX_REQUEST="true")
    assert antwort.status_code == 204
    assert not AnsichtFreigabe.objects.exists()
    assert planung_rechte.freigaben(konten[M]) == {ansicht_a.pk: Recht.SEHEN}


def test_hilfsfunktionen():
    assert kern_freigaben.hoechstes("sehen", "bearbeiten", None) == "bearbeiten"
    assert kern_freigaben.hoechstes(None, "", "unsinn") == ""
    assert kern_freigaben.hoechstes() == ""


# --- Notizordner ---

@pytest.fixture
def ordner(bereich_a):
    o = Ordner.objects.create(name="Montage")
    o.bereiche.add(bereich_a)
    Notiz.objects.create(ordner=o, titel="Regeln", text="Text")
    return o


@pytest.mark.parametrize("rolle, lesen, schreiben", [(P, True, True), (M, True, True), (L, True, False)])
def test_notizordner_ueber_bereich(konten, ordner, rolle, lesen, schreiben):
    konto = konten[rolle]
    assert notiz_rechte.darf_ordner_lesen(konto, ordner) == lesen
    assert notiz_rechte.darf_ordner_schreiben(konto, ordner) == schreiben
    assert list(notiz_rechte.sichtbare_ordner(konto)) == [ordner]
    assert angemeldet(konto).get(f"/notizen/ordner/{ordner.pk}/").status_code == 200


def test_notizordner_anderer_bereich_und_wechsel(konten, ordner, bereich_b):
    fremd = konto_anlegen("Person 14", bereich_b, Rolle.MITARBEITER)
    assert not notiz_rechte.darf_ordner_lesen(fremd, ordner)
    assert angemeldet(fremd).get(f"/notizen/ordner/{ordner.pk}/").status_code == 403
    gewechselt = bereich_wechseln(konten[M], bereich_b)
    assert not notiz_rechte.darf_ordner_lesen(gewechselt, ordner) and not notiz_rechte.sichtbare_ordner(gewechselt).exists()
    neu = konto_anlegen("Person 15", ordner.bereiche.get(), Rolle.MITARBEITER)
    assert notiz_rechte.darf_ordner_schreiben(neu, ordner)


def test_notizordner_ohne_doppelte_und_admin_unveraendert(konten, ordner, bereich_b):
    ordner.mitglieder.add(konten[M])  # selbst und über den Bereich: trotzdem einmal
    assert list(notiz_rechte.sichtbare_ordner(konten[M])) == [ordner]
    admin = konten[A]
    bereich_wechseln(admin, bereich_b)
    assert notiz_rechte.darf_ordner_lesen(neu_geladen(admin), ordner)
    assert notiz_rechte.sichtbare_ordner(neu_geladen(admin)).count() == Ordner.objects.count()


def test_notizordner_archiviert_nichts(konten, ordner):
    konten[M].person.archivieren()
    konto = neu_geladen(konten[M])
    assert not notiz_rechte.darf_ordner_lesen(konto, ordner) and not notiz_rechte.sichtbare_ordner(konto).exists()


def test_notizordner_formular_und_anzeige(konten, bereich_a):
    c = angemeldet(konten[P])
    seite = c.get("/notizen/ordner/neu/").content.decode()
    assert "data-bereichsauswahl" in seite and 'data-bereich-name="Bereich A"' in seite
    assert f'data-bereich="{bereich_a.pk}"' in seite  # Kästchen der Personen mit ihrem Bereich
    c.post("/notizen/ordner/neu/", {"name": "Team A", "bereiche": [bereich_a.pk]})
    ordner = Ordner.objects.get(name="Team A")
    # Wer anlegt, ist immer selbst Mitglied (#107)
    assert list(ordner.bereiche.all()) == [bereich_a] and list(ordner.mitglieder.all()) == [konten[P]]
    eintrag = Protokolleintrag.objects.get(objekt_typ="notizordner", objekt_id=ordner.pk)
    assert eintrag.daten["bereiche"] == ["Bereich A"]
    seite = c.get(f"/notizen/ordner/{ordner.pk}/").content.decode()
    assert "Bereich Bereich A" in seite
    assert angemeldet(konten[L]).get(f"/notizen/ordner/{ordner.pk}/").status_code == 200


# --- Projektmitglieder über Bereiche ---

@pytest.fixture
def bereichsprojekt(bereich_a):
    projekt = Projekt.objects.create(name="Halle 3")
    projekt.mitglieder_bereiche.add(bereich_a)
    return projekt


def test_projektmitglied_ueber_bereich(konten, bereichsprojekt, bereich_b):
    assert kern_rechte.ist_projektmitglied(konten[M], bereichsprojekt)
    assert kern_rechte.darf_aufgaben_bearbeiten(konten[M], bereichsprojekt)
    assert not kern_rechte.darf_aufgaben_bearbeiten(konten[L], bereichsprojekt)  # Rolle reicht nicht
    neu = konto_anlegen("Person 16", konten[M].person.bereich, Rolle.MITARBEITER)
    assert kern_rechte.ist_projektmitglied(neu, bereichsprojekt)
    gewechselt = bereich_wechseln(konten[M], bereich_b)
    assert not kern_rechte.ist_projektmitglied(gewechselt, bereichsprojekt)
    konten[P].person.archivieren()
    assert not kern_rechte.ist_projektmitglied(neu_geladen(konten[P]), bereichsprojekt)


def test_projektmitglied_ueber_bereich_per_http(konten, bereichsprojekt, bereich_b):
    aufgabe = Aufgabe.objects.create(projekt=bereichsprojekt, titel="Dach", status=Status.standard_offen())

    def faellig_setzen(konto, tag):
        aufgabe.refresh_from_db()
        return angemeldet(konto).post(f"/aufgaben/{aufgabe.pk}/feld/",
                                      {"feld": "faellig_am", "wert": tag.isoformat(), "version": aufgabe.version})

    assert faellig_setzen(konten[M], MI).status_code == 200
    bereich_wechseln(konten[M], bereich_b)
    with nichts_geaendert(aufgabe):
        assert faellig_setzen(konten[M], DO).status_code == 403


def test_meine_projekte_und_liste(konten, bereichsprojekt, bereich_a, person_a, platzhalter):
    bereichsprojekt.mitglieder.add(konten[M].person)  # selbst und über den Bereich: einmal
    assert list(Projekt.objects.mit_mitglied(konten[M].person)) == [bereichsprojekt]
    seite = angemeldet(konten[M]).get("/meine-aufgaben/").content.decode()
    assert f'href="/projekte/{bereichsprojekt.pk}/"' in seite
    # Mitglieder: alle aktiven Personen in Bereich A, jede einmal, archivierte nicht
    person_a.archivieren()
    erwartet = set(Person.objects.filter(bereich=bereich_a, archiviert_am__isnull=True).values_list("pk", flat=True))
    assert set(bereichsprojekt.alle_mitglieder().values_list("pk", flat=True)) == erwartet
    zahl = Projekt.objects.mit_mitgliederzahl().get(pk=bereichsprojekt.pk).anzahl_mitglieder
    assert zahl == len(erwartet)
    assert Projekt.objects.create(name="Leer") in Projekt.objects.mit_mitgliederzahl().filter(anzahl_mitglieder=0)


def test_projektliste_ohne_n_plus_1(konten, bereich_a):
    c = angemeldet(konten[P])
    c.get("/projekte/")

    def abfragen():
        with CaptureQueriesContext(connection) as erfasst:
            assert c.get("/projekte/").status_code == 200
        return len(erfasst)

    vorher = abfragen()
    for i in range(5):
        p = Projekt.objects.create(name=f"Projekt {i}")
        p.mitglieder_bereiche.add(bereich_a)
        p.mitglieder.add(konten[M].person)
    assert abfragen() == vorher


def test_projektformular_mit_bereichen(konten, bereich_a, projekt):
    c = angemeldet(konten[P])
    seite = c.get(f"/projekte/{projekt.pk}/bearbeiten/").content.decode()
    assert "data-bereichsauswahl" in seite and "Bereiche als Mitglieder" in seite and "data-ueber-bereich" in seite
    c.post(f"/projekte/{projekt.pk}/bearbeiten/", {"name": projekt.name, "farbe": projekt.farbe,
                                                    "mitglieder_bereiche": [bereich_a.pk]})
    assert list(projekt.mitglieder_bereiche.all()) == [bereich_a]
    seite = c.get(f"/projekte/{projekt.pk}/").content.decode()
    assert seite.count('class="avatar') >= 1
