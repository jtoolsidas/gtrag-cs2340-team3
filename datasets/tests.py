from django.test import TestCase
from django.core.management import call_command
from unittest.mock import patch

from datasets.models import Dataset, Document
from datasets.services.ingestion_service import ingest_document
from datasets.services.text_chunker import split_text
from datasets.sources import GT_COC_DATASET_NAME, GT_COC_WEBPAGE_SOURCES


class WebpageIngestionTests(TestCase):
    def setUp(self):
        self.dataset = Dataset.objects.create(name="Test dataset")

    @patch("datasets.services.ingestion_service.index_chunks")
    @patch(
        "datasets.services.ingestion_service.extract_webpage_text",
        return_value="  Registration\tinformation\x00\n\n  ",
    )
    def test_ingest_document_cleans_chunks_and_indexes_page(
        self, extract_webpage_text, index_chunks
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
        extract_webpage_text.assert_called_once_with(document.source_url)
        index_chunks.assert_called_once_with(document)

    @patch(
        "datasets.management.commands.ingest_gt_sources.ingest_document",
        return_value=2,
    )
    def test_command_ingests_configured_sources_without_duplicates(
        self, ingest_document_mock
    ):
        call_command("ingest_gt_sources", verbosity=0)
        call_command("ingest_gt_sources", verbosity=0)

        dataset = Dataset.objects.get(name=GT_COC_DATASET_NAME)
        documents = Document.objects.filter(dataset=dataset)
        self.assertEqual(documents.count(), len(GT_COC_WEBPAGE_SOURCES))
        self.assertEqual(
            set(documents.values_list("source_url", flat=True)),
            {source["url"] for source in GT_COC_WEBPAGE_SOURCES},
        )
        self.assertEqual(
            documents.filter(status="indexed").count(),
            len(GT_COC_WEBPAGE_SOURCES),
        )
        self.assertEqual(
            ingest_document_mock.call_count,
            len(GT_COC_WEBPAGE_SOURCES) * 2,
        )
