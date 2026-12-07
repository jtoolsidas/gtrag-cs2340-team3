import os
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile

# Create your tests here.

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from datasets.models import Dataset
from .models import AccuracyTestCase, AccuracyTestRun


User = get_user_model()


class LLMServiceTests(TestCase):
    @patch("litellm.completion")
    def test_default_model_uses_current_gemini_model(self, completion_mock):
        completion_mock.return_value = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="Grounded answer")
                )
            ]
        )

        with patch.dict(os.environ, {}, clear=True):
            from chatbot.services.llm_service import generate_text

            answer = generate_text("System prompt", "User prompt")

        self.assertEqual(answer, "Grounded answer")
        self.assertEqual(
            completion_mock.call_args.kwargs["model"],
            "gemini/gemini-3.5-flash-lite",
        )

    @patch("chatbot.services.llm_service.requests.post")
    def test_direct_gemini_preserves_system_prompt_and_returns_answer(self, post):
        from chatbot.services.llm_service import generate_text

        post.return_value.status_code = 200
        post.return_value.json.return_value = {
            "candidates": [{"content": {"parts": [
                {"text": "Internal reasoning", "thought": True},
                {"text": "Grounded answer"},
            ]}}],
        }
        with patch.dict(os.environ, {
            "GEMINI_DIRECT": "1",
            "GEMINI_API_KEY": "test-key",
            "LLM_MODEL": "gemini/gemini-3.5-flash-lite",
        }, clear=True):
            answer = generate_text("Use only the sources.", "What is the deadline?")

        self.assertEqual(answer, "Grounded answer")
        self.assertEqual(post.call_args.kwargs["headers"], {"x-goog-api-key": "test-key"})
        self.assertEqual(
            post.call_args.kwargs["json"]["systemInstruction"],
            {"parts": [{"text": "Use only the sources."}]},
        )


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
from datasets.models import Dataset, Document
from datasets.services.upload_search import search_with_uploaded_documents


class UploadedDocumentSearchTests(TestCase):
    @patch(
        "datasets.services.upload_search.generate_embeddings",
        return_value=[[1.0, 0.0], [0.8, 0.6]],
    )
    def test_uploaded_text_is_cleaned_and_searched_without_persistence(
        self, generate_embeddings
    ):
        uploaded_file = SimpleUploadedFile(
            "course-info.txt",
            b"  Course\tregistration\x00 information  ",
            content_type="text/plain",
        )

        results = search_with_uploaded_documents(
            "How do I register?",
            [uploaded_file],
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["title"], "course-info.txt")
        self.assertEqual(
            results[0]["content"],
            "Course registration information",
        )
        self.assertTrue(results[0]["temporary_upload"])
        self.assertEqual(Dataset.objects.count(), 0)
        self.assertEqual(Document.objects.count(), 0)
        generate_embeddings.assert_called_once()

    def test_upload_rejects_unsupported_file_types(self):
        uploaded_file = SimpleUploadedFile(
            "notes.docx",
            b"not supported",
            content_type="application/octet-stream",
        )

        with self.assertRaisesMessage(ValueError, "is not supported"):
            search_with_uploaded_documents("question", [uploaded_file])

        self.assertEqual(Document.objects.count(), 0)

    @patch(
        "chatbot.views.search_with_uploaded_documents",
        return_value=[
            {
                "title": "course-info.txt",
                "content": "Course registration information",
                "chunk_index": 0,
                "distance": 0.2,
                "temporary_upload": True,
                "source_url": "",
            }
        ],
    )
    def test_chat_accepts_upload_without_a_saved_dataset(
        self, search_with_uploads
    ):
        uploaded_file = SimpleUploadedFile(
            "course-info.txt",
            b"Course registration information",
            content_type="text/plain",
        )

        response = self.client.post(
            "/",
            {
                "question": "How do I register?",
                "dataset_id": "",
                "documents": uploaded_file,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Course registration information")
        search_with_uploads.assert_called_once()
        self.assertIsNone(search_with_uploads.call_args.kwargs["dataset_id"])
        self.assertEqual(Document.objects.count(), 0)
