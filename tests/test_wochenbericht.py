"""Wochenbericht (#137): Inhalt aus dem Protokoll, Projektauswahl und Filter, Rechte, Einstellungen, Menü, E-Mail."""

from datetime import date, datetime, timedelta

import pytest
from django.core import mail as django_mail
from django.urls import reverse
from django.utils import timezone

from kern.models import Protokolleintrag, Rolle
from projekte import dienste
from projekte import wochenbericht as wb
from projekte.models import Aufgabe, Projekt, Status, Wochenbericht
from zusammenarbeit.mail import offene_versenden
from zusammenarbeit.models import Postausgang

from .conftest import BL, M, P, angemeldet, nichts_geaendert

pytestmark = pytest.mark.django_db

# Do 17.12.2026, 6:30 Ortszeit
DONNERSTAG = 3


def lokal(*teile):
    return timezone.make_aware(datetime(*teile))


@pytest.fixture
def planer(konten):
    return konten[P]


@pytest.fixture
def einst(planer, projekt):
    e = Wochenbericht.objects.create(konto=planer, aktiv=True)
    wb.auswahl_speichern(e, {projekt.pk}, {projekt.pk})
    return e


def anlegen(konto, projekt, titel, **felder):
    return dienste.aufgabe_anlegen(konto, projekt, None, titel, **felder)


def titel(zeilen):
    return [z.titel for z in zeilen]


# ---------- Inhalt ----------

def test_abschnitte_aus_dem_protokoll(planer, einst, projekt):
    neu = anlegen(planer, projekt, "Rolltor einbauen", faellig_am=timezone.localdate() + timedelta(days=4))
    fertig = anlegen(planer, projekt, "Fundament Abnahme")
    dienste.erledigt_setzen(planer, fertig, True)
    weg = anlegen(planer, projekt, "Druckluftleitung prüfen")
    dienste.aufgabe_loeschen(planer, weg)

    b = wb.bericht(einst)
    assert titel(b.erledigt) == ["Fundament Abnahme"]
    assert b.erledigt[0].akteur == planer.person and b.erledigt[0].aufgabe == fertig
    assert set(titel(b.neu)) == {"Rolltor einbauen", "Fundament Abnahme"}  # gelöschte fehlen hier
    assert titel(b.geloescht) == ["Druckluftleitung prüfen"]
    assert b.geloescht[0].aufgabe is None and b.geloescht[0].projekt == projekt and b.geloescht[0].url == ""
    assert b.hat_aenderungen
    assert [a["schluessel"] for a in b.abschnitte] == ["erledigt", "neu", "ueberfaellig", "verschoben", "wieder",
                                                       "geloescht"]
    assert neu.pk in [z.aufgabe.pk for z in b.neu]


def test_wieder_geoeffnet_mit_zeitpunkt_des_erledigens(planer, einst, aufgabe):
    dienste.erledigt_setzen(planer, aufgabe, True)
    erledigt_am = Aufgabe.objects.get(pk=aufgabe.pk).erledigt_am
    dienste.erledigt_setzen(planer, Aufgabe.objects.get(pk=aufgabe.pk), False)
    b = wb.bericht(einst)
    assert titel(b.wieder) == ["Hallenboden Nord"]
    assert abs((b.wieder[0].erledigt_am - erledigt_am).total_seconds()) < 1
    assert b.erledigt == []  # Stand jetzt: offen


def test_erneut_erledigt_steht_nur_unter_erledigt(planer, einst, aufgabe):
    dienste.erledigt_setzen(planer, aufgabe, True)
    dienste.erledigt_setzen(planer, Aufgabe.objects.get(pk=aufgabe.pk), False)
    dienste.erledigt_setzen(planer, Aufgabe.objects.get(pk=aufgabe.pk), True)
    b = wb.bericht(einst)
    assert titel(b.erledigt) == ["Hallenboden Nord"] and b.wieder == []


