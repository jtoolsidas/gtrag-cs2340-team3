from django.contrib import admin
from django.db.models import Avg, Count, Max, Q

from .models import ChatResponseMetric


@admin.register(ChatResponseMetric)
class ChatResponseMetricAdmin(admin.ModelAdmin):
    change_list_template = "admin/chatbot/chatresponsemetric/change_list.html"
    list_display = ("created_at", "outcome", "latency_ms")
    list_filter = ("outcome", "created_at")
    ordering = ("-created_at", "-pk")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        response = super().changelist_view(request, extra_context)
        changelist = getattr(response, "context_data", {}).get("cl")
        if changelist is not None:
            summary = changelist.queryset.aggregate(
                attempts=Count("pk"),
                failures=Count("pk", filter=Q(outcome=ChatResponseMetric.Outcome.FAILED)),
                average_ms=Avg("latency_ms"),
                maximum_ms=Max("latency_ms"),
            )
            if summary["attempts"]:
                summary["failure_rate"] = 100 * summary["failures"] / summary["attempts"]
            response.context_data["performance"] = summary
        return response
