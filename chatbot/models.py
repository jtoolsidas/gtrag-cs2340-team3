from django.db import models


class ChatResponseMetric(models.Model):
    class Outcome(models.TextChoices):
        ANSWERED = "answered", "Answered"
        NO_SOURCES = "no_sources", "No relevant sources"
        FAILED = "failed", "Failed"

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    latency_ms = models.PositiveIntegerField()
    outcome = models.CharField(max_length=12, choices=Outcome.choices)

    class Meta:
        verbose_name_plural = "chatbot performance metrics"


class AccuracyTestCase(models.Model):
    dataset = models.ForeignKey(
        "datasets.Dataset",
        on_delete=models.CASCADE,
        related_name="accuracy_tests",
    )
    question = models.TextField()
    expected_answer = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.question[:80]


class AccuracyTestRun(models.Model):
    STATUS_CHOICES = [
        ("not_reviewed", "Not Reviewed"),
        ("passed", "Passed"),
        ("failed", "Failed"),
    ]

    test_case = models.ForeignKey(
        AccuracyTestCase,
        on_delete=models.CASCADE,
        related_name="runs",
    )

    actual_answer = models.TextField(blank=True)

    retrieved_chunks = models.JSONField(
        default=list,
        blank=True,
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="not_reviewed",
    )

    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Test {self.test_case_id}: {self.status}"
