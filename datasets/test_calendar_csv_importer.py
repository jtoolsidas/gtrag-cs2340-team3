import tempfile
from pathlib import Path
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from datasets.models import Dataset, Document
from datasets.services.calendar_csv_importer import extract_calendar_csv_text


class CalendarCsvImporterTests(TestCase):
    def setUp(self):
        self.dataset = Dataset.objects.create(name="GT CoC Registration")

    def test_extracts_calendar_rows_with_year_and_registration_context(self):
        with tempfile.TemporaryDirectory() as directory:
            csv_path = Path(directory) / "calendar.csv"
            csv_path.write_text(
                '"Date","Semester","Category","Event"\n'
                '"November 2 (Mon) - December 18 (Fri)","Spring",'
                '"Registration","Spring 2027 Phase I Registration"\n',
                encoding="utf-8",
            )

            text = extract_calendar_csv_text(
                csv_path,
                "2026-2027",
                "https://registrar.gatech.edu/current-academic-calendar",
            )

        self.assertIn("Academic year: 2026-2027", text)
        self.assertIn("Term: Spring 2027", text)
        self.assertIn("Semester: Spring", text)
        self.assertIn("November 2 (Mon) - December 18 (Fri)", text)
        self.assertIn("Spring 2027 Phase I Registration", text)

    def test_rejects_csv_missing_required_columns(self):
        with tempfile.TemporaryDirectory() as directory:
            csv_path = Path(directory) / "calendar.csv"
            csv_path.write_text(
                '"Date","Semester","Event"\n'
                '"November 2","Spring","Registration"\n',
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "Category"):
                extract_calendar_csv_text(
                    csv_path,
                    "2026-2027",
                    "https://registrar.gatech.edu/current-academic-calendar",
                )

    @patch("datasets.management.commands.ingest_academic_calendars.index_chunks")
    def test_command_imports_both_exports_idempotently(self, index_chunks):
        with tempfile.TemporaryDirectory() as directory:
            csv_path = Path(directory) / "calendar.csv"
            csv_path.write_text(
                '"Date","Semester","Category","Event"\n'
                '"January 4 (Mon) - 15 (Fri)","Spring",'
                '"Registration","Spring 2027 Phase II Registration"\n'
                '"November 2 (Mon) - December 18 (Fri)","Spring",'
                '"Registration","Spring 2027 Phase I Registration"\n',
                encoding="utf-8",
            )
            export = (
                csv_path.name,
                "Current Academic Calendar (2026-2027)",
                "2026-2027",
                "https://registrar.gatech.edu/current-academic-calendar",
            )
            future_export = (
                csv_path.name,
                "Future Academic Calendar (2027-2028)",
                "2027-2028",
                "https://registrar.gatech.edu/future-academic-calendar",
            )

            with patch(
                "datasets.management.commands.ingest_academic_calendars."
                "CALENDAR_DATA_DIR",
                Path(directory),
            ), patch(
                "datasets.management.commands.ingest_academic_calendars."
                "CALENDAR_EXPORTS",
                (export, future_export),
            ):
                call_command("ingest_academic_calendars", verbosity=0)
                call_command("ingest_academic_calendars", verbosity=0)

        documents = Document.objects.filter(dataset=self.dataset, source_type="csv")
        self.assertEqual(documents.count(), 2)
        for document in documents:
            self.assertEqual(document.status, "indexed")
            self.assertEqual(document.chunks.count(), 2)

        self.assertIn(
            "Spring 2027 Phase II Registration",
            documents.get(source_url=export[3]).extracted_text,
        )
        self.assertIn(
            "Spring 2027 Phase I Registration",
            "\n".join(
                documents.get(source_url=export[3]).chunks.values_list(
                    "content",
                    flat=True,
                )
            ),
        )
        self.assertEqual(index_chunks.call_count, 4)
