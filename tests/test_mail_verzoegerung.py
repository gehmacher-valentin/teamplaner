"""E-Mail zu einer Benachrichtigung erst, wenn sie nach der Wartezeit noch ungelesen ist (#139)."""

from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from zusammenarbeit import mailverlauf
from zusammenarbeit.mail import offene_versenden, wartende_verwerfen
from zusammenarbeit.models import Benachrichtigung, Benachrichtigungsart, MailStatus

from .conftest import A, M, angemeldet

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture(autouse=True)
def smtp(settings):
    settings.EMAIL_HOST = "smtp.example.test"
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.TEAMPLANER_ADRESSE = "https://teamplaner.example.test"
    settings.TEAMPLANER_MAIL_VERZOEGERUNG_SEKUNDEN = 300
    settings.TEAMPLANER_MAIL_SAMMELN_SEKUNDEN = 60


def hinweis(konto, text="Sie wurden eingeteilt: Hallenboden Nord", vor=0, aufgabe=None, gelesen=False):
    jetzt = timezone.now()
    return Benachrichtigung.objects.create(
        empfaenger=konto.person, art=Benachrichtigungsart.EINTEILUNG_NEU, text=text, aufgabe=aufgabe,
        mail_status=MailStatus.OFFEN, erstellt_am=jetzt - timedelta(seconds=vor), gelesen_am=jetzt if gelesen else None)


def status(b):
    b.refresh_from_db()
    return b.mail_status


def test_innerhalb_der_wartezeit_gelesen_keine_mail(konten):
    b = hinweis(konten[M], vor=120, gelesen=True)
    assert offene_versenden() == 0 and mail.outbox == []
    assert status(b) == MailStatus.GELESEN
    # bleibt dabei, auch wenn die Wartezeit später abläuft
    Benachrichtigung.objects.filter(pk=b.pk).update(erstellt_am=timezone.now() - timedelta(seconds=400))
    assert offene_versenden() == 0 and status(b) == MailStatus.GELESEN


def test_fuenf_minuten_ungelesen_mail(konten):
    b = hinweis(konten[M], vor=290)
    assert offene_versenden() == 0 and status(b) == MailStatus.OFFEN
    Benachrichtigung.objects.filter(pk=b.pk).update(erstellt_am=timezone.now() - timedelta(seconds=301))
    assert offene_versenden() == 1 and status(b) == MailStatus.GESENDET
    (nachricht,) = mail.outbox
    assert nachricht.subject == "[Tagora] Sie wurden eingeteilt: Hallenboden Nord"


def test_aeltere_gelesen_juengere_nicht(konten):
    aeltere = hinweis(konten[M], "Sie wurden eingeteilt: Montag", vor=400, gelesen=True)
    juengere = hinweis(konten[M], "Sie wurden eingeteilt: Dienstag", vor=100)
    assert offene_versenden() == 0 and mail.outbox == []
    assert status(aeltere) == MailStatus.GELESEN and status(juengere) == MailStatus.OFFEN
    Benachrichtigung.objects.filter(pk=juengere.pk).update(erstellt_am=timezone.now() - timedelta(seconds=301))
    assert offene_versenden() == 1
    (nachricht,) = mail.outbox
    assert "Dienstag" in nachricht.subject and "Montag" not in nachricht.body


def test_alle_ungelesenen_zusammen(konten):
    """Ist die älteste ungelesene fällig, gehen auch jüngere mit: eine Sammelmail statt mehrerer."""
    hinweis(konten[M], "Sie wurden eingeteilt: Montag", vor=310)
    hinweis(konten[M], "Sie wurden eingeteilt: Dienstag", vor=10)
    assert offene_versenden() == 1
    (nachricht,) = mail.outbox
    assert nachricht.subject == "[Tagora] 2 neue Benachrichtigungen"


def test_ohne_verzoegerung_wie_bisher(konten, settings):
    settings.TEAMPLANER_MAIL_VERZOEGERUNG_SEKUNDEN = 0
    settings.TEAMPLANER_MAIL_SAMMELN_SEKUNDEN = 0
    b = hinweis(konten[M], gelesen=True)
    assert offene_versenden() == 1 and status(b) == MailStatus.GESENDET


def test_ohne_verzoegerung_gilt_das_sammelfenster(konten, settings):
    settings.TEAMPLANER_MAIL_VERZOEGERUNG_SEKUNDEN = 0
    hinweis(konten[M], vor=30)
    assert offene_versenden() == 0
    hinweis(konten[M], vor=61)
    assert offene_versenden() == 1


