"""Avvalgi versiya testni topshirish vaqtini bazaga yozmasdi. Bo'sh qolganlariga boshlangan vaqt qo'yiladi."""
from django.db import migrations
from django.db.models import F


def fill(apps, schema_editor):
    apps.get_model("quizzes", "TestAttempt").objects.filter(finished_at__isnull=True).exclude(
        status="in_progress").update(finished_at=F("started_at"))


class Migration(migrations.Migration):
    dependencies = [("quizzes", "0004_test_is_final_exam_test_telegram_group_id_and_more")]
    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
