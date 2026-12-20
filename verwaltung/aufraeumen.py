"""Lösch- und Aufbewahrungsfristen – läuft täglich im Dienst ``mails_versenden``.

* Allgemein nach TEAMPLANER_AUFBEWAHRUNG_TAGE (365): Änderungsprotokoll (frühestens nach einem Jahr,
  das erzwingt der Datenbank-Trigger), Anmeldeprotokoll mit IP-Adressen (django-axes),
  Benachrichtigungen und Postausgang.
* Deaktivierte Personen nach TEAMPLANER_DEAKTIVIERT_TAGE (90): E-Mail, Passwort, Zwei-Faktor,
  E-Mail- und Push-Einstellungen mit den Push-Geräten, Foto, persönliche Notizen und Freigaben werden entfernt, aus Admins wird
  „Lesend“. Der Name bleibt – in
  alten Einteilungen, Aufgaben und Kommentaren; Kommentare und Anhänge werden nie gelöscht.
  Archivierte Platzhalter verlieren ihre Notiz.
* Push-Geräte, deren Sitzung abgelaufen ist (zusammenarbeit.push).
"""

from datetime import timedelta

from axes.models import AccessAttempt, AccessFailureLog, AccessLog
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from kern import fotos, zwei_faktor
from kern.models import (
    ENTFERNT_DOMAIN,
    EmailWechsel,
    Konto,
    Person,
    Protokolleintrag,
    Resetanfrage,
    Rolle,
)
from kern.protokoll import protokollieren
from notizen.models import Notiz, Ordner
from notizen.rechte import verwaiste_ordner
from projekte.models import ToDo
from zusammenarbeit import push
from zusammenarbeit.models import Benachrichtigung, Postausgang

PROTOKOLL_MINDESTENS_TAGE = 365  # wie im Trigger kern_protokoll_nur_einfuegen


def aufraeumen(jetzt=None):
    """Gibt {Bereich: Anzahl gelöschter bzw. bereinigter Einträge} zurück."""
    jetzt = jetzt or timezone.now()
    grenze = jetzt - timedelta(days=settings.TEAMPLANER_AUFBEWAHRUNG_TAGE)
    protokoll_grenze = min(grenze, jetzt - timedelta(days=PROTOKOLL_MINDESTENS_TAGE))
    anmeldungen = sum(modell.objects.filter(attempt_time__lt=grenze).delete()[0]
                      for modell in (AccessLog, AccessFailureLog, AccessAttempt))
    Resetanfrage.objects.filter(zeitpunkt__lt=jetzt - timedelta(days=1)).delete()
    EmailWechsel.objects.filter(
        angefordert_am__lt=jetzt - timedelta(hours=settings.TEAMPLANER_RESET_GUELTIG_STUNDEN)).delete()
    return {
        "protokoll": Protokolleintrag.objects.filter(zeitpunkt__lt=protokoll_grenze).delete()[0],
        "anmeldeprotokoll": anmeldungen,
        "benachrichtigungen": Benachrichtigung.objects.filter(erstellt_am__lt=grenze).delete()[0],
        "postausgang": Postausgang.objects.filter(erstellt_am__lt=grenze).delete()[0],
        "deaktivierte_konten": deaktivierte_bereinigen(jetzt),
        "platzhalter_notizen": (Person.objects.platzhalter()
                                .filter(archiviert_am__lt=jetzt - timedelta(days=settings.TEAMPLANER_DEAKTIVIERT_TAGE))
                                .exclude(notiz="").update(notiz="")),
        "push_geraete": push.verwaiste_entfernen(),
        # Abgehakte To-dos nach der Frist; wieder geöffnete beginnen beim nächsten Abhaken von vorn (#147)
        "todos": ToDo.objects.filter(
            erledigt_am__lt=jetzt - timedelta(days=settings.TEAMPLANER_TODO_AUFBEWAHRUNG_TAGE)).delete()[0],
    }


def deaktivierte_bereinigen(jetzt):
    grenze = jetzt - timedelta(days=settings.TEAMPLANER_DEAKTIVIERT_TAGE)
    konten = Konto.objects.select_related("person").filter(person__archiviert_am__lt=grenze,
                                                          daten_entfernt_am__isnull=True)
    anzahl = 0
    for konto in konten:
        person = konto.person
        with transaction.atomic():
            Notiz.objects.filter(besitzer=person).delete()  # Dateien der Anhänge: zusammenarbeit.anhaenge
            ToDo.objects.filter(besitzer=person).delete()  # persönliche To-do-Liste (#147)
            ordner_ids = list(konto.notizordner.values_list("pk", flat=True))
            konto.notizordner.clear()
            konto.ansicht_freigaben.all().delete()
            konto.gantt_freigaben.all().delete()
            fotos.entfernen(person)
            zwei_faktor.zuruecksetzen(konto)
            konto.email = f"entfernt-{konto.pk}{ENTFERNT_DOMAIN}"
            konto.set_unusable_password()
            konto.mail_einstellungen = {}
            konto.push_einstellungen = {}
            konto.push_abos.all().delete()
            konto.daten_entfernt_am = jetzt
            war_admin = konto.rolle == Rolle.ADMIN
            if war_admin:
                # Sonst könnte danach niemand mehr die Adresse eintragen. Ohne Schutzfrist: es gibt nichts zu übernehmen
                konto.rolle, konto.admin_bis = Rolle.LESEND, None
            konto.save(update_fields=["email", "password", "mail_einstellungen", "push_einstellungen", "daten_entfernt_am",
                                      "rolle", "admin_bis"])
            protokollieren(None, "konto", konto.pk, "daten_entfernt", {"person": person})
            # Ordner, die danach niemand mehr verwalten kann: nachvollziehbar, seit wann und wodurch (#141).
            # Hinweis und Liste für Admins: Einstellungen > Notizordner
            for ordner in verwaiste_ordner(Ordner.objects.filter(pk__in=ordner_ids)):
                protokollieren(None, "notizordner", ordner.pk, "verwaist", {"name": ordner.name, "person": person})
            if war_admin:
                protokollieren(None, "konto", konto.pk, "geaendert",
                               {"person": person, "rolle": [Rolle.ADMIN, Rolle.LESEND]})
        anzahl += 1
    return anzahl
