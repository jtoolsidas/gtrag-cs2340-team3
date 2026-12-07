import logging

from django.shortcuts import render, redirect, get_object_or_404
from django.core.files.storage import default_storage
from django.contrib.admin.views.decorators import staff_member_required
from django.views.decorators.http import require_POST
from .models import Dataset, Document
from .forms import DatasetForm, DocumentForm
from datasets.services.ingestion_service import ingest_document
from datasets.services.vector_store import (
    clear_vector_store,
    delete_dataset_vectors,
)
from django.contrib import messages


logger = logging.getLogger(__name__)


@staff_member_required
def dataset_dashboard(request):
    datasets = Dataset.objects.all().order_by("-updated_at")
    return render(
        request,
        "datasets/dashboard.html",
        {"datasets": datasets},
    )


@staff_member_required
@require_POST
def manage_knowledge_base(request):
    action = request.POST.get("action")

    if action == "clear":
        try:
            clear_vector_store()
        except Exception:
            logger.exception("Failed to clear the chatbot knowledge base")
            messages.error(request, "Could not clear the knowledge base.")
        else:
            messages.success(
                request,
                "The knowledge base was cleared.",
            )
        return redirect("chat")

    if action == "reload":
        try:
            clear_vector_store()
        except Exception:
            logger.exception(
                "Failed to prepare the chatbot knowledge base reload"
            )
            messages.error(request, "Could not clear the index for reloading.")
            return redirect("chat")

        failed_documents = []
        documents = Document.objects.order_by("id")

        for document in documents:
            try:
                document.status = "processing"
                document.save(update_fields=["status"])
                ingest_document(document)
                document.status = "indexed"
                document.error_message = ""
                document.save(update_fields=["status", "error_message"])
            except Exception as error:
                logger.exception(
                    "Failed to reload knowledge-base document %s",
                    document.id,
                )
                document.status = "failed"
                document.error_message = str(error)
                document.save(update_fields=["status", "error_message"])
                failed_documents.append(document.title)

        if failed_documents:
            messages.error(
                request,
                "Reload finished with "
                f"{len(failed_documents)} failed document(s): "
                f'{", ".join(failed_documents)}. '
                "Check their document status for details.",
            )
        else:
            messages.success(
                request,
                f"Knowledge base reloaded from {documents.count()} saved "
                f"document(s).",
            )
        return redirect("chat")

    messages.error(request, "Choose whether to clear or reload the index.")
    return redirect("chat")


@staff_member_required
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


@staff_member_required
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




@staff_member_required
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
