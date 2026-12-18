from django.utils.functional import SimpleLazyObject

from gantt import rechte as gantt_rechte
from kern import rechte
from kern.models import Systemeinstellungen
from planung.rechte import hat_planungsansicht
from projekte.models import Projekt
from projekte.wochenbericht import eingeschaltet as wochenbericht_eingeschaltet
from zusammenarbeit.models import Benachrichtigung, PushAbo

from .einstellungen import verwaltungsseite


def _push_sitzung(request):
    schluessel = request.session.session_key if hasattr(request, "session") else None
    return bool(schluessel) and PushAbo.objects.filter(sitzung=schluessel).exists()


def navigation(request):
    """Daten für Kopf und Navigation – nur zum Ein-/Ausblenden, geprüft wird in den Views."""
    # erst beim Ausgeben gelesen: HTMX-Teilantworten zeigen den Kopf nicht
    organisation = SimpleLazyObject(lambda: Systemeinstellungen.laden().organisation)
    konto = getattr(request, "user", None)
    if konto is None or not konto.is_authenticated:
        return {"organisation": organisation}
    verwalten = rechte.darf_projekte_verwalten(konto)
    projekte = Projekt.objects.aktiv()
    if not verwalten:
        projekte = projekte.mit_mitglied(konto.person)  # auch über den Bereich

    return {
        "organisation": organisation,
        # einmalig nach dem Abhaken einer Aufgabe, siehe projekte.views.aufgabe_erledigt
        "feiern": request.session.pop("feiern", False) if hasattr(request, "session") else False,
        "nav": {
            "teamplaner": hat_planungsansicht(konto),
            # eigener Menüpunkt, wenn ein Wochenbericht eingestellt ist (ab Planer:in)
            "wochenbericht": SimpleLazyObject(lambda: wochenbericht_eingeschaltet(konto)),
            "gantt": gantt_rechte.hat_gantt(konto),
            # „Einstellungen“ unter „Verwaltung“: erste erlaubte Team- oder System-Seite
            "verwaltung": verwaltungsseite(konto),
            "protokoll": rechte.darf_erledigte_sehen(konto),
            "projekte_verwalten": verwalten,
            # alle, ohne Obergrenze: die Liste scrollt (#96, #148)
            "projekte": list(projekte.only("id", "name", "farbe")),
            "ungelesen": Benachrichtigung.objects.filter(empfaenger=konto.person, gelesen_am__isnull=True).count(),
            # Hat dieses Gerät in dieser Sitzung Push? Sonst meldet lib/push.ts ein vorhandenes Abo neu an
            "push_sitzung": SimpleLazyObject(lambda: _push_sitzung(request)),
        },
    }
