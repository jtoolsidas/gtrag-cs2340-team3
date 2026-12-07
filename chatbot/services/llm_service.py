
import os
import time
from urllib.parse import quote

import requests


def generate_text(system_prompt, user_prompt):
    model = os.getenv(
        "LLM_MODEL",
        "gemini/gemini-3.5-flash-lite"
    )

    if os.getenv("GEMINI_DIRECT") == "1":
        return generate_gemini_text(model, system_prompt, user_prompt)

    from litellm import completion
    from litellm.exceptions import ServiceUnavailableError, Timeout

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    for attempt in range(2):
        try:
            response = completion(
                model=model,
                messages=messages,
                timeout=90,
            )

            answer = response.choices[0].message.content

            if not isinstance(answer, str) or not answer.strip():
                raise RuntimeError(
                    "The model returned an empty answer."
                )

            return answer.strip()

        except (ServiceUnavailableError, Timeout) as error:
            if attempt == 1:
                raise RuntimeError(
                    "The AI provider took too long to respond "
                    "or is temporarily unavailable. Please try again."
                ) from error

            time.sleep(3)


def generate_gemini_text(model, system_prompt, user_prompt):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is required for direct Gemini requests.")
    if not model.startswith("gemini/") or model == "gemini/":
        raise ValueError("Set LLM_MODEL to a Gemini model when GEMINI_DIRECT is enabled.")

    model_name = quote(model.removeprefix("gemini/"), safe="")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
    }
    for attempt in range(2):
        try:
            response = requests.post(
                url, headers={"x-goog-api-key": api_key}, json=payload, timeout=90,
                allow_redirects=False,
            )
            if response.status_code not in {429, 500, 502, 503, 504}:
                break
        except requests.Timeout:
            if attempt == 1:
                raise
        if attempt == 0:
            time.sleep(3)

    if response.status_code != 200:
        raise RuntimeError(f"Gemini returned HTTP {response.status_code}.")

    candidates = response.json().get("candidates") or []
    if candidates:
        parts = candidates[0].get("content", {}).get("parts", [])
        answer = "".join(
            part.get("text", "") for part in parts if not part.get("thought")
        ).strip()
        if answer:
            return answer
    raise RuntimeError("The model returned an empty answer.")
