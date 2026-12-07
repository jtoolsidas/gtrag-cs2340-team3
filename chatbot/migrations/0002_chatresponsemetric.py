from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("chatbot", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="ChatResponseMetric",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("latency_ms", models.PositiveIntegerField()),
                ("outcome", models.CharField(
                    choices=[
                        ("answered", "Answered"),
                        ("no_sources", "No relevant sources"),
                        ("failed", "Failed"),
                    ],
                    max_length=12,
                )),
            ],
            options={"verbose_name_plural": "chatbot performance metrics"},
        ),
    ]
