"""Views der Basis, die nur kern brauchen: Erreichbarkeit, Profilfotos, Personenvorschläge,
Restzeit der Sitzung, Service Worker der Web-App. Anmeldung, Einstellungen und Personenverwaltung
liegen in verwaltung."""

import functools
import hashlib
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.staticfiles import finders
from django.contrib.staticfiles.storage import staticfiles_storage
from django.db import connection
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe

from . import fotos
from .models import Person


def gesund(request):
    """Für teamplaner status/update und Monitoring: Anwendung und Datenbank erreichbar?"""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return JsonResponse({"status": "ok"})
    except Exception:  # noqa: BLE001
        return JsonResponse({"status": "fehler"}, status=503)


@require_POST
@login_required
def konto_foto(request):
    """Eigenes Foto hochladen oder entfernen; ohne Foto zeigt der Avatar die Initialen."""
    person = request.user.person
    if "entfernen" in request.POST:
        fotos.entfernen(person)
        messages.success(request, _("Foto entfernt."))
    elif request.FILES.get("foto"):
        try:
            fotos.setzen(person, request.FILES["foto"])
            messages.success(request, _("Foto gespeichert."))
        except fotos.FotoFehler as fehler:
            messages.error(request, str(fehler))
    return redirect("einst_profil")


@login_required
def person_foto(request, pk):
    """Fotos sind personenbezogen und nur für angemeldete Personen abrufbar."""
    person = get_object_or_404(Person, pk=pk)
    if not person.foto:
        raise Http404
    try:
        datei = person.foto.open("rb")
    except FileNotFoundError:
        raise Http404 from None
    antwort = FileResponse(datei, content_type="image/jpeg")
    antwort["Cache-Control"] = "private, max-age=604800"
    antwort["X-Content-Type-Options"] = "nosniff"
    return antwort


@login_required
def personen_vorschlaege(request):
    """Vorschläge für @-Erwähnung und Auswahllisten: nur auswählbare Personen (ohne Systemkonten)."""
    suche = request.GET.get("q", "").strip()
    personen = Person.objects.auswaehlbar().select_related("konto")
    if suche:
        personen = personen.filter(anzeigename__icontains=suche)
    return JsonResponse({"personen": [
        {"id": p.pk, "name": p.anzeigename, "initialen": p.initialen, "platzhalter": p.ist_platzhalter,
         "foto": p.foto_url}
        for p in personen[:8]
    ]})


@never_cache
@login_required
def sitzung_frist(request):
    """Restzeit der Admin-Sitzung: GET als Hintergrundabfrage prüft nur (die Frist steht in der Kopfzeile
    ``X-Sitzung-Ablauf``, kern.middleware.SitzungMiddleware), POST zählt als Aktivität und setzt sie zurück."""
    if request.method not in ("GET", "POST"):
        return HttpResponse(status=405)
    return HttpResponse(status=204)


# ---------- Web-App: Service Worker und Seite ohne Netz ----------

def _sw_quelle():
    """Gebauter Service Worker (frontend/src/sw/sw.ts). Nach collectstatic liegt er unter STATIC_ROOT,
    in der Entwicklung nur in static/dist."""
    try:
        with staticfiles_storage.open("dist/sw.js") as datei:
            return datei.read().decode("utf-8")
    except (OSError, ValueError):
        pfad = finders.find("dist/sw.js")
        if not pfad:
            raise Http404("Service Worker nicht gebaut (cd frontend && npm run build)") from None
        return Path(pfad).read_text(encoding="utf-8")


def _sw_version(quelle):
    """Ändert sich mit jedem Build und jeder Version: Dann richtet der Browser den neuen Service
    Worker ein, und der Cache der alten statischen Dateien wird verworfen."""
    teile = [quelle, settings.TEAMPLANER_VERSION]
    manifest = getattr(staticfiles_storage, "manifest_name", None)
    if manifest:
        try:
            with staticfiles_storage.open(manifest) as datei:
                teile.append(datei.read().decode("utf-8"))
        except (OSError, ValueError):
            pass
    return hashlib.sha256("\n".join(teile).encode("utf-8")).hexdigest()[:16]


@functools.lru_cache(maxsize=1)
def _sw_gebaut():
    quelle = _sw_quelle()
    return quelle.replace("__TAGORA_VERSION__", _sw_version(quelle))


@require_safe
def service_worker(request):
    """Unter /sw.js statt /static/, damit er für die ganze Seite gilt (Scope /). Nie lange gecacht:
    der Browser prüft bei jedem Aufruf, ob es einen neuen gibt."""
    inhalt = _sw_gebaut() if not settings.DEBUG else _sw_gebaut.__wrapped__()
    antwort = HttpResponse(inhalt, content_type="text/javascript; charset=utf-8")
    antwort["Cache-Control"] = "no-cache"
    antwort["Service-Worker-Allowed"] = "/"
    return antwort


@require_safe
def offline(request):
    """Zeigt der Service Worker, wenn der Server nicht erreichbar ist. Ohne Daten der Person, ohne
    Skript und ohne andere Dateien, weil er sie dann nicht laden könnte."""
    antwort = render(request, "kern/offline.html")
    antwort["Cache-Control"] = "no-cache"
    return antwort
