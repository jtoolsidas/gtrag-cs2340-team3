import unicodedata
import re

def clean_text(text):
    # normalize special chars (like accent marks, roman numerals, symbols, etc.)
    text = unicodedata.normalize("NFKC", text)
    # replace null characters with empty string
    text = text.replace("\x00", "")
    # replace back to back spaces and tabs with one space
    text = re.sub(r"[ \t]+", " ", text)
    # replace >= 3 newline characters with two newline characters
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()