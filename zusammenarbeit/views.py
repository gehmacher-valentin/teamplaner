import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from kern import rechte
from kern.heic import heic_umwandeln
from kern.protokoll import protokollieren
from projekte.models import Aufgabe
from projekte.seitenleiste import offene_seitenleiste, seitenleiste_antwort

from . import kommentare, pdf_vorschau, push
from .anhaenge import ausliefern, dateityp
from .models import Anhang, Benachrichtigung, Benachrichtigungsart, Kommentar
from .verlauf import kommentar_eintrag


def _zurueck(request, aufgabe, anker):
    """Zurück zum Aufgabendetail: auf die Seite oder, von dort abgeschickt, in die Seitenleiste."""
    if offene_seitenleiste(request):
        return seitenleiste_antwort(request, aufgabe.pk)
    return redirect(reverse("aufgabe", args=[aufgabe.pk]) + f"#{anker}")


@require_POST
@login_required
def kommentar_anlegen(request, pk):
    aufgabe = get_object_or_404(Aufgabe, pk=pk)
    if not rechte.darf_abschliessen_und_kommentieren(request.user):
        raise PermissionDenied
    text = (request.POST.get("text") or "").strip()[:kommentare.MAX_ZEICHEN]
    if not text:
        return _zurueck(request, aufgabe, "kommentare")
    kommentar = kommentare.anlegen(request.user, aufgabe, text, request.POST.get("erwaehnungen"))
    return _zurueck(request, aufgabe, f"kommentar-{kommentar.pk}")


def _eigener_kommentar(request, pk):
    """Bearbeiten darf nur die Autor:in, solange sie kommentieren darf; Admins löschen, formulieren aber nicht um."""
    kommentar = get_object_or_404(Kommentar.objects.select_related("aufgabe", "autor__konto"), pk=pk)
    if kommentar.autor_id != request.user.person_id or not rechte.darf_abschliessen_und_kommentieren(request.user):
        raise PermissionDenied
    return kommentar


def _kommentar_antwort(request, kommentar, seitenleiste):
    return render(request, "projekte/_kommentar.html", {
        "e": kommentar_eintrag(request.user, kommentar), "aufgabe": kommentar.aufgabe, "seitenleiste": seitenleiste})


@login_required
def kommentar(request, pk):
    """Ein Kommentar (HTMX), z. B. nach „Abbrechen“ beim Bearbeiten; ohne HTMX zum Kommentar im Aufgabendetail."""
    kommentar = get_object_or_404(Kommentar.objects.select_related("aufgabe", "autor__konto"), pk=pk)
    if not request.htmx:
        return redirect(reverse("aufgabe", args=[kommentar.aufgabe_id]) + f"#kommentar-{kommentar.pk}")
    return _kommentar_antwort(request, kommentar, bool(request.GET.get("seitenleiste")))


@login_required
def kommentar_bearbeiten(request, pk):
    """GET: Formular statt des Texts (HTMX-Fragment, ohne HTMX im Aufgabendetail). POST: speichern (#145)."""
    kommentar = _eigener_kommentar(request, pk)
    seitenleiste = bool(request.POST.get("seitenleiste") or request.GET.get("seitenleiste"))
    ziel = reverse("aufgabe", args=[kommentar.aufgabe_id])
    fehler = ""
    if request.method == "POST":
        text = (request.POST.get("text") or "").strip()[:kommentare.MAX_ZEICHEN]
        if text:
            kommentare.aendern(request.user, kommentar, text, request.POST.get("erwaehnungen"))
            if request.htmx:
                return _kommentar_antwort(request, kommentar, seitenleiste)
            return redirect(f"{ziel}#kommentar-{kommentar.pk}")
        fehler = _("Zum Entfernen den Kommentar löschen.")
        if not request.htmx:
            messages.error(request, fehler)
    if not request.htmx:
        return redirect(f"{ziel}?kommentar_bearbeiten={kommentar.pk}#kommentar-{kommentar.pk}")
    text, zuordnung = kommentare.als_eingabe(kommentar)
    if request.method == "POST":
        text = request.POST.get("text", "")
    return render(request, "projekte/_kommentar_bearbeiten.html", {
        "kommentar": kommentar, "text": text, "zuordnung": json.dumps(zuordnung), "fehler": fehler,
        "seitenleiste": seitenleiste})


