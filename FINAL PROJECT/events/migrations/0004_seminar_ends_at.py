import django.utils.timezone
from django.db import migrations, models


def set_existing_finish_times(apps, schema_editor):
    Seminar = apps.get_model("events", "Seminar")
    from datetime import timedelta

    for seminar in Seminar.objects.all().iterator():
        seminar.ends_at = seminar.starts_at + timedelta(hours=1)
        seminar.save(update_fields=["ends_at"])


class Migration(migrations.Migration):
    dependencies = [
        ("events", "0003_studentprofile_role_studentprofile_role_approved_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="seminar",
            name="ends_at",
            field=models.DateTimeField(
                default=django.utils.timezone.now,
            ),
            preserve_default=False,
        ),
        migrations.RunPython(
            set_existing_finish_times,
            migrations.RunPython.noop,
        ),
    ]