def test_mehrfach_verschoben_ist_eine_zeile(planer, konten, einst, aufgabe):
    erster, zweiter, dritter = date(2026, 12, 11), date(2026, 12, 15), date(2026, 12, 21)
    Aufgabe.objects.filter(pk=aufgabe.pk).update(faellig_am=erster)
    for neu, konto in ((zweiter, planer), (dritter, konten[BL])):
        a = Aufgabe.objects.get(pk=aufgabe.pk)
        dienste.aufgabe_speichern(konto, a, {"faellig_am": neu}, a.version)
    (z,) = wb.bericht(einst).verschoben
    assert (z.vorher, z.nachher, z.anzahl) == (erster, dritter, 2)
    assert z.akteur == konten[BL].person  # zuletzt verschoben


def test_erste_faelligkeit_ist_keine_verschiebung(planer, einst, aufgabe):
    dienste.aufgabe_speichern(planer, aufgabe, {"faellig_am": date(2026, 12, 21)}, aufgabe.version)
    assert wb.bericht(einst).verschoben == []


def test_ueberfaellig_ist_stand_jetzt(planer, einst, projekt):
    heute = timezone.localdate()
    alt = Aufgabe.objects.create(projekt=projekt, titel="Materialbestellung", faellig_am=heute - timedelta(days=22),
                                 status=Status.standard_offen())
    Aufgabe.objects.create(projekt=projekt, titel="Schon fertig", faellig_am=heute - timedelta(days=3),
                           status=Status.standard_erledigt())
    Aufgabe.objects.create(projekt=projekt, titel="Heute fällig", faellig_am=heute, status=Status.standard_offen())
    b = wb.bericht(einst)
    assert titel(b.ueberfaellig) == ["Materialbestellung"]
    assert b.ueberfaellig[0].seit_tagen == 22 and b.ueberfaellig[0].aufgabe == alt
    assert not b.hat_aenderungen  # Überfällig ist ein Zustand, kein Ereignis


def test_nur_die_letzten_sieben_tage(planer, einst, projekt):
    anlegen(planer, projekt, "Vor kurzem")
    assert titel(wb.bericht(einst).neu) == ["Vor kurzem"]
    assert wb.bericht(einst, jetzt=timezone.now() + timedelta(days=7, minutes=1)).neu == []


def test_unteraufgaben_mit_pfad_und_filter(planer, einst, projekt):
    haupt = anlegen(planer, projekt, "Planung Halle")
    unter = dienste.aufgabe_anlegen(planer, projekt, None, "Stücklisten", eltern=haupt)
    tief = dienste.aufgabe_anlegen(planer, projekt, None, "Montage", eltern=unter)
    dienste.erledigt_setzen(planer, tief, True)
    b = wb.bericht(einst)
    (z,) = b.erledigt
    assert z.breadcrumb == "Neubau Lagerhalle / Planung Halle / Stücklisten"
    dienste.aufgabe_loeschen(planer, Aufgabe.objects.get(pk=haupt.pk))  # samt Unteraufgaben
    b = wb.bericht(einst)
    pfade = {z.titel: z.breadcrumb for z in b.geloescht}
    assert pfade == {"Planung Halle": "Neubau Lagerhalle", "Stücklisten": "Neubau Lagerhalle / Planung Halle",
                     "Montage": "Neubau Lagerhalle / Planung Halle / Stücklisten"}

    einst.unteraufgaben = False
    assert titel(wb.bericht(einst).geloescht) == ["Planung Halle"]


def test_ohne_unteraufgaben_in_allen_abschnitten(planer, einst, projekt):
    haupt = anlegen(planer, projekt, "Planung Halle", faellig_am=timezone.localdate() - timedelta(days=2))
    unter = dienste.aufgabe_anlegen(planer, projekt, None, "Stücklisten", eltern=haupt,
                                    faellig_am=timezone.localdate() - timedelta(days=1))
    dienste.erledigt_setzen(planer, Aufgabe.objects.get(pk=unter.pk), True)
    Aufgabe.objects.create(projekt=projekt, eltern=haupt, titel="Offen und alt", status=Status.standard_offen(),
                           faellig_am=timezone.localdate() - timedelta(days=5))
    einst.unteraufgaben = False
    b = wb.bericht(einst)
    assert titel(b.neu) == ["Planung Halle"] and b.erledigt == [] and titel(b.ueberfaellig) == ["Planung Halle"]


