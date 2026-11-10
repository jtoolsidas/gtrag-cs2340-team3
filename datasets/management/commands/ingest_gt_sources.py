from django.core.management.base import BaseCommand, CommandError

from datasets.models import Dataset, Document
from datasets.services.ingestion_service import ingest_document
from datasets.sources import GT_COC_DATASET_GROUPS


class Command(BaseCommand):
    help = "Ingest the configured Georgia Tech College of Computing webpages into topic datasets."

    def handle(self, *args, **options):
        failed_sources = []

        for group in GT_COC_DATASET_GROUPS:
            dataset, _ = Dataset.objects.get_or_create(
                name=group["name"],
                defaults={"description": group["description"]},
            )

            for source in group["sources"]:
                document = Document.objects.filter(
                    source_type="url",
                    source_url=source["url"],
                ).first()
                if document is None:
                    document = Document(
                        dataset=dataset,
                        source_type="url",
                        source_url=source["url"],
                    )
                document.dataset = dataset
                document.title = source["title"]
                document.file = None
                document.status = "processing"
                document.error_message = ""
                document.save()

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
                        f'[{dataset.name}] Indexed "{source["title"]}" '
                        f"into {chunk_count} chunks."
                    )
                )

        if failed_sources:
            raise CommandError(
                f"{len(failed_sources)} source(s) failed: "
                + ", ".join(failed_sources)
            )