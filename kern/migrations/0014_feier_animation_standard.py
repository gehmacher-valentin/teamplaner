from django.db import migrations, models


def alle_konten_feiern(apps, schema_editor):
    """Einmalig: Feieranimation für alle bestehenden Konten an (#130)."""
    apps.get_model("kern", "Konto").objects.update(feier_animation=True)


class Migration(migrations.Migration):

    dependencies = [
        ("kern", "0013_konto_push_einstellungen"),
    ]

    operations = [
        migrations.AddField(
            model_name="systemeinstellungen",
            name="feier_animation_standard",
            field=models.BooleanField(default=True, verbose_name="Feieranimation für neue Konten"),
        ),
        migrations.AlterField(
            model_name="konto",
            name="feier_animation",
            field=models.BooleanField(default=True, verbose_name="Feieranimation beim Abhaken"),
        ),
        migrations.RunPython(alle_konten_feiern, migrations.RunPython.noop),
    ]
