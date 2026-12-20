from collections import defaultdict

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, F, Q
from django.db.models.functions import Lower
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from kern import rechte as kern_rechte
from kern.heic import heic_umwandeln
from kern.hilfen import TEXT_MAX_ZEICHEN, als_zahl, erfordert
from kern.protokoll import protokollieren
from zusammenarbeit import pdf_vorschau
from zusammenarbeit.anhaenge import ausliefern, dateityp

from . import rechte
from .forms import OrdnerForm
from .live import startdaten
from .markdown import als_html
from .models import Notiz, NotizAenderung, NotizAnhang, Ordner


def _ordner_oder_403(konto, pk):
    ordner = get_object_or_404(Ordner, pk=pk)
    if not rechte.darf_ordner_lesen(konto, ordner):
        raise PermissionDenied
    return ordner


def _ziel(notiz_oder_ordner):
    """Ordnerseite, zu der nach dem Speichern/Löschen zurückgekehrt wird."""
    ordner_id = getattr(notiz_oder_ordner, "ordner_id", None)
    return reverse("notizordner", args=[ordner_id]) if ordner_id else reverse("notizen")


def _notizbaum(konto, ordner, notiz_pk):
    """Ordnerspalte als Baum: persönliche Notizen und sichtbare Gruppenordner mit ihren Titeln.

    Nur was man auch öffnen darf: eigene persönliche Notizen (auch Admins keine fremden) und Notizen
    der sichtbaren Ordner. Titel alphabetisch, damit beim automatischen Speichern nichts springt.
    """
    ordnerliste = rechte.sichtbare_ordner(konto)
    titel = defaultdict(list)
    notizen = (Notiz.objects.filter(Q(besitzer=konto.person, ordner__isnull=True) | Q(ordner__in=ordnerliste))
               .order_by(Lower("titel"), "pk").values_list("pk", "titel", "ordner_id"))
    for pk, notiztitel, ordner_id in notizen:
        titel[ordner_id].append({"pk": pk, "titel": notiztitel, "aktuell": pk == notiz_pk})
    baum = [{"schluessel": "persoenlich", "name": _("Persönliche Notizen"), "url": reverse("notizen"),
             "persoenlich": True, "aktuell": ordner is None, "notizen": titel[None]}]
    for o in ordnerliste:
        baum.append({"schluessel": str(o.pk), "name": o.name, "url": reverse("notizordner", args=[o.pk]),
                     "aktuell": ordner is not None and ordner.pk == o.pk, "notizen": titel[o.pk]})
    return baum


def _kontext(request, ordner=None, notiz_pk=None):
    konto = request.user
    return {
        "notizbaum": _notizbaum(konto, ordner, notiz_pk),
        "ordner": ordner,
        "darf_ordner_anlegen": rechte.darf_ordner_anlegen(konto),
        "aktiv": "notizen",
    }


@never_cache
@erfordert(kern_rechte.darf_lesen)
def uebersicht(request, pk=None):
    """Liste der Notizen eines Ordners; ohne ``pk`` die persönlichen Notizen."""
    konto = request.user
    if pk is None:
        ordner = None
        notizen = Notiz.objects.filter(besitzer=konto.person, ordner__isnull=True)
        darf_schreiben = True
    else:
        ordner = _ordner_oder_403(konto, pk)
        notizen = ordner.notizen.all()
        darf_schreiben = rechte.darf_ordner_schreiben(konto, ordner)
    suche = request.GET.get("q", "").strip()
    if suche:
        notizen = notizen.filter(titel__icontains=suche) | notizen.filter(text__icontains=suche)
    bereiche = list(ordner.bereiche.all()) if ordner else []  # „Freigegeben für“: Bereiche und Personen
    return render(request, "notizen/uebersicht.html", {
        **_kontext(request, ordner),
        "notizen": notizen.select_related("geaendert_von").annotate(anzahl_anhaenge=Count("anhaenge")),
        "suche": suche,
        "darf_schreiben": darf_schreiben,
        "darf_verwalten": ordner is not None and rechte.darf_ordner_verwalten(konto, ordner),
        "mitglieder_personen": [k.person for k in ordner.mitglieder.select_related("person").order_by("person__anzeigename")]
        if ordner else [],
        "mitglieder_bereiche": bereiche,
        "mitglieder_bereiche_anzahl": len(bereiche),
    })


