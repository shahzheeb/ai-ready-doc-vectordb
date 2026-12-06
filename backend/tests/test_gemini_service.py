import math
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.core.config import settings
from app.services.ai_provider import get_ai_service
from app.services.bedrock_service import bedrock_service
from app.services.gemini_service import GeminiService, gemini_service


async def test_gemini_embed_text_normalizes_and_uses_1024_dims() -> None:
    raw_values = [3.0] + [0.0] * 1023
    mock_client = MagicMock()
    mock_client.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=raw_values)]
    )

    service = GeminiService(client=mock_client)
    vector = await service.embed_text("pgvector hybrid search")

    assert len(vector) == 1024
    assert math.isclose(vector[0], 1.0, rel_tol=1e-6)
    call_kwargs = mock_client.models.embed_content.call_args.kwargs
    assert call_kwargs["model"] == settings.gemini_embedding_model_id
    assert call_kwargs["config"].output_dimensionality == settings.embedding_dimensions


async def test_gemini_missing_api_key_raises_clear_error(monkeypatch) -> None:
    monkeypatch.setattr(settings, "gemini_api_key", "")
    service = GeminiService()

    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        await service.embed_text("hello")


async def test_gemini_stream_rag_answer_yields_tokens_and_usage() -> None:
    mock_client = MagicMock()
    mock_client.models.generate_content_stream.return_value = [
        SimpleNamespace(text="Hybrid search ", usage_metadata=None),
        SimpleNamespace(
            text="combines vectors and FTS [1].",
            usage_metadata=SimpleNamespace(
                prompt_token_count=85,
                candidates_token_count=14,
                total_token_count=99,
            ),
        ),
    ]

    service = GeminiService(client=mock_client)
    sources = [
        {
            "citation_index": 1,
            "filename": "notes.pdf",
            "page_number": 2,
            "content": "Hybrid search uses RRF over cosine and FTS ranks.",
        }
    ]

    events = [
        event
        async for event in service.stream_rag_answer(
            question="How does hybrid search work?",
            sources=sources,
            history=[{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello"}],
        )
    ]

    assert events == [
        {"type": "token", "data": {"text": "Hybrid search "}},
        {"type": "token", "data": {"text": "combines vectors and FTS [1]."}},
        {
            "type": "metadata",
            "data": {"usage": {"inputTokens": 85, "outputTokens": 14, "totalTokens": 99}},
        },
    ]

    call_kwargs = mock_client.models.generate_content_stream.call_args.kwargs
    assert call_kwargs["model"] == settings.gemini_chat_model_id
    assert call_kwargs["config"].max_output_tokens == settings.max_output_tokens


def test_get_ai_service_switches_by_provider(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    assert get_ai_service() is gemini_service

    monkeypatch.setattr(settings, "ai_provider", "bedrock")
    assert get_ai_service() is bedrock_service
