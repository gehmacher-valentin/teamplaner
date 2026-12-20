"""Kommentare mit @-Erwähnung, Anhänge und Benachrichtigungen."""

import uuid
from pathlib import Path

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from kern.models import Konto, Person
from projekte.models import Aufgabe


class Kommentar(models.Model):
    """Text mit Erwähnungs-Platzhaltern ``@[<person_id>]``; der Name wird beim Anzeigen
    eingesetzt, damit er auch nach Umbenennen oder Archivieren stimmt."""

    aufgabe = models.ForeignKey(Aufgabe, on_delete=models.CASCADE, related_name="kommentare")
    autor = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    text = models.TextField(_("Text"))
    erstellt_am = models.DateTimeField(default=timezone.now)
    # Zuletzt von der Autor:in geändert (#145); im Verlauf als „(bearbeitet)“ gekennzeichnet
    bearbeitet_am = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["erstellt_am", "id"]
        verbose_name = _("Kommentar")
        verbose_name_plural = _("Kommentare")

    def __str__(self):
        return f"{self.autor}: {self.text[:40]}"


class Erwaehnung(models.Model):
    kommentar = models.ForeignKey(Kommentar, on_delete=models.CASCADE, related_name="erwaehnungen")
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="erwaehnungen")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["kommentar", "person"], name="erwaehnung_eindeutig"),
        ]

    def __str__(self):
        return f"@{self.person}"


def anhang_pfad(instanz, dateiname):
    # Speichername ohne Benutzereingabe; Originalname steht in ``dateiname``
    endung = Path(dateiname).suffix.lower()[:10]
    return f"anhaenge/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{endung}"


def vorschau_pfad(instanz, dateiname):
    return f"anhaenge/vorschau/{timezone.now():%Y/%m}/{uuid.uuid4().hex}.webp"


class Anhang(models.Model):
    aufgabe = models.ForeignKey(Aufgabe, on_delete=models.CASCADE, related_name="anhaenge")
    datei = models.FileField(upload_to=anhang_pfad, max_length=200)
    dateiname = models.CharField(_("Dateiname"), max_length=255)
    groesse = models.PositiveBigIntegerField(_("Größe"))
    content_type = models.CharField(max_length=120, blank=True)
    hochgeladen_von = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    hochgeladen_am = models.DateTimeField(default=timezone.now)
    # Erste Seite eines PDFs als Bild (zusammenarbeit.pdf_vorschau); leer bei allen anderen Dateien
    vorschau = models.FileField(upload_to=vorschau_pfad, max_length=200, blank=True)

    class Meta:
        ordering = ["hochgeladen_am", "id"]
        verbose_name = _("Anhang")
        verbose_name_plural = _("Anhänge")

    def __str__(self):
        return self.dateiname

    @property
    def ist_bild(self):
        return self.content_type.startswith("image/")

    @property
    def hat_vorschau(self):
        """Bildformate, die jeder Browser direkt anzeigt (HEIC u. ä. nicht)."""
        return self.content_type in {"image/png", "image/jpeg", "image/gif", "image/webp"}


class Benachrichtigungsart(models.TextChoices):
    """Ereignisse für Posteingang und E-Mail; Gruppierung in zusammenarbeit.mail.KATEGORIEN."""

    ZUWEISUNG = "zuweisung", _("Zuweisung")
    AUFGABE_GEAENDERT = "aufgabe_geaendert", _("Aufgabe geändert")
    AUFGABE_ERLEDIGT = "aufgabe_erledigt", _("Aufgabe erledigt")
    PROJEKT_AUFGABE_NEU = "projekt_aufgabe_neu", _("Neue Aufgabe im Projekt")
    ERWAEHNUNG = "erwaehnung", _("Erwähnung")
    # Nicht mehr erzeugt (Erwähnungen von Platzhaltern gehen als ERWAEHNUNG an die eingetragenen Konten);
    # bleibt für bestehende Einträge lesbar
    ERWAEHNUNG_PLATZHALTER = "erwaehnung_platzhalter", _("Erwähnung eines Platzhalters")
    KOMMENTAR = "kommentar", _("Kommentar")
    EINTEILUNG_NEU = "einteilung_neu", _("Eingeteilt")
    EINTEILUNG_GEAENDERT = "einteilung_geaendert", _("Einteilung geändert")
    EINTEILUNG_ENTFERNT = "einteilung_entfernt", _("Einteilung entfernt")
    LIEFERTERMIN = "liefertermin", _("Liefertermin überschritten")


class MailStatus(models.TextChoices):
    KEINE = "", _("keine E-Mail")
    OFFEN = "offen", _("wird verschickt")
    GESENDET = "gesendet", _("verschickt")
    FEHLER = "fehler", _("Fehler")
    # Nur Benachrichtigung.mail_status: vor Ablauf der Wartezeit auf der Webseite gelesen (#139)
    GELESEN = "gelesen", _("nicht nötig, gelesen")


# Für Push und System-Mails: dort gibt es kein „gelesen“
VERSANDSTATUS = [(wert, text) for wert, text in MailStatus.choices if wert != MailStatus.GELESEN]


