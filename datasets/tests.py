from django.test import TestCase
from django.core.management import call_command
from django.contrib.auth import get_user_model
from django.urls import reverse
from unittest.mock import patch

from datasets.models import Dataset, Document
from datasets.services.ingestion_service import ingest_document
from datasets.services.text_chunker import split_text
from datasets.services.vector_store import clear_vector_store
from datasets.sources import GT_COC_DATASET_GROUPS


User = get_user_model()


class VectorStoreAdministrationTests(TestCase):
    @patch("datasets.services.vector_store.collection")
    def test_clear_vector_store_deletes_all_indexed_ids(self, collection):
        collection.get.return_value = {"ids": ["chunk-1", "chunk-2"]}

        clear_vector_store()

        collection.get.assert_called_once_with(include=[])
        collection.delete.assert_called_once_with(ids=["chunk-1", "chunk-2"])

    @patch("datasets.services.vector_store.collection")
    def test_clear_vector_store_skips_delete_when_empty(self, collection):
        collection.get.return_value = {"ids": []}

        clear_vector_store()

        collection.delete.assert_not_called()


class WebpageIngestionTests(TestCase):
    def setUp(self):
        self.dataset = Dataset.objects.create(name="Test dataset")

    @patch("datasets.services.ingestion_service.index_chunks")
    @patch(
        "datasets.services.ingestion_service.extract_webpage_data",
        return_value={
            "title": "Registration | Example University",
            "text": "  Registration\tinformation\x00\n\n  ",
        },
    )
    def test_ingest_document_cleans_chunks_and_indexes_page(
        self, extract_webpage_data, index_chunks
    ):
        document = Document.objects.create(
            dataset=self.dataset,
            title="Registration",
            source_type="url",
            source_url="https://example.edu/registration",
        )

        chunk_count = ingest_document(document)

        document.refresh_from_db()
        self.assertEqual(document.extracted_text, "Registration information")
        self.assertEqual(
            list(document.chunks.values_list("content", flat=True)),
            split_text("Registration information"),
        )
        self.assertEqual(chunk_count, document.chunks.count())
        extract_webpage_data.assert_called_once_with(document.source_url)
        self.assertEqual(document.title, "Registration | Example University")

    @patch(
        "datasets.management.commands.ingest_gt_sources.ingest_document",
        return_value=2,
    )
    def test_command_ingests_configured_sources_without_duplicates(
        self, ingest_document_mock
    ):
        legacy_dataset = Dataset.objects.create(
            name="Georgia Tech College of Computing"
        )
        legacy_document = Document.objects.create(
            dataset=legacy_dataset,
            title="Old Registration Title",
            source_type="url",
            source_url="https://www.cc.gatech.edu/undergraduate-registration",
        )

        call_command("ingest_gt_sources", verbosity=0)
        call_command("ingest_gt_sources", verbosity=0)

        configured_sources = {
            group["name"]: group["sources"]
            for group in GT_COC_DATASET_GROUPS
        }
        for dataset_name, sources in configured_sources.items():
            dataset = Dataset.objects.get(name=dataset_name)
            documents = Document.objects.filter(dataset=dataset)
            self.assertEqual(documents.count(), len(sources))
            self.assertEqual(
                set(documents.values_list("source_url", flat=True)),
                {source["url"] for source in sources},
            )
            self.assertEqual(
                documents.filter(status="indexed").count(),
                len(sources),
            )

        self.assertEqual(
            Document.objects.filter(source_type="url").count(),
            sum(len(group["sources"]) for group in GT_COC_DATASET_GROUPS),
        )
        legacy_document.refresh_from_db()
        self.assertEqual(legacy_document.dataset.name, "GT CoC Registration")
        self.assertEqual(
            Document.objects.filter(
                source_url=legacy_document.source_url
            ).count(),
            1,
        )
        self.assertEqual(legacy_dataset.documents.count(), 0)
        self.assertEqual(
            ingest_document_mock.call_count,
            sum(len(group["sources"]) for group in GT_COC_DATASET_GROUPS) * 2,
        )


