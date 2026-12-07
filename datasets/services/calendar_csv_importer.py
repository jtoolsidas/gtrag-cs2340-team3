import csv

from datasets.services.text_cleaner import clean_text


REQUIRED_COLUMNS = ("Date", "Semester", "Category", "Event")


def extract_calendar_csv_text(csv_path, academic_year, source_url):
    """Convert a Registrar calendar export into searchable event records."""
    records = []

    with open(csv_path, encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        if not reader.fieldnames:
            raise ValueError("The calendar CSV has no header row.")

        headers = {
            header.strip().casefold(): header
            for header in reader.fieldnames
            if header
        }
        missing_columns = [
            column
            for column in REQUIRED_COLUMNS
            if column.casefold() not in headers
        ]
        if missing_columns:
            raise ValueError(
                "The calendar CSV is missing required columns: "
                + ", ".join(missing_columns)
            )

        for row_number, row in enumerate(reader, start=2):
            values = {
                column: clean_text(row.get(headers[column.casefold()]) or "")
                for column in REQUIRED_COLUMNS
            }

            if not any(values.values()):
                continue

            missing_values = [
                column for column, value in values.items() if not value
            ]
            if missing_values:
                raise ValueError(
                    "Calendar CSV row {} is missing values for: {}".format(
                        row_number,
                        ", ".join(missing_values),
                    )
                )

            semester = values["Semester"].split("-", 1)[0]
            year_start, year_end = academic_year.split("-", 1)
            semester_year = year_end if semester == "Spring" else year_start
            term = "{} {}".format(semester, semester_year)

            records.append(
                "Term: {}; Academic year: {}; Semester: {}; Date: {}; "
                "Category: {}; Event: {}".format(
                    term,
                    academic_year,
                    values["Semester"],
                    values["Date"],
                    values["Category"],
                    values["Event"],
                )
            )

    if not records:
        raise ValueError("The calendar CSV contains no event rows.")

    return (
        "Georgia Tech academic calendar. All times are Eastern Time. "
        "Source: {}\n\n{}".format(source_url, "\n\n".join(records))
    )
