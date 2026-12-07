from io import BytesIO
from unittest.mock import patch

from django.test import SimpleTestCase

from datasets.services import webpage_processor


class FakeResponse:
    status_code = 200
    headers = {"Content-Type": "text/html; charset=utf-8"}

    def __init__(self, html):
        self.raw = BytesIO(html.encode("utf-8"))

    def raise_for_status(self):
        pass

    def close(self):
        pass


class WebpageCrawlTests(SimpleTestCase):
    @patch("datasets.services.webpage_processor.validate_url")
    @patch("datasets.services.webpage_processor.requests.get")
    def test_single_page_text_is_returned_without_crawl_annotations(
        self, get_mock, validate_url_mock
    ):
        get_mock.return_value = FakeResponse(
            "<title>Home</title><p>Home content</p>"
        )

        result = webpage_processor.extract_webpage_data(
            "https://example.edu/"
        )

        self.assertEqual(result["title"], "Home")
        self.assertEqual(result["text"], "Home Home content")
        validate_url_mock.assert_called_once_with("https://example.edu/")
        get_mock.assert_called_once()

    @patch("datasets.services.webpage_processor.validate_url")
    @patch("datasets.services.webpage_processor.requests.get")
    def test_crawls_unique_same_origin_links_with_depth_and_page_caps(
        self, get_mock, validate_url_mock
    ):
        root_url = "https://example.edu/start"
        first_url = "https://example.edu/one"
        second_url = "https://example.edu/two"

        pages = {
            root_url: (
                "<title>Start</title><main>Root content</main>"
                '<a href="/one#section">One</a>'
                '<a href="/one">One again</a>'
                '<a href="/two">Two</a>'
                '<a href="/three"></a>'
                '<a href="/nofollow" rel="nofollow"></a>'
                '<a href="https://other.example/page"></a>'
            ),
            first_url: (
                "<title>One</title><main>First linked page</main>"
                '<a href="/deeper"></a>'
            ),
            second_url: "<title>Two</title><main>Second linked page</main>",
        }

        def fake_get(url, **kwargs):
            self.assertTrue(kwargs["stream"])
            self.assertFalse(kwargs["allow_redirects"])
            self.assertEqual(kwargs["timeout"], 10)
            return FakeResponse(pages[url])

        get_mock.side_effect = fake_get

        with patch.object(webpage_processor, "MAX_CRAWL_PAGES", 3), patch.object(
            webpage_processor, "MAX_CRAWL_DEPTH", 1
        ):
            result = webpage_processor.extract_webpage_data(root_url)

        self.assertEqual(
            [call.args[0] for call in get_mock.call_args_list],
            [root_url, first_url, second_url],
        )
        self.assertEqual(validate_url_mock.call_count, 3)
        self.assertEqual(result["title"], "Start")
        self.assertIn("Root content", result["text"])
        self.assertIn("First linked page", result["text"])
        self.assertIn("Second linked page", result["text"])
        self.assertNotIn("External", result["text"])
        self.assertNotIn("Beyond depth limit", result["text"])
        self.assertNotIn("Beyond page limit", result["text"])
