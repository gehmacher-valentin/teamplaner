from django import forms
from django.db.models import Count, Q
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from .models import Bereich, Person


class PersonenAuswahl(forms.ModelChoiceField):
    """Eine Person wählen, mit Tippsuche (data-personenwahl, frontend/src/lib/personenwahl.ts): auswählbare
    Personen inkl. Platzhalter (gekennzeichnet); die aktuell gesetzte bleibt wählbar, auch wenn sie
    archiviert oder ein Systemkonto ist."""

    def __init__(self, *args, aktuell=None, **kwargs):
        qs = Person.objects.auswaehlbar()
        if aktuell is not None:
            qs = Person.objects.filter(pk=aktuell.pk) | qs
        super().__init__(qs.select_related("konto").distinct().order_by("anzeigename"), *args, **kwargs)
        self.widget.attrs["data-personenwahl"] = ""

    def label_from_instance(self, person):
        return f"{person.anzeigename} ({_('Platzhalter')})" if person.ist_platzhalter else person.anzeigename


def _option_mit(option, value, attribut, wert_von):
    instanz = getattr(value, "instance", None)
    if instanz is not None:
        option["attrs"][attribut] = wert_von(instanz)
    return option


class KaestchenMitBereich(forms.CheckboxSelectMultiple):
    """Kästchen einer Personen- oder Kontenauswahl mit ``data-bereich``: daran zeigt lib/personenauswahl.ts
    „über Bereich …“, wenn der Bereich der Person in der Bereichsauswahl daneben gewählt ist."""

    def create_option(self, name, value, *args, **kwargs):
        return _option_mit(super().create_option(name, value, *args, **kwargs), value, "data-bereich",
                           lambda instanz: getattr(instanz, "person", instanz).bereich_id)


class BereichsKaestchen(forms.CheckboxSelectMultiple):
    def create_option(self, name, value, *args, **kwargs):
        return _option_mit(super().create_option(name, value, *args, **kwargs), value, "data-bereich-name",
                           lambda instanz: instanz.name)


class BereichsAuswahl(forms.ModelMultipleChoiceField):
    """Ganze Bereiche freigeben bzw. als Mitglieder wählen (teile/bereichsauswahl.html), je mit der Zahl der
    aktiven Personen (``nur_konten``: nur Personen mit Konto, etwa bei Notizordnern). Gilt dynamisch für alle,
    die gerade im Bereich sind."""

    widget = BereichsKaestchen

    def __init__(self, *args, nur_konten=False, **kwargs):
        bedingung = Q(personen__archiviert_am__isnull=True)
        if nur_konten:
            bedingung &= Q(personen__konto__isnull=False)
        kwargs.setdefault("required", False)
        super().__init__(Bereich.objects.annotate(anzahl=Count("personen", filter=bedingung)), *args, **kwargs)

    def label_from_instance(self, bereich):
        anzahl = ngettext("%(n)s Person", "%(n)s Personen", bereich.anzahl) % {"n": bereich.anzahl}
        return f"{bereich.name} · {anzahl}"