@require_POST
@login_required
def kommentar_loeschen(request, pk):
    kommentar = get_object_or_404(Kommentar.objects.select_related("aufgabe", "autor"), pk=pk)
    if kommentar.autor_id != request.user.person_id and not rechte.ist_admin(request.user):
        raise PermissionDenied
    aufgabe = kommentar.aufgabe
    kommentare.loeschen(request.user, kommentar)
    messages.success(request, _("Kommentar gelöscht."))
    return _zurueck(request, aufgabe, "kommentare")


@require_POST
@login_required
def anhang_hochladen(request, pk):
    aufgabe = get_object_or_404(Aufgabe, pk=pk)
    if not rechte.darf_abschliessen_und_kommentieren(request.user):
        raise PermissionDenied
    datei = request.FILES.get("datei")
    if datei is None:
        return _zurueck(request, aufgabe, "anhaenge")
    max_mb = settings.TEAMPLANER_ANHANG_MAX_MB
    if datei.size > max_mb * 1024 * 1024:
        messages.error(request, _("Die Datei ist zu groß (höchstens %(mb)s MB).") % {"mb": max_mb})
        return _zurueck(request, aufgabe, "anhaenge")
    datei = heic_umwandeln(datei) or datei  # iPhone-Fotos als JPEG, damit jeder Browser sie zeigt
    content_type = dateityp(datei)
    anhang = Anhang.objects.create(
        aufgabe=aufgabe, datei=datei, dateiname=datei.name[:255], groesse=datei.size,
        content_type=content_type, hochgeladen_von=request.user.person,
        vorschau=pdf_vorschau.fuer_upload(datei, content_type),  # erste Seite eines PDFs, sonst leer
    )
    protokollieren(request.user, "anhang", anhang.pk, "angelegt", {"name": anhang.dateiname}, aufgabe_id=aufgabe.pk)
    return _zurueck(request, aufgabe, "anhaenge")


@login_required
def anhang_herunterladen(request, pk):
    anhang = get_object_or_404(Anhang, pk=pk)
    if not rechte.darf_lesen(request.user):
        raise PermissionDenied
    return ausliefern(anhang.datei, anhang.content_type, anhang.dateiname)


@login_required
def anhang_vorschau(request, pk):
    """Erste Seite eines PDF-Anhangs als Bild, mit denselben Rechten wie der Anhang selbst."""
    anhang = get_object_or_404(Anhang, pk=pk)
    if not rechte.darf_lesen(request.user):
        raise PermissionDenied
    return ausliefern(anhang.vorschau, "image/webp")


@require_POST
@login_required
def anhang_loeschen(request, pk):
    anhang = get_object_or_404(Anhang.objects.select_related("aufgabe__projekt"), pk=pk)
    aufgabe = anhang.aufgabe
    if anhang.hochgeladen_von_id != request.user.person_id and not rechte.darf_aufgaben_bearbeiten(request.user, aufgabe.projekt):
        raise PermissionDenied
    protokollieren(request.user, "anhang", anhang.pk, "geloescht", {"name": anhang.dateiname}, aufgabe_id=aufgabe.pk)
    anhang.delete()  # Datei und Vorschau löscht anhaenge.dateien_entfernen
    return _zurueck(request, aufgabe, "anhaenge")


def zeitpunkt(wert):
    return date_format(wert, "d.m.Y H:i")


# ---------- Posteingang ----------

@login_required
def posteingang(request):
    eintraege = Benachrichtigung.objects.filter(empfaenger=request.user.person).select_related("aufgabe", "ausloeser")
    if request.method == "POST":
        eintraege.filter(gelesen_am__isnull=True).update(gelesen_am=timezone.now())
        return redirect("posteingang")
    return render(request, "kern/posteingang.html", {"eintraege": eintraege[:200], "aktiv": "posteingang"})


