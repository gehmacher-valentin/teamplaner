"""Projekte, Tags, Abschnitte, Status, Aufgaben und Unteraufgaben."""

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Count, F, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce, Lower
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from kern.models import Bereich, Gewerk, Konto, Person, Raum


class Projektfarbe(models.TextChoices):
    """Feste Palette statt freier Farbwerte, damit Kontraste stimmen."""

    BERNSTEIN = "bernstein", _("Bernstein")
    BLAU = "blau", _("Blau")
    GRUEN = "gruen", _("Grün")
    VIOLETT = "violett", _("Violett")
    ROT = "rot", _("Rot")
    PETROL = "petrol", _("Petrol")
    OLIV = "oliv", _("Oliv")
    GRAU = "grau", _("Grau")


PRIORITAETEN = [(i, str(i)) for i in range(1, 11)]


class Tag(models.Model):
    name = models.CharField(_("Name"), max_length=60)

    class Meta:
        ordering = [Lower("name")]
        verbose_name = _("Tag")
        verbose_name_plural = _("Tags")
        constraints = [models.UniqueConstraint(Lower("name"), name="tag_name_eindeutig_ci")]

    def __str__(self):
        return self.name


def _mitglied_bedingung(person_id, bereich_id):
    """Projektleitung, eigene Mitgliedschaft oder Mitgliedschaft über den Bereich."""
    return Q(projektleitung_id=person_id) | Q(mitglieder=person_id) | Q(mitglieder_bereiche=bereich_id)


class ProjektQuerySet(models.QuerySet):
    def aktiv(self):
        return self.filter(archiviert_am__isnull=True)

    def mit_mitglied(self, person):
        """Projekte, in denen ``person`` Mitglied ist (wie ``kern.rechte.ist_projektmitglied``): als
        Projektleitung, selbst oder über ihren Bereich. Ohne Doppelte und ohne ``distinct()``."""
        return self.filter(pk__in=Projekt.objects.filter(_mitglied_bedingung(person.pk, person.bereich_id)).values("pk"))

    def mit_mitgliederzahl(self):
        """``anzahl_mitglieder``: eigene Mitglieder und aktive Personen der Mitglieds-Bereiche, jede Person einmal."""
        personen = (Person.objects.filter(Q(projekte=OuterRef("pk"))
                                          | Q(bereich__mitglied_in_projekten=OuterRef("pk"), archiviert_am__isnull=True))
                    .order_by().values(gruppe=Value(1)).annotate(n=Count("pk", distinct=True)).values("n"))
        return self.annotate(anzahl_mitglieder=Coalesce(Subquery(personen), 0))


