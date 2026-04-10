from typing import Protocol


class LLMError(RuntimeError):
    """Raised when LLM response cannot be generated."""


class LLMClient(Protocol):
    def generate_reply(self, *, system_prompt: str, user_prompt: str) -> str: ...


class GroqLLMClient:
    def __init__(self, api_key: str, model: str) -> None:
        try:
            from groq import Groq
        except ImportError as exc:
            raise LLMError("Groq SDK is not installed") from exc

        self._client = Groq(api_key=api_key)
        self._model = model

    def generate_reply(self, *, system_prompt: str, user_prompt: str) -> str:
        try:
            completion = self._client.chat.completions.create(
                model=self._model,
                temperature=0.3,
                max_tokens=120,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
        except Exception as exc:
            raise LLMError("Groq request failed") from exc

        content = completion.choices[0].message.content
        if not content:
            raise LLMError("Groq returned empty content")

        return content.strip()


class NoopLLMClient:
    def generate_reply(self, *, system_prompt: str, user_prompt: str) -> str:
        raise LLMError("No active LLM client")
