"""Push-Benachrichtigungen (zusammenarbeit.push, zusammenarbeit.webpush) und Web-App (Service Worker,
Seite ohne Netz, Manifest).

Verschickt wird hier nichts: ``webpush.senden`` ist ersetzt. Was beim Push-Dienst ankäme, wird mit dem
Schlüssel des „Geräts“ entschlüsselt und geprüft.
"""

import base64
import hashlib
import hmac
import json
import os
import struct
from datetime import timedelta
from io import StringIO
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings as django_settings
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.utils import timezone

from kern import views as kern_views
from kern.models import Systemeinstellungen
from projekte import dienste as projekte
from verwaltung.aufraeumen import aufraeumen
from zusammenarbeit import push, webpush
from zusammenarbeit.models import Benachrichtigung, MailStatus, PushAbo, PushSchluessel

from .conftest import BL, A, M, P, angemeldet

pytestmark = pytest.mark.django_db

ENDPUNKT = "https://web.push.apple.com/QGuQyavXutnMtQ8TcIwWk6t0"


# ---------- Hilfen: ein „Gerät“ mit eigenem Schlüssel ----------

class Geraet:
    """Schlüssel wie im Browser (PushSubscription), dazu Entschlüsseln nach RFC 8291."""

    def __init__(self, endpunkt=ENDPUNKT):
        self.privat = ec.generate_private_key(ec.SECP256R1())
        self.auth = os.urandom(16)
        self.endpunkt = endpunkt

    @property
    def p256dh(self):
        return webpush.b64url(self.privat.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))

    def abo(self):
        return {"endpoint": self.endpunkt, "expirationTime": None,
                "keys": {"p256dh": self.p256dh, "auth": webpush.b64url(self.auth)}}

    def entschluesseln(self, rumpf):
        salt, (rs, idlen) = rumpf[:16], struct.unpack("!IB", rumpf[16:21])
        as_punkt, chiffrat = rumpf[21:21 + idlen], rumpf[21 + idlen:]
        assert rs == 4096
        ua_punkt = webpush.b64url_lesen(self.p256dh)
        ecdh = self.privat.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_punkt))

        def hkdf(s, ikm, info, n):
            prk = hmac.new(s, ikm, hashlib.sha256).digest()
            return hmac.new(prk, info + b"\x01", hashlib.sha256).digest()[:n]

        ikm = hkdf(self.auth, ecdh, b"WebPush: info\x00" + ua_punkt + as_punkt, 32)
        klar = AESGCM(hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)).decrypt(
            hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12), chiffrat, None)
        assert klar.endswith(b"\x02")
        return klar[:-1]


@pytest.fixture
def versand(monkeypatch):
    """Ersetzt den Versand: ``versand.antworten`` (Status je Aufruf, sonst 201), ``versand.gesendet``."""

    class Versand:
        antworten = []
        gesendet = []

    def senden(endpunkt, rumpf, autorisierung, **optionen):
        Versand.gesendet.append({"endpunkt": endpunkt, "rumpf": rumpf, "autorisierung": autorisierung, **optionen})
        status = Versand.antworten.pop(0) if Versand.antworten else 201
        return webpush.Antwort(status, "" if status < 300 else "Fehler")

    Versand.antworten, Versand.gesendet = [], []
    monkeypatch.setattr(webpush, "senden", senden)
    return Versand


def einrichten(konto, geraet=None, *arten):
    """Gerät über die Seite einrichten wie der Browser; gibt (Client, Gerät) zurück."""
    geraet = geraet or Geraet()
    c = angemeldet(konto)
    c.get("/meine-aufgaben/")  # Sitzung anlegen
    antwort = c.post("/push/abo/", {"abo": geraet.abo(), "app": True}, content_type="application/json",
                     HTTP_USER_AGENT="Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 "
                                     "(KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1")
    assert antwort.status_code == 204, antwort.content
    if arten:
        konto.refresh_from_db()
        konto.push_einstellungen = {a: True for a in arten}
        konto.save(update_fields=["push_einstellungen"])
    return c, geraet


def toast(antwort):
    return json.loads(antwort["HX-Trigger"])["toasts"][0]["text"]


def zuweisen(von, an, aufgabe):
    projekte.aufgabe_speichern(von, aufgabe, {"verantwortlich": an.person}, None)
    return Benachrichtigung.objects.filter(empfaenger=an.person).latest("id")


