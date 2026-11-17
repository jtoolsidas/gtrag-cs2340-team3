from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from chatbot.services.grounded_response import (
    generate_grounded_response,
    rewrite_followup,
)
from datasets.models import Dataset


HISTORY = [
    {"role": "user", "content": "When does registration open?"},
    {"role": "assistant", "content": "Registration opens Monday."},
]


class RewriteFollowupTests(SimpleTestCase):
    @patch("chatbot.services.grounded_response.generate_text")
    def test_no_history_returns_question_unchanged(self, generate_text):
        result = rewrite_followup("When does registration open?", [])

        self.assertEqual(result, "When does registration open?")
        generate_text.assert_not_called()

    @patch(
        "chatbot.services.grounded_response.generate_text",
        return_value="When does registration open for juniors?",
    )
    def test_followup_is_rewritten_as_standalone_question(self, generate_text):
        result = rewrite_followup("What about juniors?", HISTORY)

        self.assertEqual(result, "When does registration open for juniors?")
        generate_text.assert_called_once()

    @patch(
        "chatbot.services.grounded_response.generate_text",
        side_effect=RuntimeError("provider down"),
    )
    def test_rewrite_failure_falls_back_to_original_question(self, generate_text):
        result = rewrite_followup("What about juniors?", HISTORY)

        self.assertEqual(result, "What about juniors?")


class FollowUpRetrievalTests(SimpleTestCase):
    @patch(
        "chatbot.services.grounded_response.generate_text",
        return_value="When does registration open for juniors?",
    )
    @patch("chatbot.services.grounded_response.search_chunks", return_value=[])
    def test_search_uses_the_rewritten_question(
        self, search_chunks, generate_text
    ):
        generate_grounded_response(
            "What about juniors?", dataset_id=1, history=HISTORY
        )

        self.assertEqual(
            search_chunks.call_args.args[0],
            "When does registration open for juniors?",
        )


class ChatHistoryViewTests(TestCase):
    def setUp(self):
        self.dataset = Dataset.objects.create(name="Registration")
        self.other_dataset = Dataset.objects.create(name="Advising")
        self.response = {
            "answer": "Registration opens Monday.",
            "sources": [
                {
                    "title": "Registration",
                    "content": "Registration opens Monday.",
                    "chunk_index": 0,
                    "distance": 0.1,
                    "source_url": "",
                }
            ],
            "intent": "factual",
        }

    def ask(self, question, dataset):
        return self.client.post(
            "/", {"question": question, "dataset_id": dataset.id}
        )

    @patch("chatbot.views.generate_grounded_response")
    def test_exchange_is_saved_to_session(self, generate):
        generate.return_value = self.response

        self.ask("When does registration open?", self.dataset)

        history = self.client.session["chat_history"]
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["role"], "user")
        self.assertEqual(history[1]["content"], "Registration opens Monday.")

    @patch("chatbot.views.generate_grounded_response")
    def test_followup_receives_previous_messages(self, generate):
        generate.return_value = self.response

        self.ask("When does registration open?", self.dataset)
        self.ask("What about juniors?", self.dataset)

        history_sent = generate.call_args.kwargs["history"]
        self.assertEqual(len(history_sent), 2)
        self.assertEqual(
            history_sent[0]["content"], "When does registration open?"
        )

    @patch("chatbot.views.generate_grounded_response")
    def test_new_chat_clears_history(self, generate):
        generate.return_value = self.response

        self.ask("When does registration open?", self.dataset)
        self.client.post("/", {"action": "new_chat"})

        self.assertNotIn("chat_history", self.client.session)
        self.assertEqual(
            self.client.session["chat_dataset_id"], str(self.dataset.id)
        )

    @patch("chatbot.views.generate_grounded_response")
    def test_changing_dataset_starts_new_conversation(self, generate):
        generate.return_value = self.response

        self.ask("When does registration open?", self.dataset)
        self.ask("Who are the advisors?", self.other_dataset)

        self.assertEqual(generate.call_args.kwargs["history"], [])