def test_protokoll_haelt_pfad_der_geloeschten_fest(planer, projekt):
    haupt = anlegen(planer, projekt, "Planung Halle")
    unter = dienste.aufgabe_anlegen(planer, projekt, None, "Stücklisten", eltern=haupt)
    pk = unter.pk
    dienste.aufgabe_loeschen(planer, unter)
    eintrag = Protokolleintrag.objects.get(objekt_typ="aufgabe", aktion="geloescht", aufgabe_id=pk)
    assert eintrag.daten["titel"] == "Stücklisten" and eintrag.daten["pfad"] == ["Planung Halle"]
    assert eintrag.daten["kontext"]["projekt"] == {"id": projekt.pk, "name": "Neubau Lagerhalle"}


def test_verschobene_per_filter_aus(planer, einst, aufgabe):
    einst.verschobene = False
    b = wb.bericht(einst)
    assert b.verschoben is None and "verschoben" not in [a["schluessel"] for a in b.abschnitte]


def test_sortiert_nach_projekt_dann_zeitpunkt(planer, einst, projekt):
    zweites = Projekt.objects.create(name="Prototyp Förderband", prioritaet=1)  # steht vor „Neubau Lagerhalle“
    wb.auswahl_speichern(einst, {projekt.pk, zweites.pk}, {projekt.pk, zweites.pk})
    anlegen(planer, projekt, "A älter")
    anlegen(planer, zweites, "B")
    anlegen(planer, projekt, "A neuer")
    assert titel(wb.bericht(einst).neu) == ["B", "A neuer", "A älter"]


# ---------- Projektauswahl und Sichtbarkeit ----------

def test_nur_gewaehlte_projekte(planer, einst, projekt):
    anderes = Projekt.objects.create(name="Kundendienst Süd")
    einst.neue_projekte = False
    anlegen(planer, anderes, "Nicht gewählt")
    assert wb.bericht(einst).neu == []


def test_neue_projekte_automatisch(planer, einst, projekt):
    anlegen(planer, Projekt.objects.create(name="Messestand"), "Im neuen Projekt")
    assert titel(wb.bericht(einst).neu) == ["Im neuen Projekt"]
    einst.neue_projekte = False
    assert wb.bericht(einst).neu == []


def test_abgewaehlte_projekte_bleiben_draussen(planer, einst, projekt):
    anderes = Projekt.objects.create(name="Kundendienst Süd")
    sichtbar = {projekt.pk, anderes.pk}
    wb.auswahl_speichern(einst, {projekt.pk}, sichtbar)  # „anderes“ ist jetzt bekannt und abgewählt
    anlegen(planer, anderes, "Abgewählt")
    assert wb.bericht(einst).neu == []


def test_archivierte_projekte_fallen_heraus(planer, einst, projekt):
    anlegen(planer, projekt, "Vor dem Archivieren")
    Projekt.objects.filter(pk=projekt.pk).update(archiviert_am=timezone.now())
    b = wb.bericht(einst)
    assert b.projekte == [] and b.neu == []
    Projekt.objects.filter(pk=projekt.pk).update(archiviert_am=None)
    assert titel(wb.bericht(einst).neu) == ["Vor dem Archivieren"]  # Auswahl bleibt erhalten


def test_unter_planer_leerer_bericht(planer, einst, projekt):
    anlegen(planer, projekt, "Etwas")
    planer.rolle = Rolle.MITARBEITER
    planer.save()
    assert wb.bericht(einst).projekte == []


# ---------- Rechte, Seiten und Menü ----------

@pytest.mark.parametrize("rolle", [M, Rolle.LESEND])
def test_unter_planer_kein_zugang(konten, rolle):
    client = angemeldet(konten[rolle])
    assert client.get(reverse("wochenbericht")).status_code == 403
    assert client.get(reverse("einst_wochenbericht")).status_code == 403
    with nichts_geaendert(Wochenbericht):
        antwort = client.post(reverse("einst_wochenbericht_speichern"), {"feld": "aktiv", "an": "1"})
    assert antwort.status_code == 403


def test_einstellungsseite_in_der_unternavigation(konten):
    assert "Wochenbericht" in angemeldet(konten[P]).get(reverse("einst_profil")).content.decode()
    assert reverse("einst_wochenbericht") not in angemeldet(konten[M]).get(reverse("einst_profil")).content.decode()


