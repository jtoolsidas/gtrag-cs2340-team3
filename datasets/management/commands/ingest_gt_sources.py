from django.core.management.base import BaseCommand, CommandError

from datasets.models import Dataset, Document
from datasets.services.ingestion_service import ingest_document
from datasets.sources import GT_COC_DATASET_NAME, GT_COC_WEBPAGE_SOURCES


class Command(BaseCommand):
    help = "Ingest the configured official Georgia Tech College of Computing webpages."

    def handle(self, *args, **options):
        dataset, _ = Dataset.objects.get_or_create(
            name=GT_COC_DATASET_NAME,
            defaults={
                "description": (
                    "Official Georgia Tech College of Computing information "
                    "for registration, curriculum, and research."
                )
            },
        )
        failed_sources = []

        for source in GT_COC_WEBPAGE_SOURCES:
            document, _ = Document.objects.update_or_create(
                dataset=dataset,
                source_type="url",
                source_url=source["url"],
                defaults={
                    "title": source["title"],
                    "file": None,
                    "status": "pending",
                    "error_message": "",
                },
            )
            document.status = "processing"
            document.save(update_fields=["status"])

            try:
                chunk_count = ingest_document(document)
            except Exception as error:
                document.status = "failed"
                document.error_message = str(error)
                document.save(update_fields=["status", "error_message"])
                failed_sources.append(source["url"])
                self.stderr.write(
                    self.style.ERROR(
                        f'Failed to ingest "{source["title"]}": {error}'
                    )
                )
                continue

            document.status = "indexed"
            document.error_message = ""
            document.save(update_fields=["status", "error_message"])
            self.stdout.write(
                self.style.SUCCESS(
                    f'Indexed "{source["title"]}" into {chunk_count} chunks.'
                )
            )

        if failed_sources:
            raise CommandError(
                f"{len(failed_sources)} source(s) failed: "
                + ", ".join(failed_sources)
            )