import asyncio
import json
from collections.abc import AsyncIterator, Callable
from typing import Any

from app.core.aws import get_bedrock_runtime_client
from app.core.config import settings
from app.services.ai_base import (
    SYSTEM_PROMPT,
    BaseAIService,
    build_augmented_prompt,
    stream_via_queue,
)


class BedrockService(BaseAIService):
    """Wrapper around Amazon Bedrock Runtime for embeddings and ConverseStream RAG."""

    def __init__(self, runtime_client=None) -> None:
        self._client = runtime_client

    @property
    def client(self):
        return self._client or get_bedrock_runtime_client()

    def _embed_text_sync(self, text: str) -> list[float]:
        payload = {
            "inputText": text,
            "dimensions": settings.bedrock_embedding_dimensions,
            "normalize": True,
        }
        response = self.client.invoke_model(
            modelId=settings.bedrock_embedding_model_id,
            contentType="application/json",
            accept="application/json",
            body=json.dumps(payload),
        )
        body = response["body"]
        try:
            parsed = json.loads(body.read())
        finally:
            body.close()
        return parsed["embedding"]

    async def embed_text(self, text: str) -> list[float]:
        """Generate a normalized embedding vector using Titan Text Embeddings V2."""
        return await asyncio.to_thread(self._embed_text_sync, text)

    def _build_converse_messages(
        self,
        question: str,
        sources: list[dict[str, Any]],
        history: list[dict[str, str]],
    ) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = []
        for turn in history[-8:]:
            role = turn.get("role")
            content = turn.get("content", "").strip()
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": [{"text": content}]})

        messages.append(
            {
                "role": "user",
                "content": [{"text": build_augmented_prompt(question, sources)}],
            }
        )
        return messages

    async def stream_rag_answer(
        self,
        question: str,
        sources: list[dict[str, Any]],
        history: list[dict[str, str]],
    ) -> AsyncIterator[dict[str, Any]]:
        """Stream Converse API tokens and final usage metadata from Amazon Bedrock."""
        messages = self._build_converse_messages(question, sources, history)

        def _run_stream(emit: Callable[[str, Any], None]) -> None:
            response = self.client.converse_stream(
                modelId=settings.bedrock_chat_model_id,
                system=[{"text": SYSTEM_PROMPT}],
                messages=messages,
                inferenceConfig={
                    "maxTokens": settings.bedrock_max_tokens,
                    "temperature": 0.2,
                },
            )
            for event in response["stream"]:
                if "contentBlockDelta" in event:
                    delta_text = event["contentBlockDelta"]["delta"].get("text", "")
                    if delta_text:
                        emit("token", {"text": delta_text})
                elif "metadata" in event:
                    metadata = event["metadata"]
                    emit(
                        "metadata",
                        {
                            "usage": metadata.get("usage", {}),
                            "metrics": metadata.get("metrics", {}),
                        },
                    )

        async for event in stream_via_queue(_run_stream):
            yield event


bedrock_service = BedrockService()