# ---------- Protokoll: Verschlüsselung und VAPID ----------

def test_verschluesselung_wie_im_beispiel_des_rfc_8291():
    """Anhang A von RFC 8291: gleiche Schlüssel und gleicher Salt ergeben genau dieselben Bytes."""
    privat = ec.derive_private_key(
        int.from_bytes(webpush.b64url_lesen("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"), ec.SECP256R1())
    rumpf = webpush.verschluesseln(
        b"When I grow up, I want to be a watermelon",
        "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
        "BTBZMqHH6r4Tts7J_aSIgg", _privat=privat, _salt=webpush.b64url_lesen("DGv6ra1nlYgDCS1FRnbzlw"))
    assert webpush.b64url(rumpf) == (
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEq"
        "KK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")


def test_verschluesselung_jedes_mal_anders_und_entschluesselbar():
    geraet = Geraet()
    a = webpush.verschluesseln(b"Hallo", geraet.p256dh, webpush.b64url(geraet.auth))
    b = webpush.verschluesseln(b"Hallo", geraet.p256dh, webpush.b64url(geraet.auth))
    assert a != b and geraet.entschluesseln(a) == geraet.entschluesseln(b) == b"Hallo"


def test_zu_lange_nachricht_und_kaputte_schluessel_abgelehnt():
    geraet = Geraet()
    with pytest.raises(ValueError):
        webpush.verschluesseln(b"x" * (webpush.MAX_NACHRICHT + 1), geraet.p256dh, webpush.b64url(geraet.auth))
    webpush.verschluesseln(b"x" * webpush.MAX_NACHRICHT, geraet.p256dh, webpush.b64url(geraet.auth))
    with pytest.raises(ValueError):
        webpush.oeffentlicher_schluessel_pruefen(geraet.p256dh[:-4], webpush.b64url(geraet.auth))
    with pytest.raises(ValueError):  # Punkt nicht auf der Kurve
        webpush.oeffentlicher_schluessel_pruefen(webpush.b64url(b"\x04" + b"\x01" * 64), webpush.b64url(geraet.auth))


def test_vapid_signiert_fuer_den_push_dienst():
    privat = webpush.schluessel_laden(webpush.schluessel_erzeugen())
    kopf = webpush.vapid_kopf(privat, ENDPUNKT + "?x=1", "https://tagora.example.test", jetzt=1_000_000)
    assert kopf.startswith("vapid t=")
    jwt, k = kopf[len("vapid t="):].split(", k=")
    assert k == webpush.oeffentlich(privat)
    teile = jwt.split(".")
    assert json.loads(webpush.b64url_lesen(teile[0])) == {"typ": "JWT", "alg": "ES256"}
    assert json.loads(webpush.b64url_lesen(teile[1])) == {
        "aud": "https://web.push.apple.com", "exp": 1_000_000 + 12 * 3600, "sub": "https://tagora.example.test"}
    signatur = webpush.b64url_lesen(teile[2])
    assert len(signatur) == 64
    oeffentlich = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), webpush.b64url_lesen(k))
    oeffentlich.verify(encode_dss_signature(int.from_bytes(signatur[:32], "big"), int.from_bytes(signatur[32:], "big")),
                       f"{teile[0]}.{teile[1]}".encode(), ec.ECDSA(hashes.SHA256()))


def test_schluessel_der_installation_bleibt():
    eins = push.oeffentlicher_schluessel()
    assert PushSchluessel.objects.count() == 1
    assert push.oeffentlicher_schluessel() == eins
    assert len(webpush.b64url_lesen(eins)) == 65


def test_kontakt_fuer_die_push_dienste(settings):
    settings.TEAMPLANER_PUSH_KONTAKT = ""
    settings.TEAMPLANER_ADRESSE = "https://tagora.example.test/"
    assert push.kontakt() == "https://tagora.example.test"
    settings.TEAMPLANER_ADRESSE = "http://localhost:8000"
    settings.DEFAULT_FROM_EMAIL = "Tagora <tagora@example.test>"
    assert push.kontakt() == "mailto:tagora@example.test"
    settings.TEAMPLANER_PUSH_KONTAKT = "mailto:it@example.test"
    assert push.kontakt() == "mailto:it@example.test"


