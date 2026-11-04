
from pathlib import Path

from pypdf import PdfReader


def extract_text(file_path):
    """
    Extract text from a PDF or TXT file.

    Args:
        file_path: Path to the uploaded document.

    Returns:
        The extracted text as a string.
    """
    path = Path(file_path)
    extension = path.suffix.lower()

    if extension == ".pdf":
        reader = PdfReader(str(path))
        pages = []

        for page in reader.pages:
            pages.append(page.extract_text() or "")

        text = "\n".join(pages)

    elif extension == ".txt":
        text = path.read_text(encoding="utf-8", errors="replace")

    else:
        raise ValueError(
            "Unsupported file type. Please upload a PDF or TXT file."
        )

    if not text.strip():
        raise ValueError(
            "No readable text was found in this document."
        )

    return text
