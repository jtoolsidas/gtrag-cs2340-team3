import os
import time
from types import SimpleNamespace

from datasets.services.api_providers import ProviderUnavailable, post_json


def completion(model, messages, timeout=90):
    """Minimal replacement for litellm.completion (OpenAI-compatible APIs)."""
    data = post_json(
        model,
        "chat/completions",
        {"messages": messages},
        timeout,
    )
    content = data["choices"][0]["message"].get("content")

    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def generate_text(system_prompt, user_prompt):
    model = os.getenv(
        "LLM_MODEL",
        "gemini/gemini-3.5-flash-lite"
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    for attempt in range(2):
        try:
            response = completion(
                model=model,
                messages=messages,
                timeout=120,
            )

            answer = response.choices[0].message.content

            if not isinstance(answer, str) or not answer.strip():
                raise RuntimeError(
                    "The model returned an empty answer."
                )

            return answer.strip()

        except ProviderUnavailable as error:
            if attempt == 1:
                raise RuntimeError(
                    "The AI provider took too long to respond "
                    "or is temporarily unavailable. Please try again."
                ) from error

            time.sleep(3)