@pytest.mark.parametrize("url, erlaubt", [
    (ENDPUNKT, True),
    ("https://fcm.googleapis.com/fcm/send/abc", True),
    ("https://updates.push.services.mozilla.com/wpush/v2/abc", True),
    ("https://wns2-db5p.notify.windows.com/w/?token=abc", True),
    ("http://web.push.apple.com/abc", False),
    ("https://web.push.apple.com:8443/abc", False),
    ("https://nutzer:pw@web.push.apple.com/abc", False),
    ("https://push.apple.com.boese.example/abc", False),
    ("https://boesepush.apple.com/abc", False),
    ("https://127.0.0.1/abc", False),
    ("https://localhost/abc", False),
    ("https://[::1]/abc", False),
    ("kein url", False),
])
def test_nur_bekannte_push_dienste(url, erlaubt):
    assert push.endpunkt_erlaubt(url) is erlaubt


def test_weitere_push_dienste_einstellbar(settings):
    assert not push.endpunkt_erlaubt("https://push.intern.example/abc")
    settings.TEAMPLANER_PUSH_DIENSTE = ["push.intern.example"]
    assert push.endpunkt_erlaubt("https://push.intern.example/abc")


def test_geraetename():
    iphone = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 Version/18.1 Mobile Safari/604.1"
    assert push.geraetename(iphone, app=True) == "iPhone · Safari (App)"
    assert push.geraetename("Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36") == \
        "Android · Chrome"
    assert push.geraetename("Mozilla/5.0 (Windows NT 10.0) Chrome/131.0 Safari/537.36 Edg/131.0") == "Windows · Edge"
    assert push.geraetename("Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0") == "Linux · Firefox"
    assert push.geraetename("") == "Browser"


# ---------- Abo einrichten ----------

def test_abo_einrichten_gehoert_zur_sitzung(konten):
    c, geraet = einrichten(konten[M])
    abo = PushAbo.objects.get()
    assert abo.konto == konten[M] and abo.endpunkt == geraet.endpunkt
    assert abo.sitzung == c.session.session_key and abo.geraet == "iPhone · Safari (App)"
    # Erstes Gerät: Standardereignisse eingeschaltet
    konten[M].refresh_from_db()
    assert konten[M].push_einstellungen == {a: True for a in push.STANDARD_ARTEN}
    # Erneut melden ändert nichts an der Zahl
    c.post("/push/abo/", {"abo": geraet.abo()}, content_type="application/json")
    assert PushAbo.objects.count() == 1


def test_eigene_einstellungen_bleiben_beim_ersten_geraet(konten):
    konten[M].push_einstellungen = {"kommentar": True}
    konten[M].save(update_fields=["push_einstellungen"])
    einrichten(konten[M])
    konten[M].refresh_from_db()
    assert konten[M].push_einstellungen == {"kommentar": True}


@pytest.mark.parametrize("abo", [
    None,
    "text",
    {"endpoint": ENDPUNKT},
    {"endpoint": ENDPUNKT, "keys": {"p256dh": "kaputt", "auth": "AAAA"}},
    {"endpoint": "https://intern.example/hook", "keys": {"p256dh": "x", "auth": "y"}},
    {"endpoint": 5, "keys": {"p256dh": "x", "auth": "y"}},
])
def test_ungueltige_abos_abgelehnt(konten, abo):
    c = angemeldet(konten[M])
    assert c.post("/push/abo/", {"abo": abo}, content_type="application/json").status_code == 400
    assert c.post("/push/abo/", "kein json", content_type="application/json").status_code == 400
    assert not PushAbo.objects.exists()


def test_fremde_adresse_wird_nicht_aufgerufen(konten, versand):
    """Ein Abo mit beliebiger Adresse ließe den Server Anfragen ins interne Netz schicken."""
    geraet = Geraet("https://192.168.1.10/admin")
    c = angemeldet(konten[M])
    assert c.post("/push/abo/", {"abo": geraet.abo()}, content_type="application/json").status_code == 400
    # Auch ein nachträglich eingetragenes Abo nicht (z. B. Dienst aus TEAMPLANER_PUSH_DIENSTE entfernt)
    abo = PushAbo.objects.create(konto=konten[M], endpunkt=geraet.endpunkt, p256dh=geraet.p256dh,
                                 auth=webpush.b64url(geraet.auth), sitzung="x")
    assert push.an_abo(abo, b"{}").abo_weg and versand.gesendet == []
    assert not PushAbo.objects.exists()