def _notiz_kontext(request, eintrag):
    return {
        **_kontext(request, eintrag.ordner, eintrag.pk),
        "notiz_offen": True,
        "notiz": eintrag,
        "html": als_html(eintrag.text),
        "darf_schreiben": eintrag.pk is None or rechte.darf_notiz_schreiben(request.user, eintrag),
        "anhaenge": eintrag.anhaenge.all() if eintrag.pk else [],
    }


@never_cache
@erfordert(kern_rechte.darf_lesen)
def notiz(request, pk):
    """Notiz ansehen und – mit Schreibrecht – direkt bearbeiten."""
    eintrag = get_object_or_404(Notiz.objects.select_related("ordner", "erstellt_von", "geaendert_von"), pk=pk)
    if not rechte.darf_notiz_lesen(request.user, eintrag):
        raise PermissionDenied
    return render(request, "notizen/notiz.html", {**_notiz_kontext(request, eintrag), "gemeinsam": startdaten(eintrag)})


def _neue_notiz(konto, ordner_id):
    ordner = _ordner_oder_403(konto, ordner_id) if ordner_id else None
    if ordner is not None and not rechte.darf_ordner_schreiben(konto, ordner):
        raise PermissionDenied
    return Notiz(ordner=ordner, besitzer=None if ordner else konto.person, erstellt_von=konto.person)


@never_cache
@erfordert(kern_rechte.darf_lesen)
def notiz_neu(request):
    """Leere Notiz in derselben Ansicht; angelegt wird sie erst beim ersten Speichern (notiz_speichern)."""
    eintrag = _neue_notiz(request.user, als_zahl(request.GET.get("ordner")))
    return render(request, "notizen/notiz.html", {**_notiz_kontext(request, eintrag), "gemeinsam": startdaten(eintrag)})


@never_cache
@require_POST
@erfordert(kern_rechte.darf_lesen)
def notiz_speichern(request):
    """Titel und Text speichern, sobald man ein Feld verlässt oder kurz nicht tippt.

    Jede Anfrage schickt beide Felder und die Version; eine neue Notiz entsteht beim ersten Speichern.
    Ist die Notiz inzwischen von jemand anderem geändert worden, wird nichts überschrieben: Die
    Antwort zeigt die aktuelle Fassung, der eigene Text bleibt im Editor stehen.
    """
    konto = request.user
    pk = als_zahl(request.POST.get("notiz"))
    if pk:
        eintrag = get_object_or_404(Notiz.objects.select_related("ordner"), pk=pk)
        if not rechte.darf_notiz_schreiben(konto, eintrag):
            raise PermissionDenied
    else:
        eintrag = _neue_notiz(konto, als_zahl(request.POST.get("ordner")))
    titel = request.POST.get("titel", "").strip()
    text = request.POST.get("text", "")
    if not titel or len(titel) > 200:
        fehler = _("Bitte einen Titel eingeben.") if not titel else _("Höchstens 200 Zeichen.")
        antwort = render(request, "notizen/_titel.html", {**_notiz_kontext(request, eintrag), "titel_eingabe": titel,
                                                          "fehler": fehler})
        antwort["HX-Retarget"] = "#notiz-titel"
        antwort["HX-Reswap"] = "outerHTML"
        return antwort
    if len(text) > TEXT_MAX_ZEICHEN:
        # Der Text bleibt im Editor stehen; die Meldung erscheint als Toast (HtmxMeldungenMiddleware)
        messages.error(request, _("Der Text ist zu lang (höchstens %(n)s Zeichen).") % {"n": TEXT_MAX_ZEICHEN})
        return HttpResponse(status=400)
    neu = eintrag.pk is None
    with transaction.atomic():
        if not neu:
            aktuell = Notiz.objects.select_for_update().get(pk=eintrag.pk)
            if aktuell.yjs or NotizAenderung.objects.filter(notiz=aktuell).exists():
                # Wird gemeinsam bearbeitet (notizen.live): Seite neu laden statt den ganzen Text zu ersetzen
                antwort = HttpResponse(status=204)
                antwort["HX-Refresh"] = "true"
                return antwort
            if request.POST.get("version") != str(aktuell.version):
                antwort = render(request, "notizen/_konflikt.html", {
                    "notiz": aktuell, "aktuell_html": als_html(aktuell.text),
                })
                antwort["HX-Retarget"] = "#notiz-konflikt"
                antwort["HX-Reswap"] = "innerHTML"
                return antwort
            eintrag = aktuell
            if (eintrag.titel, eintrag.text) == (titel, text):
                return render(request, "notizen/_gespeichert.html", _notiz_kontext(request, eintrag))
            eintrag.version = F("version") + 1
        eintrag.titel, eintrag.text = titel, text
        eintrag.geaendert_von = konto.person
        eintrag.save()
        eintrag.refresh_from_db()
    antwort = render(request, "notizen/_gespeichert.html", {**_notiz_kontext(request, eintrag), "neu": neu})
    if neu:
        antwort["HX-Replace-Url"] = reverse("notiz", args=[eintrag.pk])
    return antwort


