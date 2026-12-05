"""Web Push ohne fremden Dienst: Verschlüsselung (RFC 8291, aes128gcm) und VAPID (RFC 8292).

Nur das Protokoll, keine Datenbank: ``verschluesseln`` erzeugt den Rumpf, ``vapid_kopf`` die
Anmeldung beim Push-Dienst, ``senden`` schickt beides ab. Gebaut auf ``cryptography``, damit keine
HTTP-Bibliotheken (aiohttp, requests) dazukommen; verschickt wird mit urllib, das die üblichen
Proxy-Variablen (``HTTPS_PROXY``) beachtet.

Die Push-Dienste der Browser (Apple, Google, Mozilla, Microsoft) sehen nur den verschlüsselten
Rumpf; den Schlüssel dazu kennt nur das Gerät.
"""

import base64
import hashlib
import hmac
import json
import os
import struct
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# Ein einziger Datensatz: die Nachricht muss in 4096 Bytes passen (RFC 8291, Abschnitt 4)
DATENSATZ = 4096
# Kopf: Salt (16), Datensatzgröße (4), Länge der Schlüssel-ID (1), Schlüssel-ID (65)
KOPF = 16 + 4 + 1 + 65
# 16 Bytes Authentifizierung und 1 Byte Trenner (0x02) gehören in den Datensatz
MAX_NACHRICHT = DATENSATZ - KOPF - 16 - 1
# Höchstens 24 Stunden (RFC 8292); weniger, damit eine abweichende Uhr nicht stört
VAPID_GUELTIG_SEKUNDEN = 12 * 3600


def b64url(daten):
    return base64.urlsafe_b64encode(daten).rstrip(b"=").decode("ascii")


def b64url_lesen(text):
    text = text.strip()
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _hkdf(salt, ikm, info, laenge):
    """HKDF mit SHA-256 (RFC 5869) für eine Ausgabe bis 32 Bytes: ein Schritt Expand genügt."""
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    return hmac.new(prk, info + b"\x01", hashlib.sha256).digest()[:laenge]


def _punkt(schluessel):
    return schluessel.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def oeffentlicher_schluessel_pruefen(p256dh, auth):
    """Schlüssel eines Abos aus dem Browser prüfen; gibt (Punkt, Geheimnis) als Bytes zurück oder
    wirft ValueError. Punkt: 65 Bytes auf P-256, Geheimnis: 16 Bytes."""
    punkt, geheimnis = b64url_lesen(p256dh), b64url_lesen(auth)
    if len(punkt) != 65 or len(geheimnis) != 16:
        raise ValueError("falsche Schlüssellänge")
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), punkt)  # liegt der Punkt auf der Kurve?
    return punkt, geheimnis


def verschluesseln(nachricht, p256dh, auth, *, _privat=None, _salt=None):
    """Nachricht (Bytes) für ein Abo verschlüsseln (RFC 8291). ``_privat`` und ``_salt`` nur für die
    Prüfung gegen das Beispiel aus dem RFC; sonst je Nachricht neu und zufällig."""
    if len(nachricht) > MAX_NACHRICHT:
        raise ValueError(f"Nachricht zu lang ({len(nachricht)} Bytes, höchstens {MAX_NACHRICHT})")
    ua_punkt, auth_geheimnis = oeffentlicher_schluessel_pruefen(p256dh, auth)
    ua_schluessel = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_punkt)
    as_privat = _privat or ec.generate_private_key(ec.SECP256R1())
    as_punkt = _punkt(as_privat.public_key())
    salt = _salt or os.urandom(16)

    ecdh = as_privat.exchange(ec.ECDH(), ua_schluessel)
    ikm = _hkdf(auth_geheimnis, ecdh, b"WebPush: info\x00" + ua_punkt + as_punkt, 32)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    chiffrat = AESGCM(cek).encrypt(nonce, nachricht + b"\x02", None)
    return salt + struct.pack("!IB", DATENSATZ, len(as_punkt)) + as_punkt + chiffrat


