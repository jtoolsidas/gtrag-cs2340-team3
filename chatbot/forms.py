
from django import forms
from .models import AccuracyTestCase


class AccuracyTestCaseForm(forms.ModelForm):
    class Meta:
        model = AccuracyTestCase

        fields = [
            "dataset",
            "question",
            "expected_answer",
        ]

        widgets = {
            "question": forms.Textarea(attrs={
                "rows": 3,
                "placeholder": "Enter a test question...",
            }),
            "expected_answer": forms.Textarea(attrs={
                "rows": 3,
                "placeholder": "Enter the expected answer or facts...",
            }),
        }