@never_cache
@require_POST
@erfordert(kern_rechte.darf_lesen)
def notiz_loeschen(request, pk):
    eintrag = get_object_or_404(Notiz, pk=pk)
    if not rechte.darf_notiz_schreiben(request.user, eintrag):
        raise PermissionDenied
    ziel = _ziel(eintrag)
    eintrag.delete()  # Dateien der Anhänge löscht zusammenarbeit.anhaenge.dateien_entfernen
    messages.success(request, _("Notiz „%(titel)s“ gelöscht.") % {"titel": eintrag.titel})
    return redirect(ziel)


@never_cache
@erfordert(rechte.darf_ordner_anlegen)
def ordner_bearbeiten(request, pk=None):
    konto = request.user
    ordner = get_object_or_404(Ordner, pk=pk) if pk else None
    if ordner is not None and not rechte.darf_ordner_verwalten(konto, ordner):
        raise PermissionDenied
    form = OrdnerForm(request.POST or None, instance=ordner,
                      initial=None if ordner else {"mitglieder": [konto.pk]})
    # Wer sich selbst austrägt (und auch über den Bereich keinen Zugriff mehr hat), bestätigt das vorher
    ohne_mich = (request.method == "POST" and ordner is not None and form.is_valid()
                 and not rechte.behaelt_zugriff(konto, form.cleaned_data["mitglieder"], form.cleaned_data["bereiche"]))
    if request.method == "POST" and form.is_valid() and (not ohne_mich or request.POST.get("ohne_mich") == "1"):
        with transaction.atomic():
            gespeichert = form.save(commit=False)
            if ordner is None:
                gespeichert.erstellt_von = konto.person
            gespeichert.save()
            form.save_m2m()
            if ordner is None:
                gespeichert.mitglieder.add(konto)  # niemand sperrt sich aus dem eigenen neuen Ordner aus
            protokollieren(konto, "notizordner", gespeichert.pk, "geaendert" if ordner else "angelegt", {
                "name": gespeichert.name,
                "mitglieder": [k.person.anzeigename for k in gespeichert.mitglieder.select_related("person")],
                "bereiche": [b.name for b in gespeichert.bereiche.all()],
            })
        messages.success(request, _("Ordner „%(name)s“ gespeichert.") % {"name": gespeichert.name})
        if not rechte.darf_ordner_lesen(konto, gespeichert):
            return redirect("notizen")
        return redirect("notizordner", pk=gespeichert.pk)
    return render(request, "notizen/ordner.html", {**_kontext(request, ordner), "form": form, "bearbeitet": ordner,
                                                  "ohne_mich": ohne_mich})


