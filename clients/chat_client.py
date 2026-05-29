from __future__ import annotations

from openai import AsyncOpenAI

from config.settings import Settings


class ChatClient:
    """
    Thin async wrapper around the OpenAI SDK pointed at xAI's base URL.
    Used for the summarization steps — not for the real-time voice session.
    """

    def __init__(self, settings: Settings):
        self._client = AsyncOpenAI(
            api_key=settings.xai_api_key,
            base_url=settings.xai_base_url,
        )
        self._default_model = settings.chat_model

    async def complete(
        self,
        messages: list[dict],
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ) -> str:
        """Return the text content of the first choice."""
        response = await self._client.chat.completions.create(
            model=model or self._default_model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content or ""
