import ipaddress
import logging
import socket
from collections import deque
from urllib.parse import urldefrag, urljoin, urlparse, urlunparse

import requests
from bs4 import BeautifulSoup


logger = logging.getLogger(__name__)

MAX_CRAWL_PAGES = 10
MAX_CRAWL_DEPTH = 2
MAX_PAGE_BYTES = 2 * 1024 * 1024


def validate_url(url):
    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only HTTP and HTTPS URLs are supported.")

    if not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Please enter a valid public website URL.")

    hostname = parsed.hostname

    try:
        addresses = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        raise ValueError("Could not find this website.")

    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])

        if not ip.is_global:
            raise ValueError("Private or local website addresses are not allowed.")


def _origin(url):
    parsed = urlparse(url)
    port = parsed.port
    if port is None:
        port = 443 if parsed.scheme.lower() == "https" else 80

    return parsed.scheme.lower(), (parsed.hostname or "").lower(), port


def _canonicalize_url(url):
    url = urldefrag(url).url
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    hostname = (parsed.hostname or "").lower()

    if ":" in hostname:
        hostname = "[{}]".format(hostname)

    port = parsed.port
    default_port = 443 if scheme == "https" else 80
    user_info = ""
    if parsed.username is not None:
        user_info = parsed.username
        if parsed.password is not None:
            user_info += ":{}".format(parsed.password)
        user_info += "@"

    netloc = "{}{}".format(user_info, hostname)
    if port is not None and port != default_port:
        netloc = "{}:{}".format(netloc, port)

    return urlunparse((
        scheme,
        netloc,
        parsed.path,
        parsed.params,
        parsed.query,
        "",
    ))


def _extract_page(url):
    validate_url(url)

    headers = {
        "User-Agent": "DatasetResearchBot/1.0"
    }

    response = None
    try:
        response = requests.get(
            url,
            headers=headers,
            timeout=10,
            allow_redirects=False,
            stream=True,
        )

        if response.status_code in (301, 302, 303, 307, 308):
            raise ValueError(
                "Redirects are not supported. Please enter the final URL."
            )

        response.raise_for_status()

        content_type = response.headers.get("Content-Type", "")

        if "text/html" not in content_type.lower():
            raise ValueError("The URL must point to an HTML webpage.")

        content = response.raw.read(MAX_PAGE_BYTES + 1)

        if len(content) > MAX_PAGE_BYTES:
            raise ValueError("The webpage is larger than the 2 MB limit.")

        soup = BeautifulSoup(content, "html.parser")

        # Extract the page title BEFORE removing HTML elements.
        title = ""

        if soup.title:
            title = soup.title.get_text(" ", strip=True)

        # Fall back to Open Graph title if the HTML title is missing.
        if not title:
            og_title = soup.find("meta", property="og:title")
            if og_title:
                title = og_title.get("content", "").strip()

        # Fall back to the first heading if necessary.
        if not title:
            heading = soup.find("h1")
            if heading:
                title = heading.get_text(" ", strip=True)

        # Final fallback.
        if not title:
            title = urlparse(url).hostname or "Untitled Source"

        links = [
            anchor.get("href")
            for anchor in soup.find_all("a", href=True)
            if "nofollow" not in [
                relation.lower()
                for relation in anchor.get("rel", [])
            ]
        ]

        # Remove elements that don't contain useful document content.
        for element in soup([
            "script", "style", "nav", "footer",
            "header", "noscript", "svg"
        ]):
            element.decompose()

        text = soup.get_text(separator=" ", strip=True)

        if not text:
            raise ValueError("No readable text was found on this webpage.")

        return {
            "title": title,
            "text": text,
            "links": links,
        }

    except requests.RequestException as error:
        raise ValueError(
            "Could not retrieve the webpage. Please check the URL."
        ) from error
    finally:
        if response is not None:
            response.close()


def extract_webpage_data(url):
    """Extract readable text from a page and a bounded set of linked pages."""
    root_url = _canonicalize_url(url)
    root_origin = _origin(root_url)
    pending = deque([(root_url, 0)])
    queued_urls = {root_url}
    pages = []
    attempted_pages = 0

    while pending and attempted_pages < MAX_CRAWL_PAGES:
        page_url, depth = pending.popleft()
        attempted_pages += 1

        try:
            page = _extract_page(page_url)
        except ValueError as error:
            if not pages:
                raise

            logger.warning("Skipping linked webpage: %s", error)
            continue

        pages.append({
            "url": page_url,
            "title": page["title"],
            "text": page["text"],
        })

        if depth >= MAX_CRAWL_DEPTH:
            continue

        for href in page["links"]:
            if not href:
                continue

            try:
                candidate_url = _canonicalize_url(
                    urljoin(page_url, href)
                )
                candidate_origin = _origin(candidate_url)
            except ValueError:
                continue

            if candidate_url in queued_urls:
                continue

            if candidate_origin != root_origin:
                continue

            queued_urls.add(candidate_url)
            pending.append((candidate_url, depth + 1))

            if len(queued_urls) >= MAX_CRAWL_PAGES:
                break

    root_page = pages[0]
    if len(pages) == 1:
        combined_text = root_page["text"]
    else:
        combined_text = "\n\n".join(
            "[Page: {}]\nSource: {}\n{}".format(
                page["title"],
                page["url"],
                page["text"],
            )
            for page in pages
        )

    return {
        "title": root_page["title"],
        "text": combined_text,
    }


def extract_webpage_text(url):
    """Preserve compatibility with code that only needs webpage text."""
    return extract_webpage_data(url)["text"]
