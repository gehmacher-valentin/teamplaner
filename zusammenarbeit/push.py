"""Push-Benachrichtigungen an Handy und Browser (Web Push), ohne zentralen Dienst.

* Jede Installation hat ihren eigenen VAPID-Schlüssel (``PushSchluessel``, beim ersten Gebrauch
  erzeugt). Die Nachrichten gehen verschlüsselt über den Push-Dienst des jeweiligen Browsers.
* Ein Gerät meldet sich auf der Seite „Benachrichtigungen“ an (``PushAbo``). Welche Ereignisse als
  Push kommen, stellt jede Person ein (``Konto.push_einstellungen``), unabhängig von der E-Mail.
* Ein Abo gehört zur Sitzung, in der es eingerichtet wurde: nach dem Abmelden oder wenn die Sitzung
  abläuft, bekommt das Gerät nichts mehr. Meldet man sich wieder an, richtet die Seite es selbst neu ein.
* Verschickt wird nicht während der Anfrage, sondern vom Dienst ``mails_versenden`` (alle paar
  Sekunden), wie die E-Mails.
* Die Nachricht enthält nur den Text der Benachrichtigung (wie im Posteingang) und den Link, keine
  Kommentartexte oder Anhänge.
* Verschickt wird nur an die Push-Dienste der bekannten Browser (``ERLAUBTE_DIENSTE``), damit sich
  über ein Abo keine beliebigen Adressen aufrufen lassen.
"""

import json
import logging
from datetime import timedelta
from email.utils import parseaddr
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.sessions.models import Session
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone, translation

from kern.models import Systemeinstellungen

from . import webpush
from .models import Benachrichtigung, Benachrichtigungsart, MailStatus, PushAbo, PushSchluessel

log = logging.getLogger(__name__)
A = Benachrichtigungsart

# Push-Dienste von Safari/iOS, Chrome/Android, Firefox und Edge (Endungen des Hostnamens)
ERLAUBTE_DIENSTE = ("push.apple.com", "fcm.googleapis.com", "push.services.mozilla.com", "notify.windows.com")
# Beim ersten Gerät eingeschaltet, solange noch nichts eingestellt ist
STANDARD_ARTEN = [A.ZUWEISUNG, A.ERWAEHNUNG, A.EINTEILUNG_NEU, A.EINTEILUNG_GEAENDERT, A.EINTEILUNG_ENTFERNT]
MAX_VERSUCHE = 5
# So lange halten die Push-Dienste eine Nachricht für ein ausgeschaltetes Gerät bereit; was der Dienst
# in dieser Zeit nicht verschicken konnte (z. B. weil er nicht lief), geht nicht mehr raus
GUELTIG = timedelta(hours=24)
GUELTIG_SEKUNDEN = int(GUELTIG.total_seconds())


def dienste():
    return ERLAUBTE_DIENSTE + tuple(settings.TEAMPLANER_PUSH_DIENSTE)


def endpunkt_erlaubt(url):
    try:
        teile = urlsplit(url)
        port = teile.port
    except ValueError:
        return False
    host = (teile.hostname or "").lower()
    if teile.scheme != "https" or teile.username or teile.password or port not in (None, 443):
        return False
    return any(host == d or host.endswith("." + d) for d in dienste())


# ---------- Schlüssel ----------

_geladen = {}


def _privat():
    eintrag = PushSchluessel.objects.filter(pk=1).first()
    if eintrag is None:
        try:
            with transaction.atomic():
                eintrag = PushSchluessel.objects.create(pk=1, privat=webpush.schluessel_erzeugen())
            log.info("Push-Schlüssel (VAPID) erzeugt.")
        except IntegrityError:  # gleichzeitig angelegt (Webserver und Dienst)
            eintrag = PushSchluessel.objects.get(pk=1)
    if eintrag.privat not in _geladen:
        _geladen.clear()
        _geladen[eintrag.privat] = webpush.schluessel_laden(eintrag.privat)
    return _geladen[eintrag.privat]