# ---------- VAPID ----------

def schluessel_erzeugen():
    """Neues VAPID-Schlüsselpaar; gibt den privaten Schlüssel als PEM (Text) zurück."""
    privat = ec.generate_private_key(ec.SECP256R1())
    return privat.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()).decode("ascii")


def schluessel_laden(pem):
    privat = serialization.load_pem_private_key(pem.encode("ascii"), password=None)
    if not isinstance(privat, ec.EllipticCurvePrivateKey) or privat.curve.name != "secp256r1":
        raise ValueError("VAPID braucht einen Schlüssel auf P-256")
    return privat


def oeffentlich(privat):
    """Öffentlicher Schlüssel für ``applicationServerKey`` im Browser (Base64url, 65 Bytes)."""
    return b64url(_punkt(privat.public_key()))


def vapid_kopf(privat, endpunkt, kontakt, *, jetzt=None):
    """Authorization-Kopf für einen Push-Dienst: signiertes JWT (ES256) für dessen Herkunft."""
    teile = urlsplit(endpunkt)
    kopf = {"typ": "JWT", "alg": "ES256"}
    angaben = {"aud": f"{teile.scheme}://{teile.netloc}",
               "exp": int(jetzt if jetzt is not None else time.time()) + VAPID_GUELTIG_SEKUNDEN,
               "sub": kontakt}
    unsigniert = ".".join(b64url(json.dumps(t, separators=(",", ":")).encode()) for t in (kopf, angaben))
    r, s = decode_dss_signature(privat.sign(unsigniert.encode("ascii"), ec.ECDSA(hashes.SHA256())))
    signatur = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    return f"vapid t={unsigniert}.{b64url(signatur)}, k={oeffentlich(privat)}"


# ---------- Versand ----------

@dataclass
class Antwort:
    status: int  # 0: keine Antwort (Netzwerk, Zeitüberschreitung)
    grund: str = ""

    @property
    def ok(self):
        return 200 <= self.status < 300

    @property
    def abo_weg(self):
        """Abo gibt es nicht mehr (abgemeldet, App gelöscht): Eintrag löschen."""
        return self.status in (404, 410)

    @property
    def spaeter(self):
        """Vorübergehend: später noch einmal versuchen."""
        return self.status == 0 or self.status == 429 or self.status >= 500


class _OhneWeiterleitung(urllib.request.HTTPRedirectHandler):
    """Push-Dienste leiten nicht weiter; eine Weiterleitung könnte auf interne Adressen zeigen."""

    def redirect_request(self, *args, **kwargs):
        return None


_oeffner = urllib.request.build_opener(_OhneWeiterleitung)


def senden(endpunkt, rumpf, autorisierung, *, ttl=24 * 3600, dringlichkeit="normal", thema=None, timeout=8):
    """Verschlüsselten Rumpf an den Push-Dienst schicken. Wirft nicht, sondern gibt ``Antwort`` zurück."""
    koepfe = {
        "Authorization": autorisierung,
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": str(int(ttl)),
        "Urgency": dringlichkeit,
    }
    if thema:
        koepfe["Topic"] = thema
    anfrage = urllib.request.Request(endpunkt, data=rumpf, headers=koepfe, method="POST")
    try:
        with _oeffner.open(anfrage, timeout=timeout) as antwort:
            return Antwort(antwort.status)
    except urllib.error.HTTPError as fehler:
        try:
            text = fehler.read(300).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001 – nur für das Protokoll
            text = ""
        return Antwort(fehler.code, " ".join(f"{fehler.reason} {text}".split())[:300])
    except (urllib.error.URLError, OSError, ValueError) as fehler:
        grund = getattr(fehler, "reason", fehler)
        return Antwort(0, " ".join(f"{type(fehler).__name__}: {grund}".split())[:300])
