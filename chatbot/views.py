
import logging

from django.shortcuts import render
from datasets.models import Dataset
from chatbot.services.grounded_response import generate_grounded_response


logger = logging.getLogger(__name__)
from datasets.services.upload_search import search_with_uploaded_documents


def chat_view(request):
    datasets = Dataset.objects.all().order_by("name")
    results = []
    question = ""
    selected_dataset_id = ""
    error_message = ""
    answer = ""
    uploaded_files = []

    if request.method == "POST":
        question = request.POST.get("question", "").strip()
        selected_dataset_id = request.POST.get("dataset_id", "").strip()
        uploaded_files = request.FILES.getlist("documents")

        if not question:
            error_message = "Please enter a question."

        elif not selected_dataset_id:
            error_message = "Please select a dataset."

        else:
            try:
                dataset = Dataset.objects.get(id=selected_dataset_id)

                # Retrieve documents and generate an AI answer
                response = generate_grounded_response(
                    question=question,
                    dataset_id=dataset.id
                )

                answer = response["answer"]
                results = response["sources"]

                if not results:
                    error_message = (
                        "No relevant passages were found in the selected "
                        "dataset or uploaded documents."
                    )

            except Dataset.DoesNotExist:
                error_message = "The selected dataset does not exist."

            except ValueError as error:
                error_message = str(error)
            except Exception:
                logger.exception("Failed to generate chatbot response")
                error_message = (
                    "Something went wrong while generating an answer. "
                    "Please try again."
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
            "answer": answer,
            "uploaded_files": uploaded_files,
        },
    )
