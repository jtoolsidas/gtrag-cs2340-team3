
from django import forms
from .models import Dataset, Document


class DatasetForm(forms.ModelForm):
    class Meta:
        model = Dataset
        fields = ["name", "description"]


class DocumentForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = ["title", "file"]

    def clean_file(self):
        uploaded_file = self.cleaned_data["file"]

        allowed_extensions = [".pdf", ".txt"]
        extension = "." + uploaded_file.name.rsplit(".", 1)[-1].lower()

        if extension not in allowed_extensions:
            raise forms.ValidationError(
                "Only PDF and TXT files are supported."
            )

        if uploaded_file.size > 10 * 1024 * 1024:
            raise forms.ValidationError(
                "File size must be 10 MB or smaller."
            )

        return uploaded_file
