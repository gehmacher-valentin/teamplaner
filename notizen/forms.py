from django import forms
from django.utils.translation import gettext_lazy as _

from kern.forms import BereichsAuswahl, KaestchenMitBereich
from kern.models import Konto, Person

from . import rechte
from .models import Ordner


class KontenAuswahl(forms.ModelMultipleChoiceField):
    """Kästchenliste mit Suche (teile/personenauswahl.html)."""

    widget = KaestchenMitBereich

    def label_from_instance(self, konto):
        return f"{konto.person.anzeigename} · {konto.person.bereich}"


class OrdnerForm(forms.ModelForm):
    class Meta:
        model = Ordner
        fields = ["name", "bereiche", "mitglieder"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        konten = Konto.objects.filter(person__in=Person.objects.auswaehlbar())
        if self.instance.pk:
            konten = (konten | self.instance.mitglieder.all()).distinct()
        self.fields["mitglieder"] = KontenAuswahl(
            konten.select_related("person__bereich").order_by("person__anzeigename"), required=False,
            label=_("Freigegeben für"),
        )
        self.fields["bereiche"] = BereichsAuswahl(
            nur_konten=True, label=_("Freigegeben für Bereiche"),
            help_text=_("Gilt für alle, die gerade im Bereich sind, auch für später aufgenommene."),
        )

    def clean(self):
        """Ein bestehender Ordner behält mindestens ein Konto, das ihn verwalten kann (#140). Sonst existierte er
        mit allen Notizen weiter, aber niemand außer Admins sähe ihn, und niemand könnte ihn löschen. Neue
        Ordner nicht: wer anlegt, wird immer selbst Mitglied (notizen.views.ordner_bearbeiten)."""
        daten = super().clean()
        if self.instance.pk and "mitglieder" in daten and "bereiche" in daten:
            if not rechte.verwaltende_konten(daten["mitglieder"], daten["bereiche"]):
                raise forms.ValidationError(_("Mindestens eine Person, die den Ordner verwalten darf, muss Zugriff "
                                              "behalten. Um den Ordner aufzulösen, löschen Sie ihn."))
        return daten
