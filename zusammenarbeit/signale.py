"""Dateien eines Anhangs mit dem Datensatz löschen; Push-Abos der Sitzung beim Abmelden entfernen
(registriert in ZusammenarbeitConfig.ready)."""

from django.contrib.auth.signals import user_logged_out
from django.db.models.signals import post_delete

from .anhaenge import dateien_entfernen
from .models import Anhang
from .push import sitzung_beendet

post_delete.connect(dateien_entfernen, sender=Anhang, dispatch_uid="anhang_dateien_entfernen")


def _abgemeldet(sender, request, user, **kwargs):
    if request is not None and hasattr(request, "session"):
        sitzung_beendet(request.session.session_key)


user_logged_out.connect(_abgemeldet, dispatch_uid="push_abmelden")
