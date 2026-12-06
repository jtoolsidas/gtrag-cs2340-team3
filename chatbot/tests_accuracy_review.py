from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from chatbot.models import AccuracyTestCase, AccuracyTestRun
from datasets.models import Dataset


class AccuracyReviewTests(TestCase):
    @patch("chatbot.testing_views.generate_grounded_response")
    def test_grading_preserves_generated_answer(self, generate):
        self.client.force_login(get_user_model().objects.create_superuser(username="admin"))
        case = AccuracyTestCase.objects.create(
            dataset=Dataset.objects.create(name="Registration"),
            question="When does registration open?",
            expected_answer="Monday.",
        )
        generate.return_value = {"answer": "Tuesday.", "sources": []}
        dashboard = reverse("accuracy_dashboard")
        self.client.post(dashboard, {"action": "run_ai", "test_id": case.pk})
        run = AccuracyTestRun.objects.get(test_case=case)

        response = self.client.post(
            dashboard,
            {
                "action": "review",
                "run_id": run.pk,
                "actual_answer": "Monday.",
                "status": "failed",
                "notes": "Incorrect day.",
            },
        )

        self.assertRedirects(response, f"{dashboard}?run={run.pk}")
        run.refresh_from_db()
        self.assertEqual(run.actual_answer, "Tuesday.")
        self.assertEqual(run.status, "failed")
        self.assertEqual(run.notes, "Incorrect day.")
