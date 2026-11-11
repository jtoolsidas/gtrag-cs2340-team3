
import os
import time

from litellm import completion
from litellm.exceptions import ServiceUnavailableError


def generate_text(system_prompt, user_prompt):
    model = os.getenv(
        "LLM_MODEL",
        "gemini/gemini-3.8-flash"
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
                timeout=30,
            )


            answer = response.choices[0].message.content

            if not isinstance(answer, str) or not answer.strip():
                raise RuntimeError("The model returned an empty answer.")

            return answer.strip()

        except ServiceUnavailableError as error:
            if attempt == 1:
                raise RuntimeError(
                    "The AI provider is temporarily unavailable. "
                    "Please try again later."
                ) from error

            time.sleep(3)
