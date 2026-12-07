
import os
import time

from litellm import completion
from litellm.exceptions import ServiceUnavailableError, Timeout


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