def test_geraet_wechselt_das_konto(konten):
    """Meldet sich am selben Gerät jemand anderes an, gehört das Abo danach dieser Person."""
    _c, geraet = einrichten(konten[M])
    einrichten(konten[P], geraet)
    assert PushAbo.objects.get().konto == konten[P]


def test_nur_eigene_geraete_entfernen(konten):
    _c, geraet = einrichten(konten[M])
    abo = PushAbo.objects.get()
    fremd = angemeldet(konten[P])
    assert fremd.post(f"/push/geraete/{abo.pk}/entfernen/").status_code == 404
    fremd.post("/push/abo/entfernen/", {"endpoint": geraet.endpunkt}, content_type="application/json")
    assert PushAbo.objects.exists()
    eigen = angemeldet(konten[M])
    assert eigen.post(f"/push/geraete/{abo.pk}/entfernen/", HTTP_HX_REQUEST="true").status_code == 200
    assert not PushAbo.objects.exists()


def test_auf_diesem_geraet_ausschalten(konten):
    c, geraet = einrichten(konten[M])
    assert c.post("/push/abo/entfernen/", {"endpoint": geraet.endpunkt}, content_type="application/json").status_code == 204
    assert not PushAbo.objects.exists()
    assert c.post("/push/abo/entfernen/", {}, content_type="application/json").status_code == 400


def test_abmelden_beendet_push_auf_dem_geraet(konten):
    c, _geraet = einrichten(konten[M])
    einrichten(konten[M], Geraet("https://fcm.googleapis.com/fcm/send/zweites"))
    c.post("/abmelden/")
    assert list(PushAbo.objects.values_list("endpunkt", flat=True)) == ["https://fcm.googleapis.com/fcm/send/zweites"]


# ---------- Versand ----------

def test_benachrichtigung_als_push(konten, aufgabe, versand, settings):
    settings.TEAMPLANER_ADRESSE = "https://tagora.example.test"
    _c, geraet = einrichten(konten[M])  # Standard: Zuweisung an
    b = zuweisen(konten[BL], konten[M], aufgabe)
    assert b.push_status == MailStatus.OFFEN
    assert push.offene_pushen() == 1
    b.refresh_from_db()
    assert b.push_status == MailStatus.GESENDET
    [gesendet] = versand.gesendet
    assert gesendet["endpunkt"] == geraet.endpunkt and gesendet["autorisierung"].startswith("vapid t=")
    inhalt = json.loads(geraet.entschluesseln(gesendet["rumpf"]))
    assert inhalt == {"titel": "Tagora", "text": b.text, "url": aufgabe.get_absolute_url(), "kennung": f"b{b.pk}",
                      "ungelesen": 1}
    assert PushAbo.objects.get().zugestellt_am is not None
    assert push.offene_pushen() == 0  # nur einmal


def test_titel_mit_organisation(konten, aufgabe, versand):
    Systemeinstellungen.objects.update_or_create(pk=1, defaults={"organisation": "Wasserbaulabor"})
    _c, geraet = einrichten(konten[M])
    zuweisen(konten[BL], konten[M], aufgabe)
    push.offene_pushen()
    assert json.loads(geraet.entschluesseln(versand.gesendet[0]["rumpf"]))["titel"] == "Tagora · Wasserbaulabor"


def test_ohne_einstellung_oder_geraet_kein_push(konten, aufgabe, versand):
    b = zuweisen(konten[BL], konten[M], aufgabe)
    assert b.push_status == MailStatus.KEINE  # kein Gerät
    einrichten(konten[M])
    konten[M].push_einstellungen = {}
    konten[M].save(update_fields=["push_einstellungen"])
    b = zuweisen(konten[BL], konten[M], aufgabe)
    assert b.push_status == MailStatus.KEINE
    assert push.offene_pushen() == 0 and versand.gesendet == []


def test_push_unabhaengig_vom_mailversand(konten, aufgabe, versand, settings):
    settings.EMAIL_HOST = ""
    einrichten(konten[M])
    b = zuweisen(konten[BL], konten[M], aufgabe)
    assert b.mail_status == MailStatus.KEINE and b.push_status == MailStatus.OFFEN
    aus = StringIO()
    call_command("mails_versenden", stdout=aus)
    assert "1 Push-Benachrichtigung(en) verschickt." in aus.getvalue()


