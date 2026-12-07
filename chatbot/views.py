import logging
from time import perf_counter

from django.db import DatabaseError
from django.shortcuts import redirect, render

from chatbot.models import ChatResponseMetric
from chatbot.services.grounded_response import generate_grounded_response
from datasets.models import Dataset


logger = logging.getLogger(__name__)

# Max stored messages per conversation (user + assistant)
HISTORY_LIMIT = 10


def generate_monitored_response(
    question, dataset_id, history, uploaded_files=None
):
    started = perf_counter()
    outcome = ChatResponseMetric.Outcome.FAILED
    try:
        response = generate_grounded_response(
            question=question,
            dataset_id=dataset_id,
            history=history,
            uploaded_files=uploaded_files,
        )
        if response["sources"]:
            outcome = ChatResponseMetric.Outcome.ANSWERED
        else:
            outcome = ChatResponseMetric.Outcome.NO_SOURCES
        return response
    finally:
        try:
            ChatResponseMetric.objects.create(
                latency_ms=round((perf_counter() - started) * 1000),
                outcome=outcome,
            )
        except DatabaseError:
            logger.exception("Failed to record chatbot performance metric")


def chat_view(request):
    datasets = Dataset.objects.all().order_by("name")
    results = []
    question = ""
    error_message = ""
    answer = ""
    uploaded_files = []

    # Conversation so far, kept in the Django session
    history = request.session.get("chat_history", [])

    # Keep the dataset selected between messages
    selected_dataset_id = request.session.get("chat_dataset_id", "")

    if request.method == "POST":

        # "New chat" button: clear the conversation (dataset stays selected)
        if request.POST.get("action") == "new_chat":
            request.session.pop("chat_history", None)
            return redirect("chat")

        question = request.POST.get("question", "").strip()
        selected_dataset_id = request.POST.get("dataset_id", "").strip()
        uploaded_files = request.FILES.getlist("documents")

        if not question:
            error_message = "Please enter a question."

        elif not selected_dataset_id and not uploaded_files:
            error_message = "Please select a dataset or upload a PDF/TXT document."

        else:
            try:
                dataset = (
                    Dataset.objects.get(id=selected_dataset_id)
                    if selected_dataset_id
                    else None
                )

                # A different dataset means a new conversation
                if request.session.get("chat_dataset_id") != selected_dataset_id:
                    history = []

                # Retrieve documents and generate an AI answer
                response = generate_monitored_response(
                    question=question,
                    dataset_id=dataset.id if dataset else None,
                    history=history,
                    uploaded_files=uploaded_files,
                )

                answer = response["answer"]
                results = response["sources"]
                status = response.get("status", "answered")

                # Save this exchange so the next question can build on it
                history = (history + [
                    {"role": "user", "content": question},
                    {"role": "assistant", "content": answer, "status": status},
                ])[-HISTORY_LIMIT:]
                request.session["chat_history"] = history
                request.session["chat_dataset_id"] = selected_dataset_id

                # Clear the input box for the next question
                question = ""

                if not results and status == "answered":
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