def test_ohne_bericht_zur_einstellungsseite(planer):
    antwort = angemeldet(planer).get(reverse("wochenbericht"))
    assert antwort.status_code == 302 and antwort.url == reverse("einst_wochenbericht")


def test_menuepunkt_nur_mit_bericht(planer, einst):
    client = angemeldet(planer)
    menue = f'href="{reverse("wochenbericht")}"'
    assert menue in client.get(reverse("meine_aufgaben")).content.decode()
    einst.aktiv = False
    einst.save()
    assert menue not in client.get(reverse("meine_aufgaben")).content.decode()


def test_rolle_sinkt_menue_weg_einstellungen_bleiben(planer, einst):
    planer.rolle = Rolle.MITARBEITER
    planer.save()
    client = angemeldet(planer)
    assert f'href="{reverse("wochenbericht")}"' not in client.get(reverse("meine_aufgaben")).content.decode()
    assert Wochenbericht.objects.filter(konto=planer, aktiv=True).exists()
    planer.rolle = Rolle.PLANER
    planer.save()
    assert f'href="{reverse("wochenbericht")}"' in client.get(reverse("meine_aufgaben")).content.decode()


def test_webansicht(planer, einst, projekt):
    fertig = anlegen(planer, projekt, "Fundament Abnahme")
    dienste.erledigt_setzen(planer, fertig, True)
    Aufgabe.objects.create(projekt=projekt, titel="Materialbestellung", status=Status.standard_offen(),
                           faellig_am=timezone.localdate() - timedelta(days=3))
    spaeter = anlegen(planer, projekt, "Regalsystem", faellig_am=timezone.localdate() - timedelta(days=1))
    for tage in (2, 9):
        a = Aufgabe.objects.get(pk=spaeter.pk)
        dienste.aufgabe_speichern(planer, a, {"faellig_am": timezone.localdate() + timedelta(days=tage)}, a.version)
    wieder = anlegen(planer, projekt, "Gurtspannung")
    dienste.erledigt_setzen(planer, wieder, True)
    dienste.erledigt_setzen(planer, Aufgabe.objects.get(pk=wieder.pk), False)
    dienste.aufgabe_loeschen(planer, anlegen(planer, projekt, "Druckluftleitung"))
    antwort = angemeldet(planer).get(reverse("wochenbericht"))
    assert antwort.status_code == 200
    html = antwort.content.decode()
    assert 'aria-current="page"><span>Wochenbericht' in html
    assert f'href="{reverse("aufgabe", args=[fertig.pk])}"' in html
    assert "Materialbestellung" in html and "seit 3 Tagen" in html
    assert "wb-kachel--erledigt wb-kachel--mit" in html and "wb-kachel--ueberfaellig wb-kachel--mit" in html
    assert "2× verschoben" in html and "war erledigt am" in html and "<del" in html and "Druckluftleitung" in html
    assert "1 Projekt" in html and f'href="{reverse("einst_wochenbericht")}"' in html


# ---------- Einstellungen speichern ----------

def speichern(konto, **daten):
    return angemeldet(konto).post(reverse("einst_wochenbericht_speichern"), daten)


def test_einschalten_legt_einstellungen_mit_allen_projekten_an(planer, projekt):
    anderes = Projekt.objects.create(name="Kundendienst Süd")
    assert speichern(planer, feld="aktiv", an="1").status_code == 204
    e = Wochenbericht.objects.get(konto=planer)
    assert e.aktiv and not e.mail and e.letzter_versand is None
    assert set(e.projekte.values_list("pk", flat=True)) == {projekt.pk, anderes.pk}


def test_einstellungen_einzeln(planer, projekt):
    speichern(planer, feld="aktiv", an="1")
    speichern(planer, feld="unteraufgaben")  # ohne „an“ = aus
    speichern(planer, feld="verschobene")
    speichern(planer, feld="neue_projekte")
    speichern(planer, feld="wochentag", tag="3", an="1")
    speichern(planer, feld="wochentag", tag="0", an="1")
    speichern(planer, feld="wochentag", tag="3")
    e = Wochenbericht.objects.get(konto=planer)
    assert (e.unteraufgaben, e.verschobene, e.neue_projekte, e.wochentage) == (False, False, False, [0])


