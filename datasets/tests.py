from django.test import TestCase
from django.core.management import call_command
from unittest.mock import patch

from datasets.models import Dataset, Document
from datasets.services.ingestion_service import ingest_document
from datasets.services.text_chunker import split_text
from datasets.sources import GT_COC_DATASET_GROUPS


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
        elf.assertEqual(document.title, "Registration | Example University")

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
