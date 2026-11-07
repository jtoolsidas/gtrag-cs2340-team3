
import ipaddress
import socket

import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse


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


def extract_webpage_text(url):
    validate_url(url)

    headers = {
        "User-Agent": "DatasetResearchBot/1.0"
    }

    try:
        response = requests.get(
            url,
            headers=headers,
            timeout=10,
            allow_redirects=False,
            stream=True,
        )

        if response.status_code in (301, 302, 303, 307, 308):
            raise ValueError("Redirects are not supported. Please enter the final URL.")

        response.raise_for_status()

        content_type = response.headers.get("Content-Type", "")

        if "text/html" not in content_type.lower():
            raise ValueError("The URL must point to an HTML webpage.")

        content = response.raw.read(2 * 1024 * 1024 + 1)

        if len(content) > 2 * 1024 * 1024:
            raise ValueError("The webpage is larger than the 2 MB limit.")

        response.encoding = response.apparent_encoding or "utf-8"

        soup = BeautifulSoup(content, "html.parser")

        for element in soup([
            "script", "style", "nav", "footer",
            "header", "noscript", "svg"
        ]):
            element.decompose()

        text = soup.get_text(separator=" ", strip=True)

        if not text:
            raise ValueError("No readable text was found on this webpage.")

        return text

    except requests.RequestException:
        raise ValueError("Could not retrieve the webpage. Please check the URL.")