def test_abgelaufene_sitzung_bekommt_nichts(konten, aufgabe, versand):
    c, _geraet = einrichten(konten[M])
    Session.objects.filter(session_key=c.session.session_key).update(expire_date=timezone.now() - timedelta(minutes=1))
    b = zuweisen(konten[BL], konten[M], aufgabe)
    assert push.offene_pushen() == 0 and versand.gesendet == []
    b.refresh_from_db()
    assert b.push_status == MailStatus.KEINE
    assert aufraeumen()["push_geraete"] == 1 and not PushAbo.objects.exists()


def test_archivierte_person_bekommt_nichts(konten, aufgabe, versand):
    einrichten(konten[M])
    b = zuweisen(konten[BL], konten[M], aufgabe)
    konten[M].person.archiviert_am = timezone.now()
    konten[M].person.save(update_fields=["archiviert_am"])
    assert push.offene_pushen() == 0 and versand.gesendet == []
    b.refresh_from_db()
    assert b.push_status == MailStatus.KEINE


def test_abo_weg_beim_push_dienst(konten, aufgabe, versand):
    einrichten(konten[M])
    b = zuweisen(konten[BL], konten[M], aufgabe)
    versand.antworten = [410]
    assert push.offene_pushen() == 0
    assert not PushAbo.objects.exists()
    b.refresh_from_db()
    assert b.push_status == MailStatus.KEINE


def test_voruebergehender_fehler_wird_wiederholt(konten, aufgabe, versand, caplog):
    einrichten(konten[M])
    b = zuweisen(konten[BL], konten[M], aufgabe)
    versand.antworten = [503, 0, 429]
    for _ in range(3):
        assert push.offene_pushen() == 0
    b.refresh_from_db()
    assert b.push_status == MailStatus.OFFEN and b.push_versuche == 3
    assert "Push fehlgeschlagen" in caplog.text and "web.push.apple.com" in caplog.text
    assert push.offene_pushen() == 1
    versand.antworten = [500] * push.MAX_VERSUCHE
    b2 = Benachrichtigung.objects.create(empfaenger=konten[M].person, art="kommentar", text="Neuer Kommentar",
                                         aufgabe=aufgabe, push_status=MailStatus.OFFEN)
    for _ in range(push.MAX_VERSUCHE):
        push.offene_pushen()
    b2.refresh_from_db()
    assert b2.push_status == MailStatus.FEHLER


def test_abgelehnt_vom_push_dienst(konten, aufgabe, versand):
    einrichten(konten[M])
    b = zuweisen(konten[BL], konten[M], aufgabe)
    versand.antworten = [403]
    push.offene_pushen()
    b.refresh_from_db()
    assert b.push_status == MailStatus.FEHLER and PushAbo.objects.exists()


def test_veraltete_gehen_nicht_mehr_raus(konten, aufgabe, versand):
    einrichten(konten[M])
    b = zuweisen(konten[BL], konten[M], aufgabe)
    Benachrichtigung.objects.filter(pk=b.pk).update(erstellt_am=timezone.now() - timedelta(hours=25))
    assert push.offene_pushen() == 0 and versand.gesendet == []
    b.refresh_from_db()
    assert b.push_status == MailStatus.KEINE


def test_an_alle_geraete_einer_person(konten, aufgabe, versand):
    einrichten(konten[M])
    einrichten(konten[M], Geraet("https://fcm.googleapis.com/fcm/send/zweites"))
    zuweisen(konten[BL], konten[M], aufgabe)
    versand.antworten = [201, 410]
    assert push.offene_pushen() == 1
    assert len(versand.gesendet) == 2 and PushAbo.objects.count() == 1


def test_testnachricht(konten, versand):
    c, geraet = einrichten(konten[M])
    antwort = c.post("/push/test/", HTTP_HX_REQUEST="true")
    assert antwort.status_code == 200 and toast(antwort) == "Testnachricht an 1 Gerät geschickt."
    assert json.loads(geraet.entschluesseln(versand.gesendet[0]["rumpf"]))["kennung"] == "test"
    assert versand.gesendet[0]["dringlichkeit"] == "high"
    ohne = angemeldet(konten[P])
    assert toast(ohne.post("/push/test/", HTTP_HX_REQUEST="true")) == "Kein Gerät mit Push eingerichtet."


def test_deaktivierte_konten_verlieren_push(konten, settings):
    einrichten(konten[M])
    konten[M].person.archiviert_am = timezone.now() - timedelta(days=settings.TEAMPLANER_DEAKTIVIERT_TAGE + 1)
    konten[M].person.save(update_fields=["archiviert_am"])
    aufraeumen()
    konten[M].refresh_from_db()
    assert konten[M].push_einstellungen == {} and not PushAbo.objects.exists()