@login_required
def posteingang_feld(request):
    """Mitteilungszentrale im Kopf (HTMX): die letzten Benachrichtigungen; POST markiert alle als gelesen."""
    eintraege = Benachrichtigung.objects.filter(empfaenger=request.user.person).select_related("aufgabe", "ausloeser")
    if request.method == "POST":
        eintraege.filter(gelesen_am__isnull=True).update(gelesen_am=timezone.now())
    ungelesen = eintraege.filter(gelesen_am__isnull=True).count()
    return render(request, "kern/_posteingang_feld.html", {"eintraege": eintraege[:15], "ungelesen": ungelesen})


@login_required
def posteingang_zahl(request):
    """Zahl der ungelesenen Benachrichtigungen am Glockensymbol (wird minütlich nachgeladen)."""
    ungelesen = Benachrichtigung.objects.filter(empfaenger=request.user.person, gelesen_am__isnull=True).count()
    return render(request, "kern/_ungelesen.html", {"ungelesen": ungelesen})


@login_required
def benachrichtigung_oeffnen(request, pk):
    eintrag = get_object_or_404(Benachrichtigung, pk=pk, empfaenger=request.user.person)
    if eintrag.gelesen_am is None:
        eintrag.gelesen_am = timezone.now()
        eintrag.save(update_fields=["gelesen_am"])
    if eintrag.aufgabe_id:
        return redirect(eintrag.aufgabe.get_absolute_url())
    if eintrag.art == Benachrichtigungsart.LIEFERTERMIN:
        return redirect("bestellungen")
    return redirect("posteingang")


# ---------- Push-Benachrichtigungen (zusammenarbeit.push) ----------

def _json(request):
    try:
        return json.loads(request.body or b"{}")
    except ValueError:
        return None


@require_POST
@login_required
def push_abo(request):
    """Abo dieses Geräts speichern: beim Einschalten und beim Laden einer Seite, wenn das Abo der
    Sitzung fehlt (z. B. nach erneuter Anmeldung). Antwort 204 oder 400."""
    daten = _json(request)
    if not isinstance(daten, dict):
        return HttpResponse(status=400)
    if not request.session.session_key:
        request.session.save()
    try:
        push.abo_speichern(request.user, request.session.session_key, daten.get("abo"),
                           request.headers.get("User-Agent", ""), app=daten.get("app") is True)
    except push.UngueltigesAbo as fehler:
        return JsonResponse({"fehler": str(fehler)}, status=400)
    return HttpResponse(status=204)


@require_POST
@login_required
def push_abo_entfernen(request):
    """Push auf diesem Gerät ausschalten: nur ein eigenes Abo."""
    daten = _json(request)
    endpunkt = daten.get("endpoint") if isinstance(daten, dict) else None
    if not isinstance(endpunkt, str):
        return HttpResponse(status=400)
    request.user.push_abos.filter(endpunkt=endpunkt).delete()
    return HttpResponse(status=204)


@require_POST
@login_required
def push_geraet_entfernen(request, pk):
    """Gerät aus der Liste auf der Seite „Benachrichtigungen“ entfernen (auch ein anderes eigenes)."""
    get_object_or_404(request.user.push_abos, pk=pk).delete()
    messages.success(request, _("Gerät entfernt"))
    return render(request, "kern/_push_geraete.html", push_geraete_kontext(request))


@require_POST
@login_required
def push_test(request):
    zugestellt, geraete = push.testnachricht_senden(request.user)
    if not geraete:
        messages.warning(request, _("Kein Gerät mit Push eingerichtet."))
    elif zugestellt == geraete:
        messages.success(request, ngettext("Testnachricht an %(n)s Gerät geschickt.",
                                           "Testnachricht an %(n)s Geräte geschickt.", geraete) % {"n": geraete})
    else:
        messages.warning(request, _("Testnachricht an %(ok)s von %(n)s Geräten zugestellt.") % {
            "ok": zugestellt, "n": geraete})
    return render(request, "kern/_push_geraete.html", push_geraete_kontext(request))


def push_geraete_kontext(request):
    return {"push_geraete": push.geraete(request.user, request.session.session_key)}
