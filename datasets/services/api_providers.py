"""Small shared helper for OpenAI-compatible HTTP APIs (replaces litellm)."""

import os

import requests

# "provider/model" prefixes -> (base URL, environment variable holding the key)
PROVIDERS = {
    "gemini": (
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "GEMINI_API_KEY",
    ),
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY"),
    "deepseek": ("https://api.deepseek.com", "DEEPSEEK_API_KEY"),
    "xai": ("https://api.x.ai/v1", "XAI_API_KEY"),
}

RETRY_STATUS_CODES = {429, 500, 502, 503, 504}


class ProviderUnavailable(Exception):
    """Timeout, rate limit, or temporary server error from the provider."""


def split_model(model):
    """'gemini/gemini-flash' -> ('gemini', 'gemini-flash'). Default: openai."""
    if "/" in model:
        provider, name = model.split("/", 1)
        if provider in PROVIDERS:
            return provider, name
    return "openai", model


def post_json(model, path, payload, timeout):
    """POST to the provider for `model`; returns the decoded JSON body."""
    provider, model_name = split_model(model)
    base_url, key_name = PROVIDERS[provider]
    api_key = os.getenv(key_name, "")

    if not api_key:
        raise RuntimeError(
            "{} is not set. Add it to your environment or .env file.".format(
                key_name
            )
        )

    try:
        response = requests.post(
            "{}/{}".format(base_url, path),
            headers={"Authorization": "Bearer {}".format(api_key)},
            json=dict(payload, model=model_name),
            timeout=timeout,
        )
    except (requests.Timeout, requests.ConnectionError) as error:
        raise ProviderUnavailable(str(type(error).__name__)) from error

    if response.status_code in RETRY_STATUS_CODES:
        raise ProviderUnavailable("HTTP {}".format(response.status_code))

    if not response.ok:
        raise RuntimeError(
            "The AI provider rejected the request (HTTP {}): {}".format(
                response.status_code, response.text[:300]
            )
        )

    return response.json()