def test_email_einschalten_verschickt_nicht_sofort(planer):
    speichern(planer, feld="aktiv", an="1")
    vorher = timezone.now()
    speichern(planer, feld="zustellung", wert="mail")
    e = Wochenbericht.objects.get(konto=planer)
    assert e.mail and e.letzter_versand >= vorher
    speichern(planer, feld="zustellung", wert="web")
    assert not Wochenbericht.objects.get(konto=planer).mail


def test_projekte_einzeln_alle_keine(planer, projekt):
    anderes = Projekt.objects.create(name="Kundendienst Süd")
    antwort = speichern(planer, feld="projekt", projekt=str(anderes.pk))  # abwählen
    assert antwort.status_code == 200 and "1 von 2 sichtbaren Projekten" in antwort.content.decode()
    e = Wochenbericht.objects.get(konto=planer)
    assert list(e.projekte.values_list("pk", flat=True)) == [projekt.pk]
    antwort = speichern(planer, feld="projekte", wert="keine")
    assert "0 von 2" in antwort.content.decode() and not e.projekte.exists()
    speichern(planer, feld="projekte", wert="alle")
    assert e.projekte.count() == 2


@pytest.mark.parametrize("daten", [
    {"feld": "unbekannt"}, {"feld": "zustellung", "wert": "fax"}, {"feld": "wochentag", "tag": "7", "an": "1"},
    {"feld": "wochentag", "tag": "x"}, {"feld": "projekt", "projekt": "999999", "an": "1"},
    {"feld": "projekte", "wert": "manche"},
])
def test_ungueltige_eingaben(planer, einst, daten):
    with nichts_geaendert(einst):
        assert speichern(planer, **daten).status_code == 400


def test_archiviertes_projekt_nicht_waehlbar(planer, einst, projekt):
    archiv = Projekt.objects.create(name="Alt", archiviert_am=timezone.now())
    assert speichern(planer, feld="projekt", projekt=str(archiv.pk), an="1").status_code == 400
    assert not einst.projekte.filter(pk=archiv.pk).exists()


def test_einstellungsseite(planer, einst, projekt):
    html = angemeldet(planer).get(reverse("einst_wochenbericht")).content.decode()
    assert "Neubau Lagerhalle" in html and "Projektleitung Person 00" in html
    assert 'id="zustellung"' in html and 'id="projekte"' in html and "1 von 1 sichtbaren Projekt" in html


# ---------- E-Mail ----------

@pytest.fixture
def smtp(settings):
    settings.EMAIL_HOST = "smtp.example.test"
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.TEAMPLANER_ADRESSE = "https://teamplaner.example.test"


@pytest.fixture
def per_mail(einst):
    einst.mail, einst.wochentage = True, [DONNERSTAG]
    einst.save()
    return einst


def test_versand_um_sechs_am_gewaehlten_tag(smtp, planer, per_mail, projekt):
    assert wb.wochenberichte_versenden(lokal(2026, 12, 17, 5, 59)) == 0
    assert wb.wochenberichte_versenden(lokal(2026, 12, 16, 6, 30)) == 0  # Mittwoch nicht gewählt
    assert wb.wochenberichte_versenden(lokal(2026, 12, 17, 6, 0)) == 1
    assert wb.wochenberichte_versenden(lokal(2026, 12, 17, 9, 0)) == 0  # heute schon verschickt
    assert wb.wochenberichte_versenden(lokal(2026, 12, 24, 6, 1)) == 1  # eine Woche später wieder
    (m, _zweite) = Postausgang.objects.filter(art=Postausgang.Art.WOCHENBERICHT, konto=planer)
    assert m.empfaenger == planer.email


def test_versand_nachgeholt_wenn_dienst_spaeter_laeuft(smtp, per_mail):
    assert wb.wochenberichte_versenden(lokal(2026, 12, 17, 14, 0)) == 1


