
import logging

from django.shortcuts import render
from datasets.models import Dataset
from chatbot.services.grounded_response import generate_grounded_response
from datasets.services.upload_search import search_with_uploaded_documents

logger = logging.getLogger(__name__)


def chat_view(request):
    datasets = Dataset.objects.all().order_by("name")
    results = []
    question = ""
    selected_dataset_id = ""
    error_message = ""
    answer = ""
    uploaded_files = []

    history = request.session.get("chat_history", [])
    previous_dataset_id = request.session.get("chat_dataset_id")

    if request.method == "POST":
        question = request.POST.get("question", "").strip()
        selected_dataset_id = request.POST.get("dataset_id", "").strip()
        uploaded_files = request.FILES.getlist("documents")

        # Start a fresh conversation when the selected dataset changes
        if selected_dataset_id != previous_dataset_id:
            history = []
            request.session["chat_history"] = []
            request.session["chat_dataset_id"] = selected_dataset_id

        if not question:
            error_message = "Please enter a question."

        elif not selected_dataset_id:
            error_message = "Please select a dataset."

        else:
            try:
                dataset = Dataset.objects.get(id=selected_dataset_id)

                response = generate_grounded_response(
                    question=question,
                    dataset_id=dataset.id,
                    history=history,
                )

                answer = response["answer"]
                results = response["sources"]

                # Save this exchange for future follow-up questions
                history = (history + [
                    {"role": "user", "content": question},
                    {"role": "assistant", "content": answer},
                ])[-10:]

                request.session["chat_history"] = history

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
            "history": history,
        },
    )