def oeffentlicher_schluessel():
    """Für ``applicationServerKey`` beim Einrichten im Browser."""
    return webpush.oeffentlich(_privat())


def kontakt():
    """Kontakt für die Push-Dienste (VAPID „sub“): bei Problemen melden sie sich dort. Eine
    https-Adresse oder mailto; Apple nimmt nichts anderes an."""
    if settings.TEAMPLANER_PUSH_KONTAKT:
        return settings.TEAMPLANER_PUSH_KONTAKT
    if settings.TEAMPLANER_ADRESSE.startswith("https://"):
        return settings.TEAMPLANER_ADRESSE.rstrip("/")
    return "mailto:" + (parseaddr(settings.DEFAULT_FROM_EMAIL)[1] or "teamplaner@localhost")


# ---------- Einstellungen und Abos ----------

def push_erwuenscht(konto, art):
    return bool((konto.push_einstellungen or {}).get(str(art)))


def geraetename(user_agent, app=False):
    """Kurzer Name für die Geräteliste, z. B. „iPhone · Safari (App)“. Nur zur Orientierung."""
    ua = user_agent or ""
    if "iPhone" in ua:
        system = "iPhone"
    elif "iPad" in ua:
        system = "iPad"
    elif "Android" in ua:
        system = "Android"
    elif "Macintosh" in ua or "Mac OS X" in ua:
        system = "Mac"
    elif "Windows" in ua:
        system = "Windows"
    elif "Linux" in ua or "X11" in ua:
        system = "Linux"
    else:
        system = ""
    if "Edg/" in ua:
        browser = "Edge"
    elif "Firefox/" in ua or "FxiOS" in ua:
        browser = "Firefox"
    elif "Chrome/" in ua or "CriOS" in ua:
        browser = "Chrome"
    elif "Safari/" in ua:
        browser = "Safari"
    else:
        browser = ""
    name = " · ".join(t for t in (system, browser) if t) or "Browser"
    return (f"{name} (App)" if app else name)[:80]


class UngueltigesAbo(ValueError):
    pass


def abo_speichern(konto, sitzung, daten, user_agent="", app=False):
    """Abo aus dem Browser (``PushSubscription.toJSON()``) für das Konto speichern. Dieselbe Adresse
    gehört danach diesem Konto und dieser Sitzung, auch wenn sich vorher jemand anderes am Gerät
    angemeldet hatte. Beim ersten Gerät, solange nichts eingestellt ist, gelten die Standardereignisse."""
    if not isinstance(daten, dict) or not isinstance(daten.get("keys"), dict):
        raise UngueltigesAbo("Abo fehlt")
    endpunkt = daten.get("endpoint")
    p256dh, auth = daten["keys"].get("p256dh"), daten["keys"].get("auth")
    if not all(isinstance(w, str) for w in (endpunkt, p256dh, auth)):
        raise UngueltigesAbo("Abo unvollständig")
    if len(endpunkt) > 1000 or not endpunkt_erlaubt(endpunkt):
        raise UngueltigesAbo("Push-Dienst nicht erlaubt")
    try:
        webpush.oeffentlicher_schluessel_pruefen(p256dh, auth)
    except Exception as fehler:  # noqa: BLE001 – jede Art von kaputtem Schlüssel
        raise UngueltigesAbo("Schlüssel ungültig") from fehler
    with transaction.atomic():
        erstes = not konto.push_abos.exists()
        abo, _neu = PushAbo.objects.update_or_create(endpunkt=endpunkt, defaults={
            "konto": konto, "p256dh": p256dh.strip(), "auth": auth.strip(), "sitzung": sitzung or "",
            "geraet": geraetename(user_agent, app), "gesehen_am": timezone.now(),
        })
        if erstes and not konto.push_einstellungen:
            konto.push_einstellungen = {str(a): True for a in STANDARD_ARTEN}
            konto.save(update_fields=["push_einstellungen"])
    return abo


