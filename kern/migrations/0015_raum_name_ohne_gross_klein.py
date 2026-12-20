"""Raumnamen eindeutig ohne Rücksicht auf Groß-/Kleinschreibung (#146). Vorher werden Namen normalisiert
(Leerzeichen) und Dubletten wie „Halle 1“ / „halle  1“ zusammengeführt: die Aufgaben bekommen den Eintrag mit
der kleinsten Sortierung, die übrigen werden gelöscht."""

import django.db.models.functions.text
from django.db import migrations, models


def dubletten_zusammenfuehren(apps, schema_editor):
    Raum = apps.get_model("kern", "Raum")
    Aufgabe = apps.get_model("projekte", "Aufgabe")
    gruppen = {}
    for raum in Raum.objects.order_by("sortierung", "pk"):
        gruppen.setdefault(" ".join(raum.name.split()).lower(), []).append(raum)
    for bleibt, *weg in gruppen.values():
        for raum in weg:
            Aufgabe.objects.filter(raum=raum).update(raum=bleibt)
            raum.delete()
        name = " ".join(bleibt.name.split())  # erst nach dem Zusammenführen, sonst kollidiert die neue Schreibweise
        if name != bleibt.name:
            bleibt.name = name
            bleibt.save(update_fields=["name"])


class Migration(migrations.Migration):

    dependencies = [
        ("kern", "0014_feier_animation_standard"),
        ("projekte", "0010_textbearbeitung"),
    ]

    operations = [
        # Erst die alte Eindeutigkeit weg, sonst scheitert das Normalisieren an „Halle 1“ neben „Halle  1“
        migrations.AlterField(
            model_name="raum",
            name="name",
            field=models.CharField(max_length=100, verbose_name="Name"),
        ),
        migrations.RunPython(dubletten_zusammenfuehren, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="raum",
            constraint=models.UniqueConstraint(
                django.db.models.functions.text.Lower("name"),
                name="raum_name_eindeutig",
                violation_error_message="Diesen Raum gibt es schon.",
            ),
        ),
    ]
