from django.shortcuts import render, redirect, get_object_or_404
from .models import Dataset, Document
from .forms import DatasetForm, DocumentForm
from datasets.services.ingestion_service import ingest_document
from django.contrib import messages


def dataset_dashboard(request):
    datasets = Dataset.objects.all().order_by("-updated_at")
    return render(
        request,
        "datasets/dashboard.html",
        {"datasets": datasets},
    )


def create_dataset(request):
    if request.method == "POST":
        form = DatasetForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("dataset_dashboard")
    else:
        form = DatasetForm()

    return render(
        request,
        "datasets/create_dataset.html",
        {"form": form},
    )




def upload_document(request, dataset_id):
    dataset = get_object_or_404(Dataset, id=dataset_id)

    if request.method == "POST":
        form = DocumentForm(request.POST, request.FILES)

        if form.is_valid():
            document = form.save(commit=False)
            document.dataset = dataset
            document.save()

            try:
                document.status = "processing"
                document.save(update_fields=["status"])

                chunk_count = ingest_document(document)

                # Mark document as successfully indexed.
                document.status = "indexed"
                document.error_message = ""
                document.save(
                    update_fields=["status", "error_message"]
                )

                messages.success(
                    request,
                    f'"{document.title}" was successfully processed '
                    f'into {chunk_count} chunks.'
                )

            except Exception as error:
                document.status = "failed"
                document.error_message = str(error)
                document.save(
                    update_fields=["status", "error_message"]
                )

                messages.error(
                    request,
                    f'Could not process "{document.title}": {error}'
                )

            return redirect("dataset_dashboard")

    else:
        form = DocumentForm()

    return render(
        request,
        "datasets/upload_document.html",
        {"form": form, "dataset": dataset},
    )