def lebende_sitzungen(schluessel):
    return set(Session.objects.filter(session_key__in=set(schluessel), expire_date__gt=timezone.now())
               .values_list("session_key", flat=True))


def aktive_abos(konto):
    """Abos des Kontos, deren Sitzung noch läuft."""
    abos = list(konto.push_abos.exclude(sitzung=""))
    lebend = lebende_sitzungen(a.sitzung for a in abos)
    return [a for a in abos if a.sitzung in lebend]


def geraete(konto, sitzung):
    """Geräteliste der Seite „Benachrichtigungen“: ``aktiv`` (Sitzung läuft) und ``diese_sitzung``."""
    abos = list(konto.push_abos.all())
    lebend = lebende_sitzungen(a.sitzung for a in abos if a.sitzung)
    for abo in abos:
        abo.aktiv = abo.sitzung in lebend
        abo.diese_sitzung = bool(sitzung) and abo.sitzung == sitzung
    return abos


def sitzung_beendet(sitzung):
    """Beim Abmelden: Das Gerät bekommt nichts mehr, bis man sich dort wieder anmeldet."""
    if sitzung:
        PushAbo.objects.filter(sitzung=sitzung).delete()


def verwaiste_entfernen():
    """Abos ohne laufende Sitzung löschen (täglich, verwaltung.aufraeumen). Meldet man sich am Gerät
    wieder an, richtet die Seite das Abo neu ein."""
    abos = list(PushAbo.objects.values_list("pk", "sitzung"))
    lebend = lebende_sitzungen(s for _pk, s in abos if s)
    weg = [pk for pk, s in abos if s not in lebend]
    PushAbo.objects.filter(pk__in=weg).delete()
    return len(weg)


# ---------- Nachrichten ----------

def _ziel(b):
    if b.aufgabe_id:
        return b.aufgabe.get_absolute_url()
    if b.art == A.LIEFERTERMIN:
        return reverse("bestellungen")
    return reverse("posteingang")


def _ungelesen(person):
    return Benachrichtigung.objects.filter(empfaenger=person, gelesen_am__isnull=True).count()


def nachricht(titel, text, url, *, kennung="", ungelesen=None):
    """Inhalt einer Push-Nachricht, wie ihn der Service Worker (frontend/src/sw/sw.ts) anzeigt."""
    daten = {"titel": titel, "text": text[:500], "url": url, "kennung": kennung}
    if ungelesen is not None:
        daten["ungelesen"] = ungelesen
    return json.dumps(daten, ensure_ascii=False).encode("utf-8")


def _titel():
    org = Systemeinstellungen.laden().organisation
    return f"{settings.MARKE} · {org}" if org else settings.MARKE


def an_abo(abo, inhalt, *, ttl=GUELTIG_SEKUNDEN, dringlichkeit="normal"):
    """Eine Nachricht an ein Gerät; gibt ``webpush.Antwort`` zurück. Abgelaufene Abos werden gelöscht."""
    if not endpunkt_erlaubt(abo.endpunkt):  # z. B. nach Änderung von TEAMPLANER_PUSH_DIENSTE
        abo.delete()
        return webpush.Antwort(410, "Push-Dienst nicht mehr erlaubt")
    try:
        rumpf = webpush.verschluesseln(inhalt, abo.p256dh, abo.auth)
    except ValueError as fehler:
        return webpush.Antwort(400, str(fehler))
    antwort = webpush.senden(abo.endpunkt, rumpf, webpush.vapid_kopf(_privat(), abo.endpunkt, kontakt()),
                             ttl=ttl, dringlichkeit=dringlichkeit)
    if antwort.ok:
        PushAbo.objects.filter(pk=abo.pk).update(zugestellt_am=timezone.now())
    elif antwort.abo_weg:
        abo.delete()
    return antwort


