from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from chatbot.models import ChatResponseMetric
from datasets.models import Dataset


class ChatPerformanceTests(TestCase):
    def setUp(self):
        self.dataset = Dataset.objects.create(name="Registration")
        self.chat_url = reverse("chat")

    @patch("chatbot.views.perf_counter", side_effect=[0, 0.02, 0, 0.04, 0, 0.06])
    @patch("chatbot.views.generate_grounded_response")
    def test_records_answered_no_sources_and_failed_responses(self, generate, clock):
        generate.side_effect = [
            {"answer": "Monday", "sources": [{"title": "Registration"}]},
            {"answer": "No evidence", "sources": []},
            RuntimeError("Provider unavailable"),
        ]
        for _ in range(3):
            response = self.client.post(
                self.chat_url, {"question": "When?", "dataset_id": self.dataset.pk}
            )
            self.assertEqual(response.status_code, 200)

        metrics = ChatResponseMetric.objects.order_by("pk")
        self.assertEqual(
            list(metrics.values_list("outcome", flat=True)),
            ["answered", "no_sources", "failed"],
        )
        self.assertEqual(list(metrics.values_list("latency_ms", flat=True)), [20, 40, 60])

    def test_skips_page_loads_and_invalid_submissions(self):
        self.client.get(self.chat_url)
        self.client.post(self.chat_url, {"question": "", "dataset_id": self.dataset.pk})
        self.client.post(self.chat_url, {"action": "new_chat"})
        self.assertFalse(ChatResponseMetric.objects.exists())

    def test_dashboard_requires_staff_and_summarizes_matching_records(self):
        dashboard = reverse("admin:chatbot_chatresponsemetric_changelist")
        users = get_user_model()
        self.client.force_login(users.objects.create_user(username="student"))
        self.assertEqual(self.client.get(dashboard).status_code, 302)
        self.client.force_login(users.objects.create_superuser(username="admin"))
        ChatResponseMetric.objects.create(latency_ms=20, outcome="answered")
        ChatResponseMetric.objects.create(latency_ms=40, outcome="failed")

        response = self.client.get(dashboard)
        self.assertContains(response, "Average response generation time")
        self.assertEqual(
            response.context["performance"],
            {
                "attempts": 2,
                "failures": 1,
                "average_ms": 30,
                "maximum_ms": 40,
                "failure_rate": 50,
            },
        )
        filtered = self.client.get(dashboard, {"outcome__exact": "failed"})
        self.assertEqual(filtered.context["performance"]["failure_rate"], 100)
