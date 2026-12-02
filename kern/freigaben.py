"""Freigaben von Teamplaner- und Gantt-Ansichten an einzelne Konten und an ganze Bereiche.

Gemeinsam für beide Arten und für die Personenseite: „—“, „Sehen“ oder „Bearbeiten“ je
Konto und je Bereich; „Bearbeiten“ wirkt erst ab Planer:in und wird darunter auf „Sehen“ gesetzt. Admin und
Bereichsleitung sehen und bearbeiten ohnehin alles und haben keine Freigabe-Einträge.

Bereichsfreigaben werden nicht in Konto-Freigaben kopiert, sondern beim Prüfen über ``person.bereich``
aufgelöst: Sie gelten sofort für neue Personen im Bereich und enden beim Bereichswechsel. Freigaben sind
ausschließlich additiv, das effektive Recht ist das höchste aus eigener Freigabe und Bereich.
"""

from django.db.models import Count, Q

from . import rechte
from .models import Bereich, Konto, Rolle

KEINE, SEHEN, BEARBEITEN = "", "sehen", "bearbeiten"
RANG = {KEINE: 0, SEHEN: 1, BEARBEITEN: 2}


def hoechstes(*werte):
    """Das höchste Recht (``bearbeiten`` > ``sehen`` > keines); None und Unbekanntes zählen als keines."""
    return max((w if w in RANG else KEINE for w in werte), key=RANG.__getitem__, default=KEINE)


def konten():
    """Aktive Konten in der Reihenfolge Bereich, Name."""
    return list(Konto.objects.select_related("person__bereich").filter(person__archiviert_am__isnull=True)
                .order_by("person__bereich__sortierung", "person__anzeigename"))


def bereiche():
    """Alle Bereiche mit ``anzahl``: aktive Personen mit Konto, für die eine Bereichsfreigabe gilt."""
    return list(Bereich.objects.annotate(anzahl=Count(
        "personen", filter=Q(personen__archiviert_am__isnull=True, personen__konto__isnull=False))))


def erlaubt(konto, recht):
    """„Bearbeiten“ nur ab Planer:in, sonst höchstens „Sehen“."""
    if recht == BEARBEITEN and not konto.hat_mindestens(Rolle.PLANER):
        return SEHEN
    return recht if recht in (SEHEN, BEARBEITEN) else KEINE


def fuer_konto(freigabe_modell, bereich_modell, konto):
    """``{ansicht_id: recht}`` aus eigenen Freigaben und denen des eigenen Bereichs (je das höchste), noch
    ohne Rollenprüfung (``erlaubt``). Zwei Abfragen, unabhängig von der Zahl der Ansichten."""
    ergebnis = dict(freigabe_modell.objects.filter(konto=konto).values_list("ansicht_id", "recht"))
    ueber_bereich = bereich_modell.objects.filter(bereich__personen__pk=konto.person_id).values_list("ansicht_id", "recht")
    for ansicht_id, recht in ueber_bereich:
        ergebnis[ansicht_id] = hoechstes(ergebnis.get(ansicht_id), recht)
    return ergebnis


def zeilen(liste, bisher, post=None, bereichsrechte=None):
    """Zeilen des Freigaben-Bauteils (teile/freigaben.html). ``bereichsrechte`` ({Bereich-ID: Recht}, wie
    gerade gewählt) ergibt ``bereich_recht`` (schon nach Rolle begrenzt) und das effektive Recht."""
    bereichsrechte = bereichsrechte or {}
    ergebnis = []
    for k in liste:
        recht = post.get(f"freigabe-{k.pk}", bisher.get(k.pk, KEINE)) if post is not None else bisher.get(k.pk, KEINE)
        bereich_recht = erlaubt(k, bereichsrechte.get(k.person.bereich_id, KEINE))
        ergebnis.append({
            "konto": k,
            "immer": rechte.sieht_alles_im_teamplaner(k),
            "darf_bearbeiten": k.hat_mindestens(Rolle.PLANER),
            "recht": recht,
            "bereich_recht": bereich_recht,
            "effektiv": erlaubt(k, hoechstes(recht, bereich_recht)),
        })
    return ergebnis


def bereich_zeilen(liste, bisher, post=None):
    """Block „Bereiche“ im Freigaben-Bauteil (Felder freigabe-bereich-<Bereich>)."""
    return [{
        "bereich": b,
        "recht": post.get(f"freigabe-bereich-{b.pk}", bisher.get(b.pk, KEINE)) if post is not None
        else bisher.get(b.pk, KEINE),
    } for b in liste]