def testnachricht_senden(konto):
    """Testnachricht an alle aktiven Geräte des Kontos (Knopf auf der Seite „Benachrichtigungen“).
    Gibt (zugestellt, Geräte) zurück."""
    abos = aktive_abos(konto)
    with translation.override(konto.sprache):
        inhalt = nachricht(_titel(), translation.gettext("Push-Benachrichtigungen funktionieren."),
                           reverse("einst_benachrichtigungen"), kennung="test")
    zugestellt = 0
    for abo in abos:
        antwort = an_abo(abo, inhalt, ttl=600, dringlichkeit="high")
        if antwort.ok:
            zugestellt += 1
        else:
            _protokoll_fehler("test", konto, "Testnachricht", abo, antwort)
    return zugestellt, len(abos)


def _protokoll_fehler(art, konto, eintrag, abo, antwort):
    log.warning("Push fehlgeschlagen: %s an Konto %s (%s, %s): HTTP %s %s",
                art, konto.pk, eintrag, urlsplit(abo.endpunkt).hostname, antwort.status or "-", antwort.grund)


def offene_pushen(limit=100):
    """Verschickt offene Push-Benachrichtigungen an alle aktiven Geräte der empfangenden Person;
    gibt die Zahl der verschickten Benachrichtigungen zurück. Eine Protokollzeile je Benachrichtigung.

    Je Benachrichtigung eine eigene Transaktion: Die Sperre (gegen doppelten Versand, falls zwei
    Versandläufe gleichzeitig laufen) gilt nur für die eine Zeile, solange deren Push-Dienste antworten.
    Was vorübergehend scheitert, kommt erst im nächsten Lauf wieder dran."""
    grenze = timezone.now() - GUELTIG
    Benachrichtigung.objects.filter(push_status=MailStatus.OFFEN, erstellt_am__lt=grenze).update(
        push_status=MailStatus.KEINE)
    gesendet, bearbeitet, titel = 0, [], None
    for _ in range(limit):
        with transaction.atomic():
            b = (Benachrichtigung.objects.select_for_update(skip_locked=True, of=("self",))
                 .filter(push_status=MailStatus.OFFEN).exclude(pk__in=bearbeitet)
                 .select_related("empfaenger__konto", "aufgabe")
                 .order_by("erstellt_am", "id").first())
            if b is None:
                break
            bearbeitet.append(b.pk)
            titel = titel or _titel()
            gesendet += _pushen(b, titel)
    return gesendet


def _pushen(b, titel):
    person = b.empfaenger
    konto = getattr(person, "konto", None) if not person.archiviert else None
    abos = aktive_abos(konto) if konto is not None else []
    if not abos:
        b.push_status = MailStatus.KEINE
        b.save(update_fields=["push_status"])
        return 0
    inhalt = nachricht(titel, b.text, _ziel(b), kennung=f"b{b.pk}", ungelesen=_ungelesen(person))
    zugestellt, spaeter = 0, False
    for abo in abos:
        antwort = an_abo(abo, inhalt)
        if antwort.ok:
            zugestellt += 1
        elif not antwort.abo_weg:
            spaeter = spaeter or antwort.spaeter
            _protokoll_fehler(b.art, konto, f"Benachrichtigung {b.pk}", abo, antwort)
    if zugestellt:
        b.push_status = MailStatus.GESENDET
        log.info("Push verschickt: %s an Konto %s (Benachrichtigung %s, %s von %s Geräten)",
                 b.art, konto.pk, b.pk, zugestellt, len(abos))
    elif spaeter:
        b.push_versuche += 1
        b.push_status = MailStatus.FEHLER if b.push_versuche >= MAX_VERSUCHE else MailStatus.OFFEN
    else:  # alle Abos abgelaufen oder vom Push-Dienst abgelehnt
        b.push_status = MailStatus.FEHLER if any(True for _ in aktive_abos(konto)) else MailStatus.KEINE
    b.save(update_fields=["push_status", "push_versuche"])
    return 1 if zugestellt else 0