# ---------- Seite „Benachrichtigungen“ ----------

def test_einstellungsseite_zeigt_push(konten):
    c, _geraet = einrichten(konten[M])
    seite = c.get("/einstellungen/benachrichtigungen/").content.decode()
    assert f'data-schluessel="{push.oeffentlicher_schluessel()}"' in seite
    assert "iPhone · Safari (App)" in seite and "Dieses Gerät" in seite
    assert 'id="push-zuweisung"' in seite and 'id="mail-zuweisung"' in seite
    andere = angemeldet(konten[M]).get("/einstellungen/benachrichtigungen/").content.decode()
    assert "Dieses Gerät" not in andere  # andere Sitzung


def test_push_ereignisse_speichern(konten, settings):
    settings.EMAIL_HOST = ""  # E-Mail lässt sich dann nicht einstellen, Push schon
    c = angemeldet(konten[M])
    url = "/einstellungen/benachrichtigungen/speichern/"
    assert c.post(url, {"art": "kommentar", "an": "1"}).status_code == 400
    assert c.post(url, {"art": "kommentar", "an": "1", "kanal": "push"}).status_code == 204
    assert c.post(url, {"kategorie": "einteilung", "an": "1", "kanal": "push"}).status_code == 204
    assert c.post(url, {"art": "einteilung_neu", "kanal": "push"}).status_code == 204
    assert c.post(url, {"art": "kommentar", "an": "1", "kanal": "sms"}).status_code == 400
    konten[M].refresh_from_db()
    assert konten[M].push_einstellungen == {"kommentar": True, "einteilung_geaendert": True, "einteilung_entfernt": True}
    assert konten[M].mail_einstellungen == {}


def test_seite_meldet_ob_die_sitzung_push_hat(konten):
    c = angemeldet(konten[M])
    assert 'data-push-sitzung="0"' in c.get("/meine-aufgaben/").content.decode()
    einrichten(konten[M])
    c, _geraet = einrichten(konten[M], Geraet("https://fcm.googleapis.com/fcm/send/x"))
    assert 'data-push-sitzung="1"' in c.get("/meine-aufgaben/").content.decode()
    assert "data-push-sitzung" not in angemeldet(None).get("/anmelden/").content.decode()


def test_glocke_traegt_die_zahl_fuer_das_app_symbol(konten, aufgabe):
    zuweisen(konten[BL], konten[M], aufgabe)
    seite = angemeldet(konten[M]).get("/meine-aufgaben/").content.decode()
    assert 'id="ungelesen-zahl" class="mitteilungen__zahl" data-anzahl="1"' in seite


# ---------- Web-App: Service Worker, Seite ohne Netz, Manifest ----------

@pytest.fixture
def gebauter_sw(settings, tmp_path):
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / "sw.js").write_text('const VERSION="__TAGORA_VERSION__";', encoding="utf-8")
    settings.STATICFILES_DIRS = [tmp_path]
    settings.STATIC_ROOT = tmp_path / "leer"
    kern_views._sw_gebaut.cache_clear()
    yield tmp_path
    kern_views._sw_gebaut.cache_clear()


def test_service_worker_fuer_die_ganze_seite(gebauter_sw):
    antwort = angemeldet(None).get("/sw.js")
    assert antwort.status_code == 200
    assert antwort["Content-Type"].startswith("text/javascript")
    assert antwort["Service-Worker-Allowed"] == "/" and antwort["Cache-Control"] == "no-cache"
    inhalt = antwort.content.decode()
    assert "__TAGORA_VERSION__" not in inhalt and len(inhalt.split('"')[1]) == 16
    assert angemeldet(None).post("/sw.js").status_code == 405


def test_service_worker_version_aendert_sich_mit_dem_build(gebauter_sw):
    alt = angemeldet(None).get("/sw.js").content
    (gebauter_sw / "dist" / "sw.js").write_text('const VERSION="__TAGORA_VERSION__";//neu', encoding="utf-8")
    kern_views._sw_gebaut.cache_clear()
    assert angemeldet(None).get("/sw.js").content.split(b'"')[1] != alt.split(b'"')[1]


