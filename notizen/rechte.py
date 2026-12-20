"""Wer welche Notizen sehen und bearbeiten darf (serverseitig).

* Persönliche Notizen: nur die eigene Person – auch Admins sehen sie nicht.
* Gruppenordner: nur die Konten, denen der Ordner freigegeben ist, und Admins (sie stehen als
  Systemkonto evtl. in keiner Mitgliederauswahl). Lesen dürfen alle freigegebenen Konten, schreiben
  ab Mitarbeiter:in.
* Ordner anlegen: ab Mitarbeiter:in (wer anlegt, ist immer selbst Mitglied). Umbenennen, freigeben,
  löschen: ab Mitarbeiter:in, für alle Ordner, die ihnen freigegeben sind.
"""

from django.db.models import Q

from kern import rechte as kern_rechte
from kern.models import Konto

from .models import Ordner


def _freigegeben(konto):
    """Bedingung: dem Konto selbst oder seinem Bereich (``Ordner.bereiche``) freigegeben. Der Bereich wird
    beim Prüfen aufgelöst: gilt sofort für neue Personen im Bereich und endet beim Bereichswechsel."""
    return Q(mitglieder=konto) | Q(bereiche__personen__pk=konto.person_id)


def _mitglied(konto, ordner):
    return kern_rechte.ist_admin(konto) or Ordner.objects.filter(_freigegeben(konto), pk=ordner.pk).exists()


def sichtbare_ordner(konto):
    if not kern_rechte.darf_lesen(konto):
        return Ordner.objects.none()
    if kern_rechte.ist_admin(konto):
        return Ordner.objects.all()
    return Ordner.objects.filter(pk__in=Ordner.objects.filter(_freigegeben(konto)).values("pk"))


def darf_ordner_anlegen(konto):
    return kern_rechte.darf_abschliessen_und_kommentieren(konto)


def darf_ordner_verwalten(konto, ordner):
    return kern_rechte.darf_abschliessen_und_kommentieren(konto) and _mitglied(konto, ordner)


def darf_ordner_lesen(konto, ordner):
    return kern_rechte.darf_lesen(konto) and _mitglied(konto, ordner)


def darf_ordner_schreiben(konto, ordner):
    return kern_rechte.darf_abschliessen_und_kommentieren(konto) and darf_ordner_lesen(konto, ordner)


def darf_notiz_lesen(konto, notiz):
    if notiz.ordner_id is None:
        return kern_rechte.darf_lesen(konto) and notiz.besitzer_id == konto.person_id
    return darf_ordner_lesen(konto, notiz.ordner)


def darf_notiz_schreiben(konto, notiz):
    if notiz.ordner_id is None:
        return kern_rechte.darf_lesen(konto) and notiz.besitzer_id == konto.person_id
    return darf_ordner_schreiben(konto, notiz.ordner)


def _verwaltend(konto):
    """Zählt das Konto als verwaltend: aktiv, ab Mitarbeiter:in, kein Admin. Admins sehen alle Ordner, stehen
    aber oft in keiner Auswahl, und für alle anderen wäre der Ordner trotzdem verwaist (#140)."""
    return kern_rechte.darf_abschliessen_und_kommentieren(konto) and not kern_rechte.ist_admin(konto)


def _kandidaten():
    """Konten, die verwalten könnten: Person nicht archiviert, kein Systemkonto (steht für keine Person)."""
    return Konto.objects.filter(person__archiviert_am__isnull=True, systemkonto=False).select_related("person")


def verwaltende_konten(mitglieder, bereiche):
    """Konten, die einen Ordner mit diesen Mitgliedern (Konten) und Bereichen verwalten können: selbst oder
    über den Bereich freigegeben und verwaltend (``_verwaltend``)."""
    kandidaten = _kandidaten().filter(Q(pk__in=[k.pk for k in mitglieder]) | Q(person__bereich__in=list(bereiche)))
    return [k for k in kandidaten.distinct() if _verwaltend(k)]


def verwaiste_ordner(ordner=None):
    """Ordner (aus ``ordner``, sonst alle) ohne verwaltendes Konto (#141). Dieselbe Definition wie
    ``verwaltende_konten``, aber für alle Ordner auf einmal: zuerst die verwaltenden Konten, dann die Ordner,
    die weder einem davon noch einem ihrer Bereiche freigegeben sind."""
    konten = [k for k in _kandidaten() if _verwaltend(k)]
    bereiche = {k.person.bereich_id for k in konten if k.person.bereich_id}
    ordner = Ordner.objects.all() if ordner is None else ordner
    return ordner.exclude(mitglieder__in=[k.pk for k in konten]).exclude(bereiche__in=bereiche)


def behaelt_zugriff(konto, mitglieder, bereiche):
    """Sieht ``konto`` den Ordner mit diesen Mitgliedern und Bereichen noch (selbst, über den Bereich, als Admin)?"""
    return (kern_rechte.ist_admin(konto) or any(k.pk == konto.pk for k in mitglieder)
            or any(b.pk == konto.person.bereich_id for b in bereiche))
