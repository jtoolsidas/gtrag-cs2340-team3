
from django.shortcuts import render
from datasets.models import Dataset
from datasets.services.vector_store import search_chunks
import unicodedata
import re


def chat_view(request):
    datasets = Dataset.objects.all().order_by("name")
    results = []
    question = ""
    selected_dataset_id = ""
    error_message = ""

    if request.method == "POST":
        question = request.POST.get("question", "").strip()
        selected_dataset_id = request.POST.get("dataset_id", "").strip()

        if not question:
            error_message = "Please enter a question."
        elif not selected_dataset_id:
            error_message = "Please select a dataset."
        else:
            try:
                dataset = Dataset.objects.get(id=selected_dataset_id)
                results = search_chunks(
                    question,
                    limit=3,
                    dataset_id=dataset.id,
                )
                if not results:
                    error_message = (
                        "No indexed document chunks were found for this dataset."
                    )
            except Dataset.DoesNotExist:
                error_message = "The selected dataset does not exist."
            except Exception:
                error_message = (
                    "Something went wrong while searching. Please try again."
                )

    return render(
        request,
        "chatbot/chat.html",
        {
            "datasets": datasets,
            "results": results,
            "question": question,
            "selected_dataset_id": selected_dataset_id,
            "error_message": error_message,
        },
    )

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
