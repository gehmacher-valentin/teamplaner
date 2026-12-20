"""Persönliche To-do-Liste unter „Meine Aufgaben“ (#147).

Nur die eigene Person sieht und ändert ihre Einträge; fremde IDs ergeben 404, auch für Admins (wie persönliche
Notizen). Alle angemeldeten Konten dürfen eine Liste führen, auch Lesende. Nichts davon landet im Protokoll,
in der Suche, im Kalender, im Teamplaner oder in Benachrichtigungen.
"""

from datetime import date

from django.contrib.auth.decorators import login_required
from django.db.models import F
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .models import ToDo

TITEL_MAX = ToDo._meta.get_field("titel").max_length


def kontext(person, alle=False):
    """Offene nach Datum (ohne Datum zuletzt), dann Anlegezeit; mit ``alle`` auch die abgehakten, neueste zuerst."""
    offen = person.todos.filter(erledigt_am__isnull=True).order_by(F("datum").asc(nulls_last=True), "erstellt_am", "id")
    erledigt = person.todos.filter(erledigt_am__isnull=False).order_by("-erledigt_am", "-id")
    return {"todos_offen": list(offen), "todos_erledigt": list(erledigt) if alle else [],
            "todos_erledigt_anzahl": erledigt.count(), "todos_alle": alle}


def _datum(roh):
    try:
        return date.fromisoformat(roh) if roh else None
    except ValueError:
        return None


def _weiter(request):
    weiter = request.POST.get("weiter", "")
    if not url_has_allowed_host_and_scheme(weiter, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        weiter = reverse("meine_aufgaben")
    return weiter


def _eigenes(request, pk):
    """Nur eigene Einträge; fremde sind „nicht da“ (404), damit niemand fremde IDs erkennt."""
    return get_object_or_404(ToDo, pk=pk, besitzer=request.user.person)


def _zeile(request, todo):
    return render(request, "projekte/_todo_zeile.html", {"t": todo, "weiter": request.POST.get("weiter", "")})


def _karte(request, fokus=False):
    alle = request.POST.get("alle") == "1"
    return render(request, "projekte/_todo_karte.html", {
        **kontext(request.user.person, alle), "fokus": fokus, "weiter": request.POST.get("weiter", ""),
        "adresse_todos": request.POST.get("adresse_todos", "")})


@require_POST
@login_required
def anlegen(request):
    titel = " ".join(request.POST.get("titel", "").split())[:TITEL_MAX]
    if titel:
        ToDo.objects.create(besitzer=request.user.person, titel=titel, datum=_datum(request.POST.get("datum")))
    if not request.htmx:
        return redirect(_weiter(request))
    return _karte(request, fokus=True)  # Fokus bleibt im Feld für den nächsten Eintrag


@require_POST
@login_required
def aendern(request, pk):
    """Titel oder Datum (``feld``, ``wert``); ein leerer Titel bleibt beim alten."""
    todo = _eigenes(request, pk)
    feld, wert = request.POST.get("feld"), request.POST.get("wert", "")
    if feld == "titel":
        titel = " ".join(wert.split())[:TITEL_MAX]
        if titel:
            todo.titel = titel
            todo.save(update_fields=["titel"])
    elif feld == "datum":
        todo.datum = _datum(wert)
        todo.save(update_fields=["datum"])
    else:
        return HttpResponse(status=400)
    return _zeile(request, todo) if request.htmx else redirect(_weiter(request))


@require_POST
@login_required
def erledigt(request, pk):
    """Abhaken bzw. zurücknehmen; die Aufbewahrungsfrist beginnt bei jedem Abhaken neu."""
    todo = _eigenes(request, pk)
    todo.erledigt_am = timezone.now() if request.POST.get("erledigt") == "1" else None
    todo.save(update_fields=["erledigt_am"])
    return _zeile(request, todo) if request.htmx else redirect(_weiter(request))


@require_POST
@login_required
def loeschen(request, pk):
    _eigenes(request, pk).delete()
    if not request.htmx:
        return redirect(_weiter(request))
    offen = request.user.person.todos.filter(erledigt_am__isnull=True).count()
    return HttpResponse(f'<span class="zaehler" id="todo-zaehler" data-zaehler hx-swap-oob="true">{offen}</span>')
