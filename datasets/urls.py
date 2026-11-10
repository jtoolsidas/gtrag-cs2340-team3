
from django.urls import path
from . import views

urlpatterns = [
    path("", views.dataset_dashboard, name="dataset_dashboard"),
    path("create/", views.create_dataset, name="create_dataset"),
    path(
        "<int:dataset_id>/delete/",
        views.delete_dataset,
        name="delete_dataset",
    ),
    path(
        "<int:dataset_id>/upload/",
        views.upload_document,
        name="upload_document",
    ),
]