def test_service_worker_ohne_build(settings, tmp_path):
    settings.STATICFILES_DIRS = [tmp_path]
    settings.STATIC_ROOT = tmp_path / "leer"
    kern_views._sw_gebaut.cache_clear()
    assert angemeldet(None).get("/sw.js").status_code == 404
    kern_views._sw_gebaut.cache_clear()


def test_service_worker_verlaengert_admin_sitzung_nicht(konten, gebauter_sw):
    from kern.middleware import LETZTE_AKTIVITAET

    c = angemeldet(konten[A])
    c.get("/meine-aufgaben/")
    sitzung = c.session
    sitzung[LETZTE_AKTIVITAET] = 1.0
    sitzung.save()
    assert c.get("/sw.js").status_code == 200
    assert c.session[LETZTE_AKTIVITAET] == 1.0


def test_seite_ohne_netz_ohne_daten(konten):
    antwort = angemeldet(konten[M]).get("/offline/")
    inhalt = antwort.content.decode()
    assert antwort.status_code == 200 and "Keine Verbindung zum Server" in inhalt
    assert "<script" not in inhalt and konten[M].email not in inhalt and "/static/" not in inhalt


def test_csp_erlaubt_eigenen_service_worker(konten):
    csp = angemeldet(konten[M]).get("/meine-aufgaben/")["Content-Security-Policy"]
    assert "worker-src 'self'" in csp and "manifest-src 'self'" in csp


def test_manifest_fuer_installierbare_app():
    manifest = json.loads((Path(django_settings.BASE_DIR) / "static" / "manifest.json").read_text())
    assert manifest["display"] == "standalone" and manifest["scope"] == "/" and manifest["id"] == "/"
    assert {s["url"] for s in manifest["shortcuts"]} == {"/meine-aufgaben/", "/teamplaner/", "/posteingang/"}


def test_app_angaben_fuer_ios(konten):
    seite = angemeldet(konten[M]).get("/meine-aufgaben/").content.decode()
    assert 'name="apple-mobile-web-app-capable" content="yes"' in seite
    assert "viewport-fit=cover" in seite


def test_b64url_ohne_auffuellung():
    assert webpush.b64url(b"\xff\xfe") == "__4"
    assert webpush.b64url_lesen("__4") == b"\xff\xfe"
    assert base64.urlsafe_b64decode("__4=") == b"\xff\xfe"


# ---------- Versand über HTTP ----------

@pytest.fixture
def push_dienst(monkeypatch):
    """Kleiner HTTP-Server statt Push-Dienst: Antwortstatus je Pfad, merkt sich die Anfragen."""
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    anfragen = []

    class Dienst(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802 – Name vorgegeben
            laenge = int(self.headers.get("Content-Length", 0))
            anfragen.append({"pfad": self.path, "koepfe": dict(self.headers), "rumpf": self.rfile.read(laenge)})
            if self.path == "/weiter":
                self.send_response(302)
                self.send_header("Location", "/intern")
            else:
                self.send_response(int(self.path.strip("/")))
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Dienst)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}", anfragen
    server.shutdown()


def test_senden_ueber_http(push_dienst):
    basis, anfragen = push_dienst
    antwort = webpush.senden(f"{basis}/201", b"rumpf", "vapid t=x, k=y", ttl=60, dringlichkeit="high", thema="b1")
    assert antwort.ok and antwort.status == 201
    koepfe = anfragen[0]["koepfe"]
    assert anfragen[0]["rumpf"] == b"rumpf"
    assert koepfe["Authorization"] == "vapid t=x, k=y" and koepfe["Content-Encoding"] == "aes128gcm"
    assert koepfe["Ttl"] == "60" and koepfe["Urgency"] == "high" and koepfe["Topic"] == "b1"
    assert webpush.senden(f"{basis}/410", b"", "a").abo_weg
    assert webpush.senden(f"{basis}/503", b"", "a").spaeter
    assert not webpush.senden(f"{basis}/400", b"", "a").spaeter


def test_senden_folgt_keiner_weiterleitung(push_dienst):
    basis, anfragen = push_dienst
    antwort = webpush.senden(f"{basis}/weiter", b"", "a")
    assert antwort.status == 302 and not antwort.ok
    assert [a["pfad"] for a in anfragen] == ["/weiter"]


def test_senden_ohne_verbindung():
    antwort = webpush.senden("http://127.0.0.1:9/", b"", "a", timeout=2)
    assert antwort.status == 0 and antwort.spaeter
