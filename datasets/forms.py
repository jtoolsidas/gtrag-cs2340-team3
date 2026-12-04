
from django import forms
from .models import Dataset, Document


class DatasetForm(forms.ModelForm):
    class Meta:
        model = Dataset
        fields = ["name", "description"]


class DocumentForm(forms.ModelForm):
    source_type = forms.ChoiceField(
        choices=[
            choice
            for choice in Document.SOURCE_CHOICES
            if choice[0] in ("file", "url")
        ]
    )

    class Meta:
        model = Document
        fields = ["title", "source_type", "file", "source_url"]

    def clean(self):
        cleaned_data = super().clean()

        source_type = cleaned_data.get("source_type")
        uploaded_file = cleaned_data.get("file")
        source_url = cleaned_data.get("source_url")

        if source_type == "file":
            if not uploaded_file:
                self.add_error("file", "Please upload a PDF or TXT file.")

            if uploaded_file:
                extension = uploaded_file.name.split(".")[-1].lower()

                if extension not in ["pdf", "txt"]:
                    self.add_error(
                        "file",
                        "Only PDF and TXT files are supported."
                    )

                if uploaded_file.size > 10 * 1024 * 1024:
                    self.add_error(
                        "file",
                        "File size cannot exceed 10 MB."
                    )

            cleaned_data["source_url"] = ""

        elif source_type == "url":
            if not source_url:
                self.add_error(
                    "source_url",
                    "Please enter a website URL."
                )

            cleaned_data["file"] = None

        return cleaned_data
