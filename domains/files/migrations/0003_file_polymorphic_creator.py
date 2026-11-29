import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def migrate_created_by_to_creator(apps, schema_editor):
    File = apps.get_model("files", "File")
    ContentType = apps.get_model("contenttypes", "ContentType")
    app_label, model_name = settings.AUTH_USER_MODEL.split(".")
    user_ct, _ = ContentType.objects.get_or_create(
        app_label=app_label,
        model=model_name.lower(),
    )
    File.objects.filter(created_by_id__isnull=False).update(
        creator_type=user_ct,
        creator_id=models.F("created_by_id"),
    )


def restore_created_by_from_creator(apps, schema_editor):
    File = apps.get_model("files", "File")
    ContentType = apps.get_model("contenttypes", "ContentType")
    app_label, model_name = settings.AUTH_USER_MODEL.split(".")
    user_ct = ContentType.objects.filter(
        app_label=app_label,
        model=model_name.lower(),
    ).first()
    if user_ct is None:
        return
    File.objects.filter(
        creator_type=user_ct,
        creator_id__isnull=False,
    ).update(created_by_id=models.F("creator_id"))


class Migration(migrations.Migration):
    dependencies = [
        ("files", "0002_file_statuses"),
        ("contenttypes", "0002_remove_content_type_name"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="file",
            name="creator_type",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="created_files",
                to="contenttypes.contenttype",
            ),
        ),
        migrations.AddField(
            model_name="file",
            name="creator_id",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AddIndex(
            model_name="file",
            index=models.Index(
                fields=["creator_type", "creator_id"],
                name="files_creator_idx",
            ),
        ),
        migrations.RunPython(
            migrate_created_by_to_creator,
            restore_created_by_from_creator,
        ),
        migrations.RemoveField(
            model_name="file",
            name="created_by",
        ),
    ]