class Projekt(models.Model):
    """Gehört keinem Bereich, sondern trägt Tags. Mitglieder sind Personen (``mitglieder``) und ganze
    Bereiche (``mitglieder_bereiche``); dazu zählt die Projektleitung (kern.rechte.ist_projektmitglied)."""

    name = models.CharField(_("Name"), max_length=150)
    farbe = models.CharField(
        _("Farbe"), max_length=20, choices=Projektfarbe.choices, default=Projektfarbe.BLAU
    )
    beschreibung = models.TextField(_("Beschreibung"), blank=True)
    projektleitung = models.ForeignKey(
        Person, on_delete=models.PROTECT, null=True, blank=True,
        related_name="geleitete_projekte", verbose_name=_("Projektleitung"),
    )
    mitglieder = models.ManyToManyField(
        Person, blank=True, related_name="projekte", verbose_name=_("Mitglieder")
    )
    # Ganze Bereiche als Mitglieder: gilt für alle, die gerade im Bereich sind (dynamisch über person.bereich)
    mitglieder_bereiche = models.ManyToManyField(
        Bereich, blank=True, related_name="mitglied_in_projekten", verbose_name=_("Bereiche als Mitglieder")
    )
    # Verantwortliche von Aufgaben und die Projektleitung beim Zuweisen in ``mitglieder`` aufnehmen
    # (projekte.dienste.als_mitglied_aufnehmen); nur hinzufügen, nie entfernen
    verantwortliche_als_mitglieder = models.BooleanField(
        _("Verantwortliche automatisch als Mitglieder aufnehmen"), default=True,
    )
    tags = models.ManyToManyField(Tag, blank=True, related_name="projekte", verbose_name=_("Tags"))
    # 1 = höchste Priorität; Projekte ohne Priorität stehen hinten
    prioritaet = models.PositiveSmallIntegerField(_("Priorität"), choices=PRIORITAETEN, null=True, blank=True)
    archiviert_am = models.DateTimeField(_("archiviert am"), null=True, blank=True)
    # Geplanter Zeitraum für das Gantt-Diagramm
    beginn = models.DateField(_("Beginn"), null=True, blank=True)
    ende = models.DateField(_("Ende"), null=True, blank=True)
    erstellt_von = models.ForeignKey(
        Person, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    erstellt_am = models.DateTimeField(auto_now_add=True)

    objects = ProjektQuerySet.as_manager()

    class Meta:
        ordering = [F("prioritaet").asc(nulls_last=True), Lower("name")]
        verbose_name = _("Projekt")
        verbose_name_plural = _("Projekte")

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("projekt", args=[self.pk])

    @property
    def archiviert(self):
        return self.archiviert_am is not None

    def hat_mitglied(self, person_id, bereich_id):
        """Projektleitung, Mitglied oder über den Bereich Mitglied (eine Abfrage)."""
        if self.projektleitung_id == person_id:
            return True
        return Projekt.objects.filter(_mitglied_bedingung(person_id, bereich_id), pk=self.pk).exists()

    def alle_mitglieder(self):
        """Mitglieder selbst und aktive Personen der Mitglieds-Bereiche (ohne die Projektleitung)."""
        return Person.objects.filter(pk__in=Person.objects.filter(
            Q(projekte=self) | Q(bereich__mitglied_in_projekten=self, archiviert_am__isnull=True)).values("pk"))


class Abschnitt(models.Model):
    projekt = models.ForeignKey(Projekt, on_delete=models.CASCADE, related_name="abschnitte")
    name = models.CharField(_("Name"), max_length=120)
    sortierung = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sortierung", "id"]
        verbose_name = _("Abschnitt")
        verbose_name_plural = _("Abschnitte")

    def __str__(self):
        return self.name


class Statusfarbe(models.TextChoices):
    GRAU = "grau", _("Grau")
    BLAU = "blau", _("Blau")
    GELB = "gelb", _("Gelb")
    ORANGE = "orange", _("Orange")
    GRUEN = "gruen", _("Grün")


class Status(models.Model):
    """Systemweit konfigurierbar."""

    name = models.CharField(_("Name"), max_length=60, unique=True)
    sortierung = models.PositiveIntegerField(_("Sortierung"), default=0)
    ist_erledigt = models.BooleanField(_("gilt als erledigt"), default=False)
    farbe = models.CharField(
        _("Farbe"), max_length=20, choices=Statusfarbe.choices, default=Statusfarbe.GRAU
    )

    class Meta:
        ordering = ["sortierung", "id"]
        verbose_name = _("Status")
        verbose_name_plural = _("Status")

    def __str__(self):
        return self.name

    @classmethod
    def standard_offen(cls):
        return cls.objects.filter(ist_erledigt=False).first()

    @classmethod
    def standard_erledigt(cls):
        return cls.objects.filter(ist_erledigt=True).first()


# Unteraufgaben gibt es bis zu drei Ebenen unter der Hauptaufgabe
UNTERAUFGABEN_EBENEN = 3


class Aufgabe(models.Model):
    """Aufgabe oder – mit ``eltern`` – Unteraufgabe (bis zu UNTERAUFGABEN_EBENEN tief).

    Unteraufgaben sind vollwertige Aufgaben (Detailseite, Termine, Kommentare, Einteilungen …)
    und liegen immer im Projekt und Abschnitt ihrer Hauptaufgabe. Aufgaben ohne Abschnitt stehen
    in der Projektliste oben (neue Projekte haben keine Abschnitte).
    """

    projekt = models.ForeignKey(Projekt, on_delete=models.CASCADE, related_name="aufgaben")
    abschnitt = models.ForeignKey(Abschnitt, on_delete=models.PROTECT, null=True, blank=True,
                                  related_name="aufgaben", verbose_name=_("Abschnitt"))
    eltern = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="unteraufgaben",
        verbose_name=_("Hauptaufgabe"),
    )
    titel = models.CharField(_("Titel"), max_length=300)
    beschreibung = models.TextField(_("Beschreibung"), blank=True)  # bereinigtes HTML
    verantwortlich = models.ForeignKey(
        Person, on_delete=models.PROTECT, null=True, blank=True,
        related_name="verantwortete_aufgaben", verbose_name=_("Verantwortlich"),
    )
    gewerk = models.ForeignKey(
        Gewerk, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="aufgaben", verbose_name=_("Gruppe"),
    )
    raum = models.ForeignKey(
        Raum, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="aufgaben", verbose_name=_("Raum"),
    )
    beginn_am = models.DateField(_("Geplanter Beginn"), null=True, blank=True)  # Gantt
    faellig_am = models.DateField(_("Fällig am"), null=True, blank=True)
    status = models.ForeignKey(Status, on_delete=models.PROTECT, related_name="+",
                               verbose_name=_("Status"))
    schaetzung_personentage = models.DecimalField(
        _("Geschätzte Personentage"), max_digits=5, decimal_places=1, null=True, blank=True,
        validators=[MinValueValidator(0)],
    )
    # Wiederkehrend statt Zeitspanne: Regel (projekte.wiederholung), Stichtag ist faellig_am
    wiederholung = models.JSONField(_("Wiederholung"), null=True, blank=True)
    wiederholt_von = models.OneToOneField(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="folgeaufgabe",
        verbose_name=_("Wiederholung von"),
    )
    sortierung = models.PositiveIntegerField(default=0)
    erledigt_am = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)  # optimistisches Sperren
    erstellt_von = models.ForeignKey(
        Person, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    erstellt_am = models.DateTimeField(auto_now_add=True)
    geaendert_am = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sortierung", "id"]
        verbose_name = _("Aufgabe")
        verbose_name_plural = _("Aufgaben")
        indexes = [
            models.Index(fields=["projekt", "abschnitt", "sortierung"]),
            models.Index(fields=["faellig_am"]),
        ]

    def __str__(self):
        return self.titel

    def get_absolute_url(self):
        return reverse("aufgabe", args=[self.pk])

    @property
    def ist_erledigt(self):
        return self.status.ist_erledigt

    def vorfahren(self):
        """Hauptaufgaben von oben nach unten (ohne die Aufgabe selbst)."""
        kette, aufgabe = [], self
        while aufgabe.eltern_id:
            aufgabe = aufgabe.eltern
            kette.append(aufgabe)
        return kette[::-1]

    @property
    def tiefe(self):
        """0 = Hauptaufgabe, 1 = Unteraufgabe, 2 und 3 = weitere Ebenen."""
        return len(self.vorfahren())


class Abhaengigkeit(models.Model):
    """„A vor B“: ``nachher`` soll erst beginnen, wenn ``vorher`` fertig ist.

    Auch zwischen Aufgaben verschiedener Projekte. Rückt A nach hinten, schiebt
    ``projekte.termine`` die geplanten Termine von B nach; Überschneidungen
    der tatsächlichen Einteilungen werden nur markiert.
    """

    vorher = models.ForeignKey("Aufgabe", on_delete=models.CASCADE, related_name="nachfolger_links")
    nachher = models.ForeignKey("Aufgabe", on_delete=models.CASCADE, related_name="vorgaenger_links")
    erstellt_von = models.ForeignKey(
        Person, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    erstellt_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("Abhängigkeit")
        verbose_name_plural = _("Abhängigkeiten")
        constraints = [
            models.UniqueConstraint(fields=["vorher", "nachher"], name="abhaengigkeit_eindeutig"),
            models.CheckConstraint(condition=~models.Q(vorher=models.F("nachher")), name="abhaengigkeit_nicht_selbst"),
        ]

    def __str__(self):
        return f"{self.vorher} → {self.nachher}"


class TextBearbeitung(models.Model):
    """Offene Bearbeitung der Beschreibung einer Aufgabe durch ein Konto (#143).

    Der Text wird sofort gespeichert; Protokolleintrag und Benachrichtigung entstehen aber erst, wenn die
    Bearbeitung abgeschlossen ist (Editor verlassen, ``TEAMPLANER_TEXT_SITZUNG_SEKUNDEN`` ohne Speichern,
    eine andere Änderung derselben Person oder jemand anderes ändert die Beschreibung), einmal je
    Bearbeitung statt je Zwischenspeicherung. ``alt`` ist der Text vor der ersten Speicherung
    (``projekte.dienste``)."""

    aufgabe = models.ForeignKey(Aufgabe, on_delete=models.CASCADE, related_name="+")
    konto = models.ForeignKey(Konto, on_delete=models.CASCADE, related_name="+")
    alt = models.TextField(blank=True)
    begonnen_am = models.DateTimeField(default=timezone.now)
    zuletzt_am = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["aufgabe", "konto"], name="textbearbeitung_eindeutig")]

    def __str__(self):
        return f"{self.aufgabe_id}/{self.konto_id}"