def test_versand_abgeschaltet_unveraendert(konten):
    a, b = hinweis(konten[M], vor=400), hinweis(konten[M], vor=10, gelesen=True)
    wartende_verwerfen()
    assert status(a) == MailStatus.KEINE and status(b) == MailStatus.KEINE


# --- Mailverlauf ---

def test_gelesen_im_mailverlauf(konten):
    b = hinweis(konten[M], vor=100, gelesen=True)
    offene_versenden()
    (eintrag,) = mailverlauf.verlauf(status=MailStatus.GELESEN)
    assert eintrag.id == b.pk and eintrag.status_text == "nicht nötig, gelesen"
    html = angemeldet(konten[A]).get("/einstellungen/mailversand/?status=gelesen").content.decode()
    assert f'data-mail="benachrichtigung-{b.pk}"' in html and "nicht nötig, gelesen" in html


def test_haengt_erst_nach_wartezeit_plus_frist(konten):
    hinweis(konten[M], vor=(15 * 60) + 100)
    assert not mailverlauf.zahlen()["haengt"]
    hinweis(konten[M], vor=(15 * 60) + 301)
    assert mailverlauf.zahlen()["haengt"]


# --- Aufgabe öffnen zählt als gelesen ---

def test_vollansicht_markiert_benachrichtigungen_zur_aufgabe(konten, aufgabe, projekt):
    from projekte.models import Aufgabe

    andere = Aufgabe.objects.create(projekt=projekt, abschnitt=aufgabe.abschnitt, titel="Andere", status=aufgabe.status)
    zur_aufgabe = hinweis(konten[M], aufgabe=aufgabe, vor=60)
    zur_anderen = hinweis(konten[M], aufgabe=andere, vor=60)
    ohne = hinweis(konten[M], vor=60)
    fremd = hinweis(konten[A], aufgabe=aufgabe, vor=60)
    assert angemeldet(konten[M]).get(f"/aufgaben/{aufgabe.pk}/").status_code == 200
    for b in (zur_aufgabe, zur_anderen, ohne, fremd):
        b.refresh_from_db()
    assert zur_aufgabe.gelesen_am is not None
    assert zur_anderen.gelesen_am is None and ohne.gelesen_am is None and fremd.gelesen_am is None
    Benachrichtigung.objects.update(erstellt_am=timezone.now() - timedelta(seconds=400))
    offene_versenden()
    assert status(zur_aufgabe) == MailStatus.GELESEN and status(zur_anderen) == MailStatus.GESENDET


def test_seitenleiste_markiert_und_zieht_die_glocke_nach(konten, aufgabe):
    hinweis(konten[M], aufgabe=aufgabe)
    hinweis(konten[M])
    html = angemeldet(konten[M]).get(f"/aufgaben/{aufgabe.pk}/?seitenleiste=1", **HX).content.decode()
    assert 'id="seitenleiste-inhalt"' in html
    assert 'id="ungelesen-zahl"' in html and 'hx-swap-oob="true"' in html and 'data-anzahl="1"' in html
    assert Benachrichtigung.objects.filter(gelesen_am__isnull=True).count() == 1


def test_seitenleiste_ohne_neue_gelesene_ohne_glocke(konten, aufgabe):
    html = angemeldet(konten[M]).get(f"/aufgaben/{aufgabe.pk}/?seitenleiste=1", **HX).content.decode()
    assert 'id="ungelesen-zahl"' not in html


def test_feldaenderung_aus_der_seitenleiste_markiert_nicht(konten, aufgabe):
    b = hinweis(konten[M], aufgabe=aufgabe)
    angemeldet(konten[M]).post(f"/aufgaben/{aufgabe.pk}/kommentare/", {"text": "Hallo", "seitenleiste": aufgabe.pk}, **HX)
    b.refresh_from_db()
    assert b.gelesen_am is None


def test_hinweis_in_den_einstellungen(konten, settings):
    c = angemeldet(konten[M])
    assert "nach 5 Minuten noch ungelesen" in c.get("/einstellungen/benachrichtigungen/").content.decode()
    settings.TEAMPLANER_MAIL_VERZOEGERUNG_SEKUNDEN = 0
    assert "noch ungelesen" not in c.get("/einstellungen/benachrichtigungen/").content.decode()
