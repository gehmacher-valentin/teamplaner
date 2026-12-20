"""Serverseitige Rechteprüfung der Seiten je Rolle."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from kern.models import Konto, Person, Rolle
from planung.models import TeamplanerAnsicht
from projekte.models import Aufgabe, Projekt, Status
from zusammenarbeit.models import Anhang, Kommentar

from .conftest import BL, ROLLEN, A, L, M, P, angemeldet, nichts_geaendert

pytestmark = pytest.mark.django_db



GET_SEITEN = [
    # Einstellungsbereich: persönliche Seiten für alle, Team und System je nach Recht
    ("/einstellungen/profil/", {A, BL, P, M, L}),
    ("/einstellungen/sicherheit/", {A, BL, P, M, L}),
    ("/einstellungen/benachrichtigungen/", {A, BL, P, M, L}),
    ("/einstellungen/wochenbericht/", {A, BL, P}),
    ("/einstellungen/darstellung/", {A, BL, P, M, L}),
    ("/einstellungen/ueber/", {A, BL, P, M, L}),
    ("/einstellungen/personen/", {A, BL, P}),
    ("/einstellungen/personen/einladen/", {A, BL}),
    ("/einstellungen/personen/platzhalter/", {A, BL, P}),
    ("/einstellungen/ansichten/", {A, BL}),
    ("/einstellungen/ansichten/teamplaner/neu/", {A, BL}),
    ("/einstellungen/ansichten/gantt/neu/", {A, BL}),
    ("/einstellungen/rollen/", {A, BL}),
    ("/einstellungen/allgemein/", {A}),
    ("/einstellungen/mailversand/", {A}),
    ("/einstellungen/listen/", {A}),
    ("/einstellungen/kalender/", {A}),
    ("/einstellungen/speicherplatz/", {A}),
    ("/einstellungen/notizordner/", {A}),
    ("/protokoll/", {A, BL, P}),
    ("/protokoll/?ansicht=erledigt", {A, BL, P}),
    ("/projekte/neu/", {A, BL, P}),
    ("/meine-aufgaben/", {A, BL, P, M, L}),
    ("/kalender/", {A, BL, P, M, L}),
    ("/projekte/", {A, BL, P, M, L}),
    ("/posteingang/", {A, BL, P, M, L}),
    ("/posteingang/feld/", {A, BL, P, M, L}),
    ("/notizen/", {A, BL, P, M, L}),
    ("/notizen/ordner/neu/", {A, BL, P, M}),
    ("/bestellungen/", {A, BL, P, M, L}),
]


@pytest.mark.parametrize("url, erlaubt", GET_SEITEN, ids=[s[0] for s in GET_SEITEN])
@pytest.mark.parametrize("rolle", ROLLEN)
def test_seitenzugriff(konten, url, erlaubt, rolle):
    antwort = angemeldet(konten[rolle]).get(url)
    assert antwort.status_code == (200 if rolle in erlaubt else 403)


@pytest.mark.parametrize("url", [s[0] for s in GET_SEITEN] + ["/", "/aufgaben/1/"])
def test_ohne_anmeldung_weiter_zur_anmeldung(db, url):
    antwort = Client().get(url)
    assert antwort.status_code == 302 and antwort.url.startswith("/anmelden/")


def test_einstellungen_starten_beim_profil(konten):
    antwort = angemeldet(konten[M]).get("/einstellungen/")
    assert antwort.status_code == 302 and antwort.url == "/einstellungen/profil/"


PERSOENLICH = {"Profil", "Anmeldung &amp; Sicherheit", "Benachrichtigungen", "Darstellung", "Über"}
TEAM = {"Personen", "Ansichten &amp; Freigaben", "Rollen &amp; Rechte"}
SYSTEM = {"Allgemein", "E-Mail-Versand", "Listen", "Kalender", "Speicherplatz", "Notizordner"}
AB_PLANER = {"Wochenbericht"}  # persönlich, aber erst ab Planer:in


@pytest.mark.parametrize("rolle, sichtbar", [
    (A, PERSOENLICH | AB_PLANER | TEAM | SYSTEM),
    (BL, PERSOENLICH | AB_PLANER | TEAM),
    (P, PERSOENLICH | AB_PLANER | {"Personen"}),
    (M, PERSOENLICH),
    (L, PERSOENLICH),
])
def test_unternavigation_je_rolle(konten, rolle, sichtbar):
    import re

    seite = angemeldet(konten[rolle]).get("/einstellungen/profil/").content.decode()
    beginn = seite.index('<nav class="einst-nav"')
    nav = seite[beginn:seite.index("</nav>", beginn)]
    assert set(re.findall(r'<a href="[^"]+"(?: aria-current="page")?>([^<]+)</a>', nav)) == sichtbar
    # „Verwaltung“ zeigt Einstellungen und Protokoll
    assert "Platzhalter-Personen" not in seite and "Teamplaner-Ansichten" not in seite


# --- Konten und Rollen ---

@pytest.mark.parametrize("rolle, erwartet", [(A, 302), (BL, 302), (P, 403), (M, 403), (L, 403)])
def test_person_einladen(konten, bereich_a, rolle, erwartet):
    antwort = angemeldet(konten[rolle]).post("/einstellungen/personen/einladen/", {
        "anzeigename": "Person 40", "email": "person40@example.test", "bereich": bereich_a.pk, "rolle": Rolle.MITARBEITER,
    })
    assert antwort.status_code == erwartet
    assert Konto.objects.filter(email="person40@example.test").exists() is (erwartet == 302)


def test_bereichsleitung_kann_niemanden_zum_admin_machen(konten):
    ziel = konten[M]
    antwort = angemeldet(konten[BL]).post(f"/einstellungen/personen/{ziel.pk}/", {
        "anzeigename": ziel.person.anzeigename, "email": ziel.email, "rolle": Rolle.ADMIN,
    })
    assert antwort.status_code == 200  # Formularfehler, keine Änderung
    ziel.refresh_from_db()
    assert ziel.rolle == Rolle.MITARBEITER


def test_bereichsleitung_darf_admin_konto_nicht_bearbeiten(konten):
    c = angemeldet(konten[BL])
    assert c.get(f"/einstellungen/personen/{konten[A].pk}/").status_code == 403
    assert c.post(f"/personen/{konten[A].pk}/deaktivieren/").status_code == 403
    assert konten[A].is_active


def test_rollenaenderung_wird_protokolliert(konten):
    from kern.models import Protokolleintrag

    ziel = konten[M]
    angemeldet(konten[BL]).post(f"/einstellungen/personen/{ziel.pk}/", {
        "anzeigename": ziel.person.anzeigename, "email": ziel.email, "rolle": Rolle.PLANER,
        "bereich": ziel.person.bereich_id,
    })
    eintrag = Protokolleintrag.objects.get(objekt_typ="konto", objekt_id=ziel.pk, aktion="geaendert")
    assert eintrag.daten["rolle"] == [Rolle.MITARBEITER, Rolle.PLANER]
    assert eintrag.akteur == konten[BL].person


# --- Platzhalter, Ansichten, Einstellungen ---

@pytest.mark.parametrize("rolle, erwartet", [(BL, 302), (P, 302), (M, 403), (L, 403)])
def test_platzhalter_anlegen(konten, bereich_a, rolle, erwartet):
    antwort = angemeldet(konten[rolle]).post("/einstellungen/personen/platzhalter/", {"anzeigename": "Aushilfe 3", "bereich": bereich_a.pk})
    assert antwort.status_code == erwartet
    angelegt = list(Person.objects.filter(anzeigename="Aushilfe 3").values_list("bereich_id", "erstellt_von_id"))
    assert angelegt == ([(bereich_a.pk, konten[rolle].person_id)] if erwartet == 302 else [])


@pytest.mark.parametrize("rolle, erwartet", [(A, 302), (BL, 302), (P, 403), (M, 403)])
def test_ansicht_anlegen(konten, bereich_a, rolle, erwartet):
    antwort = angemeldet(konten[rolle]).post("/einstellungen/ansichten/teamplaner/neu/", {
        "name": "Bereich A", "bereiche": [bereich_a.pk], "wochen": 2,
    })
    assert antwort.status_code == erwartet
    assert TeamplanerAnsicht.objects.exists() is (erwartet == 302)


@pytest.mark.parametrize("rolle, erwartet", [(A, 200), (BL, 403), (P, 403)])
def test_status_anlegen_nur_admin(konten, rolle, erwartet):
    antwort = angemeldet(konten[rolle]).post("/einstellungen/listen/status/neu/", {"neu-name": "Abgenommen"},
                                              HTTP_HX_REQUEST="true")
    assert antwort.status_code == erwartet
    assert Status.objects.filter(name="Abgenommen").exists() is (erwartet == 200)


# --- Projekte und Aufgaben ---

@pytest.mark.parametrize("rolle, erwartet", [(BL, 302), (P, 302), (M, 403), (L, 403)])
def test_projekt_anlegen(konten, rolle, erwartet):
    antwort = angemeldet(konten[rolle]).post("/projekte/neu/", {"name": "Prototyp Förderband", "farbe": "blau"})
    assert antwort.status_code == erwartet
    assert Projekt.objects.filter(name="Prototyp Förderband").exists() is (erwartet == 302)


def test_projekt_bearbeiten_nur_ab_planer(konten, projekt):
    for rolle in (M, L):
        with nichts_geaendert(projekt):
            antwort = angemeldet(konten[rolle]).post(f"/projekte/{projekt.pk}/bearbeiten/", {"name": "x", "farbe": "rot"})
            assert antwort.status_code == 403
            assert angemeldet(konten[rolle]).post(f"/projekte/{projekt.pk}/bearbeiten/", {"archivieren": "1"}).status_code == 403
    assert angemeldet(konten[P]).post(f"/projekte/{projekt.pk}/bearbeiten/", {"name": "Neubau Halle 2", "farbe": "rot"}).status_code == 302
    projekt.refresh_from_db()
    assert (projekt.name, projekt.farbe) == ("Neubau Halle 2", "rot")


def feld_aendern(konto, aufgabe, feld, wert):
    return angemeldet(konto).post(f"/aufgaben/{aufgabe.pk}/feld/", {"feld": feld, "wert": wert, "version": aufgabe.version})


def test_aufgabe_bearbeiten_mitarbeiter_nur_als_mitglied(konten, aufgabe, projekt):
    datum = "2026-11-05"
    assert feld_aendern(konten[M], aufgabe, "faellig_am", datum).status_code == 403
    assert feld_aendern(konten[L], aufgabe, "faellig_am", datum).status_code == 403
    projekt.mitglieder.add(konten[M].person, konten[L].person)
    assert feld_aendern(konten[M], aufgabe, "faellig_am", datum).status_code == 200
    assert feld_aendern(konten[L], aufgabe, "faellig_am", datum).status_code == 403
    aufgabe.refresh_from_db()
    assert aufgabe.faellig_am.isoformat() == datum



def test_mitarbeiter_als_projektleitung_bearbeitet_aufgaben(konten, aufgabe, projekt):
    """Projektleitung ohne Mitgliedschaft genügt (in conftest ist die Projektleitung eine Bereichsleitung,
    die schon über die Rolle darf)."""
    projekt.projektleitung = konten[M].person
    projekt.save()
    assert feld_aendern(konten[M], aufgabe, "faellig_am", "2026-11-06").status_code == 200
    aufgabe.refresh_from_db()
    assert aufgabe.faellig_am.isoformat() == "2026-11-06"

@pytest.mark.parametrize("rolle, erwartet", [(P, 302), (M, 302), (L, 403)])
def test_abschliessen(konten, aufgabe, rolle, erwartet):
    antwort = angemeldet(konten[rolle]).post(f"/aufgaben/{aufgabe.pk}/erledigt/", {"erledigt": "1"})
    assert antwort.status_code == erwartet
    aufgabe.refresh_from_db()
    assert aufgabe.status.ist_erledigt is (erwartet == 302)


@pytest.mark.parametrize("rolle, erwartet", [(P, 302), (M, 302), (L, 403)])
def test_kommentieren(konten, aufgabe, rolle, erwartet):
    antwort = angemeldet(konten[rolle]).post(f"/aufgaben/{aufgabe.pk}/kommentare/", {"text": "Erledigt bis Mittwoch"})
    assert antwort.status_code == erwartet
    assert Kommentar.objects.exists() is (erwartet == 302)


def test_aufgabe_loeschen_nur_mit_bearbeitungsrecht(konten, aufgabe):
    assert angemeldet(konten[M]).post(f"/aufgaben/{aufgabe.pk}/loeschen/").status_code == 403
    assert angemeldet(konten[P]).post(f"/aufgaben/{aufgabe.pk}/loeschen/").status_code == 302
    assert not Aufgabe.objects.filter(pk=aufgabe.pk).exists()


def test_aufgabe_lesen_alle_rollen(konten, aufgabe):
    for rolle in ROLLEN:
        assert angemeldet(konten[rolle]).get(f"/aufgaben/{aufgabe.pk}/").status_code == 200


# --- Anhänge ---

def test_anhang_hochladen_und_herunterladen(konten, aufgabe, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    datei = SimpleUploadedFile("Zeichnung_Halle.pdf", b"%PDF-1.4 test", content_type="application/pdf")
    assert angemeldet(konten[L]).post(f"/aufgaben/{aufgabe.pk}/anhaenge/", {"datei": datei}).status_code == 403
    datei.seek(0)
    assert angemeldet(konten[M]).post(f"/aufgaben/{aufgabe.pk}/anhaenge/", {"datei": datei}).status_code == 302
    anhang = Anhang.objects.get()
    assert anhang.dateiname == "Zeichnung_Halle.pdf" and "Zeichnung" not in anhang.datei.name
    antwort = angemeldet(konten[L]).get(f"/anhaenge/{anhang.pk}/")
    assert antwort.status_code == 200 and antwort["Content-Type"] == "application/pdf"
    assert Client().get(f"/anhaenge/{anhang.pk}/").status_code == 302  # nicht angemeldet


def test_html_anhang_wird_nur_als_download_ausgeliefert(konten, aufgabe, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    datei = SimpleUploadedFile("x.html", b"<script>alert(1)</script>", content_type="text/html")
    angemeldet(konten[M]).post(f"/aufgaben/{aufgabe.pk}/anhaenge/", {"datei": datei})
    antwort = angemeldet(konten[M]).get(f"/anhaenge/{Anhang.objects.get().pk}/")
    assert antwort["Content-Type"] == "application/octet-stream"
    assert "attachment" in antwort["Content-Disposition"]


def test_feld_zum_hochladen_nur_mit_recht(konten, aufgabe, settings):
    settings.TEAMPLANER_ANHANG_MAX_MB = 7
    seite = angemeldet(konten[M]).get(f"/aufgaben/{aufgabe.pk}/").content.decode()
    assert "data-anhang-feld" in seite and 'data-max-mb="7"' in seite
    assert "data-anhang-feld" not in angemeldet(konten[L]).get(f"/aufgaben/{aufgabe.pk}/").content.decode()


def test_anhang_groessenlimit(konten, aufgabe, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.TEAMPLANER_ANHANG_MAX_MB = 1
    datei = SimpleUploadedFile("gross.bin", b"0" * (1024 * 1024 + 1))
    angemeldet(konten[M]).post(f"/aufgaben/{aufgabe.pk}/anhaenge/", {"datei": datei})
    assert not Anhang.objects.exists()


def test_anhang_loeschen_nur_eigene_oder_mit_bearbeitungsrecht(konten, aufgabe, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    datei = SimpleUploadedFile("foto.jpg", b"jpg", content_type="image/jpeg")
    angemeldet(konten[P]).post(f"/aufgaben/{aufgabe.pk}/anhaenge/", {"datei": datei})
    anhang = Anhang.objects.get()
    assert angemeldet(konten[M]).post(f"/anhaenge/{anhang.pk}/loeschen/").status_code == 403
    assert angemeldet(konten[P]).post(f"/anhaenge/{anhang.pk}/loeschen/").status_code == 302
    assert not Anhang.objects.exists()


def test_einteilung_im_verlauf_nur_fuer_berechtigte_sichtbar(konten, aufgabe, person_b, ansicht_a):
    from planung import dienste
    from tests.conftest import MI, MO, freigeben

    dienste.einteilung_anlegen(konten[BL], aufgabe=aufgabe, person=person_b, von=MO, bis=MI)
    freigeben(ansicht_a, konten[P])
    text_bl = angemeldet(konten[BL]).get(f"/aufgaben/{aufgabe.pk}/").content.decode()
    text_p = angemeldet(konten[P]).get(f"/aufgaben/{aufgabe.pk}/").content.decode()
    assert "auf Person 11" in text_bl
    assert "auf Person 11" not in text_p


def test_person_wird_nicht_geloescht_sondern_deaktiviert(konten):
    angemeldet(konten[BL]).post(f"/personen/{konten[M].pk}/deaktivieren/")
    person = Person.objects.get(pk=konten[M].pk)
    assert person.archiviert and not Konto.objects.get(pk=person.pk).is_active


# --- Startseite: für alle Rollen „Meine Aufgaben“ ---

@pytest.mark.parametrize("rolle", ROLLEN)
@pytest.mark.parametrize("url", ["/", "/start/"])
def test_startseite_ist_meine_aufgaben(konten, rolle, url):
    antwort = angemeldet(konten[rolle]).get(url)
    assert antwort.status_code == 302 and antwort.url == "/meine-aufgaben/"


def test_teamplaner_unter_eigenem_pfad_und_logo_zur_startseite(konten):
    c = angemeldet(konten[BL])
    seite = c.get("/teamplaner/")
    assert seite.status_code == 200
    inhalt = seite.content.decode()
    assert 'class="kopf__marke" href="/"' in inhalt
    assert 'href="/teamplaner/"' in inhalt  # Navigation


def test_teamplaner_gibt_namen_fuer_druckansicht_mit(konten):
    """Seitenkopf der Druckansicht (#118): „Gedruckt am … · Name“ kommt aus data-nutzer."""
    konto = konten[BL]
    inhalt = angemeldet(konto).get("/teamplaner/").content.decode()
    assert f'data-nutzer="{konto.person.anzeigename}"' in inhalt


@pytest.mark.parametrize("rolle", [P, M, L])
def test_anmeldung_ohne_next_zu_meine_aufgaben_mit_next_zur_seite(konten, rolle):
    from .conftest import TESTPASSWORT

    konto = konten[rolle]
    antwort = Client().post("/anmelden/", {"username": konto.email, "password": TESTPASSWORT})
    assert antwort.status_code == 302 and antwort.url == "/meine-aufgaben/"
    antwort = Client().post("/anmelden/?next=/projekte/", {"username": konto.email, "password": TESTPASSWORT,
                                                            "next": "/projekte/"})
    assert antwort.status_code == 302 and antwort.url == "/projekte/"
