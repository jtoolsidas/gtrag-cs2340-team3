from django.test import TestCase

# Create your tests here.

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from datasets.models import Dataset
from .models import AccuracyTestCase, AccuracyTestRun


User = get_user_model()


class AccuracyDashboardTests(TestCase):

    def setUp(self):
        self.staff = User.objects.create_user(
            username="testdeveloper",
            password="test-password-123",
            is_staff=True,
        )

        self.dataset = Dataset.objects.create(
            name="Test Academic Policies",
        )

        self.client.force_login(self.staff)
        self.url = reverse("accuracy_dashboard")

    def test_dashboard_loads(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Response Accuracy Tester")

    def test_create_test_case(self):
        response = self.client.post(self.url, {
            "action": "create",
            "dataset": self.dataset.id,
            "question": "What is plagiarism?",
            "expected_answer": "Using others' work without credit.",
        })

        self.assertEqual(response.status_code, 302)
        self.assertEqual(AccuracyTestCase.objects.count(), 1)

    @patch("chatbot.testing_views.search_chunks")
    def test_run_retrieves_evidence(self, mock_search):
        test_case = AccuracyTestCase.objects.create(
            dataset=self.dataset,
            question="What is plagiarism?",
            expected_answer="Using others' work without credit.",
        )

        mock_search.return_value = [{
            "title": "Academic Honor Code",
            "chunk_index": 0,
            "distance": 0.2,
            "content": "Plagiarism is academic misconduct.",
        }]

        response = self.client.post(self.url, {
            "action": "run",
            "test_id": test_case.id,
        })

        self.assertEqual(response.status_code, 302)
        mock_search.assert_called_once_with(
            "What is plagiarism?",
            limit=3,
            dataset_id=self.dataset.id,
        )

        test_run = AccuracyTestRun.objects.get(
            test_case=test_case,
        )

        self.assertEqual(
            test_run.retrieved_chunks[0]["title"],
            "Academic Honor Code",
        )
        self.assertEqual(test_run.status, "not_reviewed")

    def test_non_staff_cannot_access_dashboard(self):
        non_staff = User.objects.create_user(
            username="student",
            password="test-password-123",
        )

        self.client.force_login(non_staff)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response.url)
