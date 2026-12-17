from django.db import migrations, models


def keep_one_setting(apps, schema_editor):
    PlatformSetting = apps.get_model("accounts", "PlatformSetting")
    ids = list(PlatformSetting.objects.order_by("pk").values_list("pk", flat=True))
    if len(ids) > 1:
        PlatformSetting.objects.filter(pk__in=ids[1:]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_platformsetting_teachers_own_groups_only"),
    ]

    operations = [
        migrations.RunPython(keep_one_setting, migrations.RunPython.noop),
        migrations.AddField(
            model_name="platformsetting",
            name="singleton",
            field=models.PositiveSmallIntegerField(default=1, editable=False, unique=True),
        ),
    ]
