from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("quizzes", "0002_test_shuffle_options_test_shuffle_questions"),
    ]

    operations = [
        migrations.AddField(
            model_name="testattempt",
            name="test_snapshot",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
