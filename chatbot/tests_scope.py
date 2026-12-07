from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from chatbot.services.grounded_response import (
    ANSWERED,
    INSUFFICIENT,
    OUT_OF_SCOPE,
    generate_grounded_response,
)
from chatbot.services.prompt_strategy import INSUFFICIENT_EVIDENCE
from datasets.models import Dataset

CHUNK = {
    "content": "Registration opens Monday.",
    "title": "Registration",
    "document_id": 1,
    "chunk_index": 0,
    "source_url": "",
    "distance": 0.1,
}
HISTORY = [
    {"role": "user", "content": "When does registration open?"},
    {"role": "assistant", "content": "Registration opens Monday."},
]
GEN = "chatbot.services.grounded_response.generate_text"
SEARCH = "chatbot.services.grounded_response.search_chunks"


class ScopeStatusTests(SimpleTestCase):
    @patch(SEARCH)
    @patch(GEN, return_value="OUT_OF_SCOPE")
    def test_off_topic_question_is_out_of_scope(self, gen, search):
        result = generate_grounded_response("Who won the Super Bowl?", 1)

        self.assertEqual(result["status"], OUT_OF_SCOPE)
        self.assertEqual(result["sources"], [])
        search.assert_not_called()

    @patch(SEARCH, return_value=[])
    @patch(GEN, return_value="IN_SCOPE")
    def test_relevant_question_with_no_documents_is_not_out_of_scope(
        self, gen, search
    ):
        result = generate_grounded_response("When does registration open?", 1)

        self.assertEqual(result["status"], INSUFFICIENT)
        self.assertEqual(result["sources"], [])

    @patch(SEARCH, return_value=[CHUNK])
    @patch(GEN, side_effect=["IN_SCOPE", INSUFFICIENT_EVIDENCE])
    def test_model_cannot_support_answer_is_insufficient(self, gen, search):
        result = generate_grounded_response("When does registration open?", 1)

        self.assertEqual(result["status"], INSUFFICIENT)
        self.assertEqual(result["sources"], [])

    @patch(SEARCH, return_value=[CHUNK])
    @patch(GEN, side_effect=["IN_SCOPE", "Registration opens Monday. [1]"])
    def test_supported_question_is_answered_with_sources(self, gen, search):
        result = generate_grounded_response("When does registration open?", 1)

        self.assertEqual(result["status"], ANSWERED)
        self.assertEqual(result["sources"], [CHUNK])
        self.assertEqual(result["answer"], "Registration opens Monday. [1]")

    @patch(SEARCH, return_value=[CHUNK])
    @patch(GEN, side_effect=[RuntimeError("down"), "Registration opens Monday. [1]"])
    def test_classifier_failure_fails_open(self, gen, search):
        result = generate_grounded_response("When does registration open?", 1)

        self.assertEqual(result["status"], ANSWERED)

    @patch(SEARCH, return_value=[])
    @patch(
        GEN,
        side_effect=["When does registration open for juniors?", "IN_SCOPE"],
    )
    def test_scope_check_uses_rewritten_followup(self, gen, search):
        generate_grounded_response("What about juniors?", 1, history=HISTORY)

        scope_call = gen.call_args_list[1]
        self.assertIn(
            "When does registration open for juniors?", scope_call.args[1]
        )


class ScopeViewTests(TestCase):
    def setUp(self):
        self.dataset = Dataset.objects.create(name="Registration")

    @patch("chatbot.views.generate_grounded_response")
    def test_out_of_scope_status_saved_without_error_banner(self, generate):
        generate.return_value = {
            "answer": "That question looks outside what I can help with.",
            "sources": [],
            "intent": "factual",
            "status": "out_of_scope",
        }

        response = self.client.post(
            "/", {"question": "Best pizza in Atlanta?", "dataset_id": self.dataset.id}
        )

        history = self.client.session["chat_history"]
        self.assertEqual(history[1]["status"], "out_of_scope")
        self.assertNotContains(response, "No relevant passages were found")
        self.assertContains(response, "Outside supported scope")