from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from unittest.mock import patch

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
