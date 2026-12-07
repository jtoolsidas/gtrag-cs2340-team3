from unittest.mock import patch

from django.test import SimpleTestCase

from datasets.services.vector_store import search_chunks


class CalendarSearchTests(SimpleTestCase):
    @patch("datasets.services.vector_store.collection")
    @patch(
        "datasets.services.vector_store.generate_embeddings",
        return_value=[[0.25, 0.75]],
    )
    def test_explicit_semester_and_year_restrict_calendar_results(
        self, generate_embeddings_mock, collection_mock
    ):
        collection_mock.count.return_value = 20
        collection_mock.query.return_value = {
            "documents": [[]],
            "metadatas": [[]],
            "distances": [[]],
        }

        search_chunks(
            "When is spring 2027 registration?",
            limit=3,
            dataset_id=7,
        )

        collection_mock.query.assert_called_once_with(
            query_embeddings=[[0.25, 0.75]],
            n_results=3,
            where={"dataset_id": 7},
            where_document={"$contains": "Term: Spring 2027"},
            include=["documents", "metadatas", "distances"],
        )
        generate_embeddings_mock.assert_called_once_with(
            ["When is spring 2027 registration?"]
        )

    @patch("datasets.services.vector_store.collection")
    @patch(
        "datasets.services.vector_store.generate_embeddings",
        return_value=[[0.25, 0.75]],
    )
    def test_general_question_keeps_existing_unfiltered_search(
        self, generate_embeddings_mock, collection_mock
    ):
        collection_mock.count.return_value = 20
        collection_mock.query.return_value = {
            "documents": [[]],
            "metadatas": [[]],
            "distances": [[]],
        }

        search_chunks("How do I register for classes?", dataset_id=7)

        query_options = collection_mock.query.call_args.kwargs
        self.assertNotIn("where_document", query_options)
        self.assertEqual(query_options["where"], {"dataset_id": 7})
