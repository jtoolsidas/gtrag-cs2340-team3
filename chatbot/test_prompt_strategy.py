from unittest.mock import patch

from django.test import SimpleTestCase

from chatbot.services.grounded_response import (
    FALLBACK_ANSWER,
    generate_grounded_response,
)
from chatbot.services.prompt_strategy import (
    CREATIVE,
    EXPLANATION,
    FACTUAL,
    build_system_prompt,
    classify_question_intent,
)


class QuestionIntentTests(SimpleTestCase):
    def test_classifies_explanation_questions(self):
        self.assertEqual(
            classify_question_intent("Explain how course registration works."),
            EXPLANATION,
        )
        self.assertEqual(
            classify_question_intent("Why is an advisor hold required?"),
            EXPLANATION,
        )

    def test_classifies_creative_requests(self):
        self.assertEqual(
            classify_question_intent("Write a poem about registration."),
            CREATIVE,
        )

    def test_defaults_to_factual_lookup(self):
        self.assertEqual(
            classify_question_intent("When does registration open?"),
            FACTUAL,
        )

    def test_prompt_styles_share_grounding_rules(self):
        for intent in (FACTUAL, EXPLANATION, CREATIVE):
            with self.subTest(intent=intent):
                prompt = build_system_prompt(intent)
                self.assertIn("only the provided document passages", prompt)
                self.assertIn(f"Response style ({intent})", prompt)

    def test_rejects_unknown_intent(self):
        with self.assertRaisesMessage(ValueError, "Unsupported question intent"):
            build_system_prompt("unknown")


class GroundedResponseIntentTests(SimpleTestCase):
    @patch("chatbot.services.grounded_response.generate_text", return_value="Answer.")
    @patch(
        "chatbot.services.grounded_response.search_chunks",
        return_value=[
            {"title": "Registration", "content": "Registration opens Monday."}
        ],
    )
    def test_selected_intent_controls_prompt(
        self, search_chunks, generate_text
    ):
        response = generate_grounded_response(
            "Explain when registration opens.",
            dataset_id=1,
        )

        self.assertEqual(response["intent"], EXPLANATION)
        self.assertEqual(response["answer"], "Answer.")
        self.assertEqual(len(response["sources"]), 1)
        self.assertIn(
            "Response style (explanation)",
            generate_text.call_args.args[0],
        )
    @patch("chatbot.services.grounded_response.is_out_of_scope", return_value=False)
    @patch("chatbot.services.grounded_response.generate_text")
    @patch("chatbot.services.grounded_response.search_chunks", return_value=[])
    def test_missing_evidence_keeps_fallback_and_skips_generation(
        self, search_chunks, generate_text, _scope
    ):
        response = generate_grounded_response(
            "Write a poem about registration.",
            dataset_id=1,
        )

        self.assertEqual(response["intent"], CREATIVE)
        self.assertEqual(response["answer"], FALLBACK_ANSWER)
        self.assertEqual(response["sources"], [])
        generate_text.assert_not_called()

    @patch("chatbot.services.grounded_response.generate_text", return_value="INSUFFICIENT_EVIDENCE")
    @patch("chatbot.services.grounded_response.search_chunks")
    def test_populated_dataset_can_lack_evidence(self, search_chunks, generate_text):
        search_chunks.return_value = [
            {"title": "Registration", "content": "Registration opens Monday."}
        ]
        question = "How do I apply to the Barcelona study abroad program?"

        response = generate_grounded_response(question, dataset_id=7)

        search_chunks.assert_called_once_with(question, limit=3, dataset_id=7)
        self.assertIn("INSUFFICIENT_EVIDENCE", generate_text.call_args.args[0])
        self.assertEqual(response["answer"], FALLBACK_ANSWER)
        self.assertEqual(response["sources"], [])
