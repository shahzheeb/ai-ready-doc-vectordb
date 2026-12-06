import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any

from google import genai
from google.genai import types

from app.core.config import settings
from app.services.ai_base import (
    SYSTEM_PROMPT,
    BaseAIService,
    build_augmented_prompt,
    l2_normalize,
    stream_via_queue,
)


class GeminiService(BaseAIService):
    """Wrapper around Google Gen AI SDK (AI Studio) for embeddings and streaming chat."""

    def __init__(self, client=None) -> None:
        self._client = client

    @property
    def client(self):
        if self._client is None:
            if not settings.gemini_api_key:
                raise ValueError("GEMINI_API_KEY is not configured")
            self._client = genai.Client(api_key=settings.gemini_api_key)
        return self._client

    def _embed_text_sync(self, text: str) -> list[float]:
        response = self.client.models.embed_content(
            model=settings.gemini_embedding_model_id,
            contents=text,
            config=types.EmbedContentConfig(
                output_dimensionality=settings.embedding_dimensions,
            ),
        )
        values = list(response.embeddings[0].values)
        return l2_normalize(values)

    async def embed_text(self, text: str) -> list[float]:
        """Generate a 1024-dim L2-normalized embedding via Gemini Embedding API."""
        return await asyncio.to_thread(self._embed_text_sync, text)

    def _build_contents(
        self,
        question: str,
        sources: list[dict[str, Any]],
        history: list[dict[str, str]],
    ) -> list[types.Content]:
        contents: list[types.Content] = []
        for turn in history[-8:]:
            role = turn.get("role")
            content = turn.get("content", "").strip()
            if not content:
                continue
            if role == "user":
                contents.append(
                    types.Content(role="user", parts=[types.Part.from_text(text=content)])
                )
            elif role == "assistant":
                contents.append(
                    types.Content(role="model", parts=[types.Part.from_text(text=content)])
                )

        contents.append(
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=build_augmented_prompt(question, sources))],
            )
        )
        return contents

    async def stream_rag_answer(
        self,
        question: str,
        sources: list[dict[str, Any]],
        history: list[dict[str, str]],
    ) -> AsyncIterator[dict[str, Any]]:
        """Stream response tokens and token usage from Gemini AI Studio."""
        contents = self._build_contents(question, sources, history)

        def _run_stream(emit: Callable[[str, Any], None]) -> None:
            last_usage: dict[str, int] | None = None
            stream = self.client.models.generate_content_stream(
                model=settings.gemini_chat_model_id,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    max_output_tokens=settings.max_output_tokens,
                    temperature=0.2,
                ),
            )
            for chunk in stream:
                if chunk.text:
                    emit("token", {"text": chunk.text})
                if chunk.usage_metadata:
                    last_usage = {
                        "inputTokens": chunk.usage_metadata.prompt_token_count or 0,
                        "outputTokens": chunk.usage_metadata.candidates_token_count or 0,
                        "totalTokens": chunk.usage_metadata.total_token_count or 0,
                    }
            if last_usage is not None:
                emit("metadata", {"usage": last_usage})

        async for event in stream_via_queue(_run_stream):
            yield event


gemini_service = GeminiService()