@never_cache
@require_POST
@erfordert(rechte.darf_ordner_anlegen)
def ordner_loeschen(request, pk):
    ordner = get_object_or_404(Ordner, pk=pk)
    if not rechte.darf_ordner_verwalten(request.user, ordner):
        raise PermissionDenied
    protokollieren(request.user, "notizordner", ordner.pk, "geloescht",
                   {"name": ordner.name, "notizen": ordner.notizen.count()})
    ordner.delete()  # samt Notizen und den Dateien ihrer Anhänge
    messages.success(request, _("Ordner „%(name)s“ gelöscht.") % {"name": ordner.name})
    # Zurück zur Liste, aus der gelöscht wurde (Einstellungen > Notizordner, #141), sonst zu den Notizen
    weiter = request.POST.get("weiter", "")
    if not url_has_allowed_host_and_scheme(weiter, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        weiter = reverse("notizen")
    return redirect(weiter)


# ---------- Anhänge ----------

@never_cache
@require_POST
@erfordert(kern_rechte.darf_lesen)
def anhang_hochladen(request, pk):
    eintrag = get_object_or_404(Notiz, pk=pk)
    if not rechte.darf_notiz_schreiben(request.user, eintrag):
        raise PermissionDenied
    datei = request.FILES.get("datei")
    max_mb = settings.TEAMPLANER_ANHANG_MAX_MB
    if datei is not None and datei.size > max_mb * 1024 * 1024:
        messages.error(request, _("Die Datei ist zu groß (höchstens %(mb)s MB).") % {"mb": max_mb})
    elif datei is not None:
        datei = heic_umwandeln(datei) or datei  # iPhone-Fotos als JPEG
        content_type = dateityp(datei)
        NotizAnhang.objects.create(
            notiz=eintrag, datei=datei, dateiname=datei.name[:255], groesse=datei.size,
            content_type=content_type, hochgeladen_von=request.user.person,
            vorschau=pdf_vorschau.fuer_upload(datei, content_type),  # erste Seite eines PDFs, sonst leer
        )
    return redirect(reverse("notiz", args=[eintrag.pk]) + "#anhaenge")


@never_cache
@erfordert(kern_rechte.darf_lesen)
def anhang_herunterladen(request, pk):
    anhang = get_object_or_404(NotizAnhang.objects.select_related("notiz"), pk=pk)
    if not rechte.darf_notiz_lesen(request.user, anhang.notiz):
        raise PermissionDenied
    return ausliefern(anhang.datei, anhang.content_type, anhang.dateiname)


@never_cache
@erfordert(kern_rechte.darf_lesen)
def anhang_vorschau(request, pk):
    """Erste Seite eines PDF-Anhangs als Bild, mit denselben Rechten wie der Anhang selbst."""
    anhang = get_object_or_404(NotizAnhang.objects.select_related("notiz"), pk=pk)
    if not rechte.darf_notiz_lesen(request.user, anhang.notiz):
        raise PermissionDenied
    return ausliefern(anhang.vorschau, "image/webp")


@never_cache
@require_POST
@erfordert(kern_rechte.darf_lesen)
def anhang_loeschen(request, pk):
    anhang = get_object_or_404(NotizAnhang.objects.select_related("notiz"), pk=pk)
    if not rechte.darf_notiz_schreiben(request.user, anhang.notiz):
        raise PermissionDenied
    anhang.delete()  # Datei und Vorschau löscht zusammenarbeit.anhaenge.dateien_entfernen
    return redirect(reverse("notiz", args=[anhang.notiz_id]) + "#anhaenge")
