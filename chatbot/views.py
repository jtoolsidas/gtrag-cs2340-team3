
from django.shortcuts import render
from datasets.models import Dataset
from datasets.services.upload_search import search_with_uploaded_documents


def chat_view(request):
    datasets = Dataset.objects.all().order_by("name")
    results = []
    question = ""
    selected_dataset_id = ""
    error_message = ""
    uploaded_files = []

    if request.method == "POST":
        question = request.POST.get("question", "").strip()
        selected_dataset_id = request.POST.get("dataset_id", "").strip()
        uploaded_files = request.FILES.getlist("documents")

        if not question:
            error_message = "Please enter a question."
        elif not selected_dataset_id and not uploaded_files:
            error_message = (
                "Select a dataset or attach a PDF/TXT document to search."
            )
        else:
            try:
                dataset_id = None
                if selected_dataset_id:
                    dataset = Dataset.objects.get(id=selected_dataset_id)
                    dataset_id = dataset.id

                results = search_with_uploaded_documents(
                    question,
                    uploaded_files,
                    limit=3,
                    dataset_id=dataset_id,
                )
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
            "uploaded_files": uploaded_files,
        },
    )