class Wochenbericht(models.Model):
    """Einstellungen des Wochenberichts einer Person (ab Planer:in, projekte.wochenbericht).

    Gespeichert werden nur die Einstellungen; der Bericht selbst entsteht bei jedem Aufruf und jedem
    Versand neu aus dem Änderungsprotokoll. Sinkt die Rolle unter Planer:in, bleibt die Zeile stehen
    und gilt wieder, sobald die Rolle zurückkommt.

    Projektauswahl: ``projekte`` sind die gewählten, ``bekannte_projekte`` die beim letzten Speichern
    der Auswahl sichtbaren. Mit ``neue_projekte`` kommen alle später sichtbar gewordenen dazu.
    """

    konto = models.OneToOneField(Konto, on_delete=models.CASCADE, primary_key=True, related_name="wochenbericht")
    aktiv = models.BooleanField(_("Wochenbericht"), default=False)
    # Zustellung: nur Webansicht (False) oder Webansicht und E-Mail (True)
    mail = models.BooleanField(_("Webansicht und E-Mail"), default=False)
    # Wochentage der E-Mail, 0 = Montag bis 6 = Sonntag
    wochentage = models.JSONField(_("Wochentage"), default=list, blank=True)
    projekte = models.ManyToManyField(Projekt, blank=True, related_name="+", verbose_name=_("Projekte"))
    bekannte_projekte = models.ManyToManyField(Projekt, blank=True, related_name="+")
    neue_projekte = models.BooleanField(_("Neue Projekte automatisch einschließen"), default=True)
    unteraufgaben = models.BooleanField(_("Unteraufgaben"), default=True)
    verschobene = models.BooleanField(_("Verschobene Fälligkeiten"), default=True)
    # Zuletzt verschickt; beim Einschalten der E-Mail auf den Zeitpunkt gesetzt, damit der erste Bericht
    # zum nächsten Termin kommt und nicht sofort
    letzter_versand = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _("Wochenbericht")
        verbose_name_plural = _("Wochenberichte")

    def __str__(self):
        return str(self.konto_id)


class ToDo(models.Model):
    """Persönliche To-do-Liste unter „Meine Aufgaben“ (#147): nur für die eigene Person sichtbar, auch Admins
    sehen fremde nicht. Kein Protokoll, keine Suche, kein Kalender. Abgeschlossene werden nach
    ``TEAMPLANER_TODO_AUFBEWAHRUNG_TAGE`` gelöscht (verwaltung.aufraeumen)."""

    besitzer = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="todos")
    titel = models.CharField(_("Titel"), max_length=300)
    datum = models.DateField(_("Datum"), null=True, blank=True)
    erledigt_am = models.DateTimeField(null=True, blank=True)
    erstellt_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("To-do")
        verbose_name_plural = _("To-dos")
        indexes = [models.Index(fields=["besitzer", "erledigt_am"])]

    def __str__(self):
        return self.titel