class DatasetDeletionTests(TestCase):
    def setUp(self):
        self.dataset = Dataset.objects.create(name="Dataset to delete")
        self.document = Document.objects.create(
            dataset=self.dataset,
            title="Registration",
            source_type="url",
            source_url="https://example.edu/registration",
        )

    def test_get_displays_confirmation_without_deleting_dataset(self):
        response = self.client.get(
            "/datasets/{}/delete/".format(self.dataset.id)
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Confirm Delete")
        self.assertTrue(Dataset.objects.filter(id=self.dataset.id).exists())

    @patch("datasets.views.delete_dataset_vectors")
    def test_post_deletes_dataset_documents_and_indexed_vectors(
        self, delete_dataset_vectors_mock
    ):
        response = self.client.post(
            "/datasets/{}/delete/".format(self.dataset.id)
        )

        self.assertRedirects(response, "/datasets/")
        delete_dataset_vectors_mock.assert_called_once_with(self.dataset.id)
        self.assertFalse(Dataset.objects.filter(id=self.dataset.id).exists())
        self.assertFalse(Document.objects.filter(id=self.document.id).exists())

    @patch(
        "datasets.views.delete_dataset_vectors",
        side_effect=RuntimeError("vector store unavailable"),
    )
    def test_vector_store_failure_preserves_dataset(self, delete_vectors_mock):
        response = self.client.post(
            "/datasets/{}/delete/".format(self.dataset.id)
        )

        self.assertRedirects(response, "/datasets/")
        self.assertTrue(Dataset.objects.filter(id=self.dataset.id).exists())
        self.assertTrue(Document.objects.filter(id=self.document.id).exists())


class KnowledgeBaseAdministrationTests(TestCase):
    def setUp(self):
        self.dataset = Dataset.objects.create(name="Knowledge base dataset")
        self.document = Document.objects.create(
            dataset=self.dataset,
            title="Registration",
            source_type="url",
            source_url="https://example.edu/registration",
        )
        self.url = reverse("manage_knowledge_base")
        self.staff = User.objects.create_user(
            username="administrator",
            password="test-password-123",
            is_staff=True,
        )

    def test_controls_are_visible_only_to_superusers(self):
        response = self.client.get(reverse("chat"))
        self.assertNotContains(response, "Knowledge Base Administration")

        self.client.force_login(self.staff)
        response = self.client.get(reverse("chat"))
        self.assertNotContains(response, "Knowledge Base Administration")

        superuser = User.objects.create_superuser(
            username="superuser",
            password="test-password-123",
        )
        self.client.force_login(superuser)
        response = self.client.get(reverse("chat"))
        self.assertContains(response, "Reload Knowledge Base")
        self.assertContains(response, "Clear Knowledge Base")

    def test_non_staff_cannot_manage_knowledge_base(self):
        response = self.client.post(self.url, {"action": "clear"})

        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response.url)

    @patch("datasets.views.clear_vector_store")
    def test_clear_keeps_saved_documents(self, clear_vector_store):
        self.client.force_login(self.staff)

        response = self.client.post(
            self.url,
            {"action": "clear"},
            follow=True,
        )

        self.assertContains(response, "The knowledge base was cleared")
        clear_vector_store.assert_called_once_with()
        self.assertTrue(Document.objects.filter(id=self.document.id).exists())

    @patch("datasets.views.ingest_document")
    @patch("datasets.views.clear_vector_store")
    def test_reload_reprocesses_saved_documents(
        self, clear_vector_store, ingest_document_mock
    ):
        self.client.force_login(self.staff)

        response = self.client.post(
            self.url,
            {"action": "reload"},
            follow=True,
        )

        self.assertContains(response, "Knowledge base reloaded from 1")
        clear_vector_store.assert_called_once_with()
        ingest_document_mock.assert_called_once_with(self.document)
        self.document.refresh_from_db()
        self.assertEqual(self.document.status, "indexed")
        self.assertEqual(self.document.error_message, "")

    @patch(
        "datasets.views.ingest_document",
        side_effect=ValueError("source is unavailable"),
    )
    @patch("datasets.views.clear_vector_store")
    def test_reload_reports_failed_documents(
        self, clear_vector_store, ingest_document_mock
    ):
        self.client.force_login(self.staff)

        response = self.client.post(
            self.url,
            {"action": "reload"},
            follow=True,
        )

        self.assertContains(response, "1 failed document(s): Registration")
        self.document.refresh_from_db()
        self.assertEqual(self.document.status, "failed")
        self.assertEqual(self.document.error_message, "source is unavailable")
