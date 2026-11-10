
import logging

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from datasets.services.vector_store import search_chunks

from .forms import AccuracyTestCaseForm
from .models import AccuracyTestCase, AccuracyTestRun


logger = logging.getLogger(__name__)


@staff_member_required
def accuracy_dashboard(request):
    form = AccuracyTestCaseForm()

    if request.method == "POST":
        action = request.POST.get("action")

        # Create a new test case
        if action == "create":
            form = AccuracyTestCaseForm(request.POST)

            if form.is_valid():
                form.save()
                messages.success(request, "Test case saved.")
                return redirect("accuracy_dashboard")

        # Run the test against the selected dataset
        elif action == "run":
            test_case = get_object_or_404(
                AccuracyTestCase,
                pk=request.POST.get("test_id"),
            )

            try:
                results = search_chunks(
                    test_case.question,
                    limit=3,
                    dataset_id=test_case.dataset_id,
                )

                # Save retrieved evidence for review
                chunks = [
                    {
                        "title": result["title"],
                        "chunk_index": result["chunk_index"],
                        "distance": float(result["distance"]),
                        "content": result["content"],
                    }
                    for result in results
                ]

                test_run = AccuracyTestRun.objects.create(
                    test_case=test_case,
                    retrieved_chunks=chunks,
                )

                return redirect(
                    f"{reverse('accuracy_dashboard')}?run={test_run.id}"
                )

            except Exception:
                logger.exception("Accuracy test retrieval failed")
                messages.error(
                    request,
                    "Unable to retrieve documents for this test.",
                )

        # Save a developer's manual review
        elif action == "review":
            test_run = get_object_or_404(
                AccuracyTestRun,
                pk=request.POST.get("run_id"),
            )

            answer = request.POST.get(
                "actual_answer", ""
            ).strip()

            status = request.POST.get(
                "status", "not_reviewed"
            )

            allowed = {"not_reviewed", "passed", "failed"}

            if status not in allowed:
                messages.error(request, "Invalid review status.")

            elif status in {"passed", "failed"} and not answer:
                messages.error(
                    request,
                    "Enter the actual chatbot answer before grading.",
                )

            else:
                test_run.actual_answer = answer
                test_run.status = status
                test_run.notes = request.POST.get(
                    "notes", ""
                ).strip()
                test_run.save()

                messages.success(request, "Review saved.")

                return redirect(
                    f"{reverse('accuracy_dashboard')}?run={test_run.id}"
                )

    test_cases = (
        AccuracyTestCase.objects
        .select_related("dataset")
        .order_by("-created_at")
    )

    recent_runs = (
        AccuracyTestRun.objects
        .select_related("test_case")
        .order_by("-created_at")[:10]
    )

    selected_run = None
    run_id = request.GET.get("run", "")

    if run_id.isdigit():
        selected_run = (
            AccuracyTestRun.objects
            .select_related("test_case__dataset")
            .filter(pk=run_id)
            .first()
        )

    return render(
        request,
        "chatbot/accuracy_testing.html",
        {
            "form": form,
            "test_cases": test_cases,
            "recent_runs": recent_runs,
            "selected_run": selected_run,
        },
    )