class Benachrichtigung(models.Model):
    """Wird bei den Ereignissen in Benachrichtigungsart erzeugt (Posteingang).

    Benachrichtigungen eines Platzhalters gehen an die bei ihm eingetragenen Konten
    (``Person.weiterleiten_an``), mit Hinweis auf den Platzhalter im Text. Hat die empfangende Person das Ereignis für E-Mail eingeschaltet, steht
    ``mail_status`` auf „offen“ und der Dienst ``mails_versenden`` verschickt sie, wenn sie nach
    ``TEAMPLANER_MAIL_VERZOEGERUNG_SEKUNDEN`` noch ungelesen ist (sonst „gelesen“), alle dann ungelesenen
    einer Person zusammen in einer Mail.
    Der Text ist bereits in der Sprache der empfangenden Person gespeichert.
    """

    empfaenger = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="benachrichtigungen")
    art = models.CharField(max_length=30, choices=Benachrichtigungsart.choices)
    aufgabe = models.ForeignKey(
        Aufgabe, on_delete=models.CASCADE, null=True, blank=True, related_name="+"
    )
    ausloeser = models.ForeignKey(
        Person, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    text = models.CharField(max_length=500)
    erstellt_am = models.DateTimeField(default=timezone.now)
    gelesen_am = models.DateTimeField(null=True, blank=True)
    mail_status = models.CharField(max_length=10, choices=MailStatus.choices, default=MailStatus.KEINE, blank=True)
    mail_versuche = models.PositiveSmallIntegerField(default=0)
    gesendet_am = models.DateTimeField(null=True, blank=True)
    # Push an die Geräte der empfangenden Person (zusammenarbeit.push), unabhängig von der E-Mail
    push_status = models.CharField(max_length=10, choices=VERSANDSTATUS, default=MailStatus.KEINE, blank=True)
    push_versuche = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-erstellt_am", "-id"]
        verbose_name = _("Benachrichtigung")
        verbose_name_plural = _("Benachrichtigungen")
        indexes = [
            models.Index(fields=["empfaenger", "gelesen_am"]),
            models.Index(fields=["mail_status"]),
            models.Index(fields=["push_status"], name="benachrichtigung_push"),
        ]

    def __str__(self):
        return self.text


class Postausgang(models.Model):
    """System-Mails (Einladung, Passwort-Link, Sicherheitshinweis, Wochenbericht), verschickt vom Dienst
    ``mails_versenden`` – nicht während der Anfrage, damit Antwortzeit und SMTP-Fehler nichts über
    Konten verraten. Nach dem Versand werden Text und HTML geleert (sie enthalten Passwort-Links), nach
    dem Aufgeben auch – außer beim Sicherheitshinweis, der sich erneut verschicken lässt."""

    class Art(models.TextChoices):
        EINLADUNG = "einladung", _("Einladung")
        RESET = "reset", _("Passwort zurücksetzen")
        SICHERHEIT = "sicherheit", _("Sicherheitshinweis")
        EMAIL_WECHSEL = "email_wechsel", _("E-Mail-Adresse bestätigen")
        WOCHENBERICHT = "wochenbericht", _("Wochenbericht")

    art = models.CharField(max_length=20, choices=Art.choices)
    empfaenger = models.EmailField()
    # Das Konto, um das es geht: die Adresse allein kann sich ändern. Leer bei E-Mails aus der Zeit davor
    konto = models.ForeignKey(Konto, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    betreff = models.CharField(max_length=200)
    text = models.TextField(blank=True)
    html = models.TextField(blank=True)
    erstellt_am = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=10, choices=VERSANDSTATUS, default=MailStatus.OFFEN, blank=True)
    versuche = models.PositiveSmallIntegerField(default=0)
    gesendet_am = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["erstellt_am", "id"]
        verbose_name = _("System-Mail")
        verbose_name_plural = _("Postausgang")
        indexes = [models.Index(fields=["status"], name="postausgang_status")]

    def __str__(self):
        return f"{self.get_art_display()} an {self.empfaenger}"


class PushAbo(models.Model):
    """Ein Gerät (genauer: ein Browser oder eine installierte Web-App), das Push-Benachrichtigungen
    erhält. Gehört zur Sitzung, in der es eingerichtet wurde: Nach dem Abmelden oder wenn die Sitzung
    abläuft, geht nichts mehr an das Gerät (zusammenarbeit.push)."""

    konto = models.ForeignKey(Konto, on_delete=models.CASCADE, related_name="push_abos")
    # Adresse beim Push-Dienst des Browsers (Apple, Google, Mozilla, Microsoft)
    endpunkt = models.URLField(max_length=1000, unique=True)
    p256dh = models.CharField(max_length=100)
    auth = models.CharField(max_length=40)
    geraet = models.CharField(_("Gerät"), max_length=80, blank=True)
    sitzung = models.CharField(max_length=40, blank=True, db_index=True)
    erstellt_am = models.DateTimeField(default=timezone.now)
    # Zuletzt von der Seite bestätigt bzw. zuletzt erfolgreich zugestellt
    gesehen_am = models.DateTimeField(default=timezone.now)
    zugestellt_am = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-gesehen_am", "-id"]
        verbose_name = _("Push-Gerät")
        verbose_name_plural = _("Push-Geräte")

    def __str__(self):
        return self.geraet or self.endpunkt[:40]


class PushSchluessel(models.Model):
    """VAPID-Schlüssel dieser Installation (nur ein Eintrag, beim ersten Gebrauch erzeugt). Damit
    weisen sich Push-Nachrichten gegenüber den Push-Diensten aus. Wechselt er, gelten alle Abos nicht
    mehr; deshalb liegt er in der Datenbank und ist in jeder Sicherung enthalten."""

    privat = models.TextField()
    erstellt_am = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = _("Push-Schlüssel")
        verbose_name_plural = _("Push-Schlüssel")

    def __str__(self):
        return f"Push-Schlüssel vom {self.erstellt_am:%d.%m.%Y}"
