import csv
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from datasets.models import Dataset, Document
from datasets.services.calendar_csv_importer import extract_calendar_csv_text
from datasets.services.chunk_service import replace_document_chunks
from datasets.services.text_cleaner import clean_text
from datasets.services.vector_store import index_chunks


CALENDAR_DATA_DIR = Path(__file__).resolve().parents[2] / "data"
CALENDAR_EXPORTS = (
    (
        "Current Academic Calendar  Registrars Office  Georgia Tech.csv",
        "Current Academic Calendar (2026-2027)",
        "2026-2027",
        "https://registrar.gatech.edu/current-academic-calendar",
    ),
    (
        "Future Academic Calendar  Registrars Office  Georgia Tech.csv",
        "Future Academic Calendar (2027-2028)",
        "2027-2028",
        "https://registrar.gatech.edu/future-academic-calendar",
    ),
)


class Command(BaseCommand):
    help = "Import the Registrar's current and future academic calendar CSV exports."

    def handle(self, *args, **options):
        dataset, _ = Dataset.objects.get_or_create(
            name="GT CoC Registration",
            defaults={
                "description": (
                    "Georgia Tech College of Computing registration information."
                )
            },
        )
        failed_exports = []

        for filename, title, academic_year, source_url in CALENDAR_EXPORTS:
            csv_path = CALENDAR_DATA_DIR / filename

            try:
                extracted_text = extract_calendar_csv_text(
                    csv_path,
                    academic_year,
                    source_url,
                )
            except (OSError, ValueError, csv.Error) as error:
                failed_exports.append(filename)
                self.stderr.write(
                    self.style.ERROR(
                        'Failed to read "{}": {}'.format(filename, error)
                    )
                )
                continue

            document = Document.objects.filter(
                dataset=dataset,
                source_type="csv",
                source_url=source_url,
            ).first()
            if document is None:
                document = Document(dataset=dataset)

            document.title = title
            document.source_type = "csv"
            document.source_url = source_url
            document.file = None
            document.extracted_text = clean_text(extracted_text)
            document.status = "processing"
            document.error_message = ""
            document.save()

            try:
                event_chunks = [
                    record
                    for record in document.extracted_text.split("\n\n")
                    if record.startswith("Term:")
                ]
                chunk_count = replace_document_chunks(
                    document,
                    event_chunks,
                )
                index_chunks(document)
            except Exception as error:
                document.status = "failed"
                document.error_message = str(error)
                document.save(update_fields=["status", "error_message"])
                failed_exports.append(filename)
                self.stderr.write(
                    self.style.ERROR(
                        'Failed to index "{}": {}'.format(title, error)
                    )
                )
                continue

            document.status = "indexed"
            document.error_message = ""
            document.save(update_fields=["status", "error_message"])
            self.stdout.write(
                self.style.SUCCESS(
                    '[{}] Indexed "{}" into {} chunks.'.format(
                        dataset.name,
                        title,
                        chunk_count,
                    )
                )
            )

        if failed_exports:
            raise CommandError(
                "{} calendar export(s) failed: {}".format(
                    len(failed_exports),
                    ", ".join(failed_exports),
                )
            )