def zusammenfassung(rechte_je_konto):
    werte = list(rechte_je_konto.values()) if isinstance(rechte_je_konto, dict) else list(rechte_je_konto)
    return {"sehen": werte.count(SEHEN), "bearbeiten": werte.count(BEARBEITEN)}


def effektive_zusammenfassung(liste, konto_rechte, bereich_rechte):
    """„x sehen · y bearbeiten“ einer Ansicht nach effektiven Rechten (Konto und Bereich), ohne Admin und
    Bereichsleitung, die ohnehin alles sehen."""
    return zusammenfassung(
        erlaubt(k, hoechstes(konto_rechte.get(k.pk), bereich_rechte.get(k.person.bereich_id)))
        for k in liste if not rechte.sieht_alles_im_teamplaner(k))


def aus_formular(liste, post):
    """Freigaben aus dem Formular der Ansicht (Felder freigabe-<Konto>)."""
    neu = {}
    for konto in liste:
        if rechte.sieht_alles_im_teamplaner(konto):
            continue
        wert = erlaubt(konto, post.get(f"freigabe-{konto.pk}", KEINE))
        if wert:
            neu[konto.pk] = wert
    return neu


def bereiche_aus_formular(liste, post):
    """Bereichsfreigaben aus dem Formular (Felder freigabe-bereich-<Bereich>). „Bearbeiten“ bleibt stehen und
    wirkt beim Prüfen nur für Planer:innen und höher im Bereich."""
    neu = {}
    for bereich in liste:
        wert = post.get(f"freigabe-bereich-{bereich.pk}", KEINE)
        if wert in (SEHEN, BEARBEITEN):
            neu[bereich.pk] = wert
    return neu


def speichern(freigabe_modell, ansicht, neu, bisher, feld="konto_id"):
    """Freigaben einer Ansicht ersetzen (je Konto bzw. mit ``feld="bereich_id"`` je Bereich); gibt die
    Änderungen {ID: [alt, neu]} fürs Protokoll zurück."""
    freigabe_modell.objects.filter(ansicht=ansicht).exclude(**{f"{feld}__in": list(neu)}).delete()
    for schluessel, recht in neu.items():
        freigabe_modell.objects.update_or_create(ansicht=ansicht, **{feld: schluessel}, defaults={"recht": recht})
    return {str(k): [bisher.get(k), neu.get(k)] for k in set(bisher) | set(neu) if bisher.get(k) != neu.get(k)}


class Formular:
    """Freigaben-Bauteil einer Ansicht (Konten und Bereiche) laden, anzeigen und speichern; gemeinsam für
    Teamplaner- und Gantt-Ansichten."""

    def __init__(self, freigabe_modell, bereich_modell, ansicht, post=None):
        self.freigabe_modell, self.bereich_modell, self.post = freigabe_modell, bereich_modell, post
        self.konten, self.bereiche = konten(), bereiche()
        self.bisher = (dict(freigabe_modell.objects.filter(ansicht=ansicht).values_list("konto_id", "recht"))
                       if ansicht else {})
        self.bisher_bereiche = (dict(bereich_modell.objects.filter(ansicht=ansicht).values_list("bereich_id", "recht"))
                                if ansicht else {})

    def speichern(self, ansicht):
        """Beide Arten speichern; gibt die Änderungen fürs Protokoll zurück (Bereiche mit Namen)."""
        geaendert = speichern(self.freigabe_modell, ansicht, aus_formular(self.konten, self.post), self.bisher)
        namen = {str(b.pk): b.name for b in self.bereiche}
        bereiche_geaendert = speichern(self.bereich_modell, ansicht, bereiche_aus_formular(self.bereiche, self.post),
                                       self.bisher_bereiche, feld="bereich_id")
        return {"freigaben": geaendert,
                "bereichsfreigaben": {namen.get(k, k): v for k, v in bereiche_geaendert.items()}}

    def kontext(self):
        b_zeilen = bereich_zeilen(self.bereiche, self.bisher_bereiche, self.post)
        z = zeilen(self.konten, self.bisher, self.post, {b["bereich"].pk: b["recht"] for b in b_zeilen})
        return {"zeilen": z, "bereich_zeilen": b_zeilen, "bereiche": self.bereiche,
                "zusammenfassung": zusammenfassung(x["effektiv"] for x in z if not x["immer"])}
