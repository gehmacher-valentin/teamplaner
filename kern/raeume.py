"""Räume beim Bearbeiten einer Aufgabe finden oder anlegen und für Admins zusammenführen (#146).

Groß-/Kleinschreibung zählt nicht: ein eingetippter Name, den es schon gibt, verwendet den vorhandenen Eintrag
in dessen gepflegter Schreibweise.
"""

from django.db import IntegrityError, transaction
from django.db.models import Max

from .models import Raum
from .protokoll import protokollieren


def finden(name):
    name = Raum.normalisieren(name)
    return Raum.objects.filter(name__iexact=name).first() if name else None


def finden_oder_anlegen(konto, name):
    """Raum zum eingetippten Namen; neue Namen kommen ans Ende der Liste und ins Protokoll. Leer: None."""
    name = Raum.normalisieren(name)
    if not name:
        return None
    raum = finden(name)
    if raum is not None:
        return raum
    letzte = Raum.objects.aggregate(m=Max("sortierung"))["m"] or 0
    try:
        with transaction.atomic():
            raum = Raum.objects.create(name=name, sortierung=letzte + 10)
    except IntegrityError:  # gleichzeitig von jemand anderem angelegt
        return finden(name)
    protokollieren(konto, "raum", raum.pk, "angelegt", {"name": raum.name, "ueber": "aufgabe"})
    return raum


def zusammenfuehren(konto, quelle, ziel):
    """Alle Aufgaben von ``quelle`` bekommen ``ziel``, ``quelle`` wird gelöscht. Gibt die Zahl der Aufgaben zurück."""
    if quelle.pk == ziel.pk:
        raise ValueError("Quelle und Ziel sind derselbe Raum")
    with transaction.atomic():
        anzahl = quelle.aufgaben.update(raum=ziel)
        name = quelle.name
        quelle.delete()
        protokollieren(konto, "raum", ziel.pk, "zusammengefuehrt", {"name": ziel.name, "aus": name, "aufgaben": anzahl})
    return anzahl