@pytest.mark.parametrize("aenderung", ["web", "aus", "rolle", "deaktiviert", "ohne_versand"])
def test_kein_versand(smtp, settings, planer, per_mail, aenderung):
    if aenderung == "web":
        Wochenbericht.objects.filter(pk=per_mail.pk).update(mail=False)
    elif aenderung == "aus":
        Wochenbericht.objects.filter(pk=per_mail.pk).update(aktiv=False)
    elif aenderung == "rolle":
        planer.rolle = Rolle.MITARBEITER
        planer.save()
    elif aenderung == "deaktiviert":
        planer.person.archivieren()
    else:
        settings.EMAIL_HOST = ""
    assert wb.wochenberichte_versenden(lokal(2026, 12, 17, 6, 30)) == 0
    assert not Postausgang.objects.filter(art=Postausgang.Art.WOCHENBERICHT).exists()


def test_mail_mit_aenderungen(smtp, planer, per_mail, projekt):
    fertig = anlegen(planer, projekt, "Fundament Abnahme")
    dienste.erledigt_setzen(planer, fertig, True)
    Aufgabe.objects.create(projekt=projekt, titel="Materialbestellung", status=Status.standard_offen(),
                           faellig_am=timezone.localdate() - timedelta(days=2))
    jetzt = timezone.now() + timedelta(minutes=1)
    termin = wb.versandtermin(jetzt) or wb.versandtermin(jetzt + timedelta(hours=7))
    per_mail.wochentage = [termin.weekday()]
    per_mail.save()
    assert wb.wochenberichte_versenden(max(jetzt, termin)) == 1
    assert offene_versenden() == 1
    (nachricht,) = django_mail.outbox
    assert nachricht.subject.startswith("Wochenbericht: 1 erledigt, 1 überfällig (")
    text = nachricht.body
    assert "ERLEDIGT (1)" in text and "Fundament Abnahme" in text
    assert f"https://teamplaner.example.test/aufgaben/{fertig.pk}/" in text
    assert "Wochenbericht in Tagora öffnen: https://teamplaner.example.test/wochenbericht/" in text
    assert "Zustellung ändern: https://teamplaner.example.test/einstellungen/wochenbericht/#zustellung" in text
    (html, typ), = nachricht.alternatives
    assert typ == "text/html"
    assert f'href="https://teamplaner.example.test/aufgaben/{fertig.pk}/"' in html
    assert "Filter ändern" in html and "Zustellung ändern" in html
    assert "Keine Änderungen" not in html and "E-Mail-Einstellungen ändern" not in html


def test_mail_ohne_aenderungen_mit_ueberfaelligen(smtp, planer, einst, projekt):
    Aufgabe.objects.create(projekt=projekt, titel="Materialbestellung", status=Status.standard_offen(),
                           faellig_am=timezone.localdate() - timedelta(days=2))
    b = wb.bericht(einst)
    betreff, text, html = wb.mail_inhalt(b, planer)
    assert betreff.startswith("Wochenbericht: keine Änderungen, 1 überfällig (")
    assert "Keine Änderungen in den letzten 7 Tagen." in text and "ÜBERFÄLLIG (1)" in text
    assert "Keine Änderungen in den letzten 7 Tagen." in html and "Filter anpassen" in html
    assert "Materialbestellung" in html


def test_mail_ganz_ohne_aenderungen(planer, einst):
    betreff, _text, _html = wb.mail_inhalt(wb.bericht(einst), planer)
    assert betreff.startswith("Wochenbericht: keine Änderungen (")


def test_mail_in_der_sprache_der_person(smtp, planer, einst, projekt):
    planer.sprache = "en"
    planer.save()
    dienste.erledigt_setzen(planer, anlegen(planer, projekt, "Fundament Abnahme"), True)
    betreff, text, _html = wb.mail_inhalt(wb.bericht(einst), planer)
    assert betreff.startswith("Weekly report: 1 completed, 0 overdue (")
    assert "Open the weekly report in Tagora" in text


def test_zeitraum_kurz():
    def b(von, bis):
        return wb.Bericht(beginn=lokal(*von), ende=lokal(*bis), projekte=[])

    assert wb.zeitraum_kurz(b((2026, 12, 10, 6), (2026, 12, 17, 6))) == "10.–17.12."
    assert wb.zeitraum_kurz(b((2026, 11, 28, 6), (2026, 12, 5, 6))) == "28.11.–5.12."
    assert wb.zeitraum_kurz(b((2026, 12, 28, 6), (2027, 1, 4, 6))) == "28.12.2026–4.1.2027"
