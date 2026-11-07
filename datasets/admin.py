from django.contrib import admin

# Register your models here.
from django.contrib import admin
from .models import Dataset, Document


class DocumentInline(admin.TabularInline):
    model = Document
    extra = 0


@admin.register(Dataset)
class DatasetAdmin(admin.ModelAdmin):
    list_display = ("name", "created_at", "updated_at")
    search_fields = ("name", "description")
    inlines = [DocumentInline]


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "dataset", "status", "uploaded_at")
    list_filter = ("status", "dataset")
    search_fields = ("title",)

