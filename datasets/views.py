from django.shortcuts import render, redirect, get_object_or_404
from django.core.files.storage import default_storage
from .models import Dataset, Document
from .forms import DatasetForm, DocumentForm
from datasets.services.ingestion_service import ingest_document
from datasets.services.vector_store import delete_dataset_vectors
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


def delete_dataset(request, dataset_id):
    dataset = get_object_or_404(Dataset, id=dataset_id)

    if request.method == "POST":
        uploaded_files = [
            document.file.name
            for document in dataset.documents.all()
            if document.file
        ]

        try:
            delete_dataset_vectors(dataset.id)
        except Exception as error:
            messages.error(
                request,
                f'Could not remove the indexed data for "{dataset.name}": {error}',
            )
            return redirect("dataset_dashboard")

        dataset_name = dataset.name
        dataset.delete()

        failed_files = []
        for file_name in uploaded_files:
            try:
                default_storage.delete(file_name)
            except Exception:
                failed_files.append(file_name)

        if failed_files:
            messages.warning(
                request,
                f'"{dataset_name}" was deleted, but '
                f'{len(failed_files)} uploaded file(s) could not be removed '
                "from storage.",
            )
        else:
            messages.success(request, f'"{dataset_name}" was deleted.')
        return redirect("dataset_dashboard")

    return render(
        request,
        "datasets/confirm_delete_dataset.html",
        {"dataset": dataset},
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
