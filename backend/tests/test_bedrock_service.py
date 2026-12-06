import json
from unittest.mock import MagicMock

from app.core.config import settings
from app.services.bedrock_service import BedrockService


class _ClosingBody:
    def __init__(self, payload: dict) -> None:
        self._data = json.dumps(payload).encode("utf-8")
        self.closed = False

    def read(self) -> bytes:
        return self._data

    def close(self) -> None:
        self.closed = True


async def test_embed_text_uses_titan_v2_payload_and_closes_body() -> None:
    fake_vector = [0.01] * 1024
    body = _ClosingBody({"embedding": fake_vector})
    mock_client = MagicMock()
    mock_client.invoke_model.return_value = {"body": body}

    service = BedrockService(runtime_client=mock_client)
    vector = await service.embed_text("hybrid search in pgvector")

    assert len(vector) == 1024
    assert body.closed is True
    call_kwargs = mock_client.invoke_model.call_args.kwargs
    assert call_kwargs["modelId"] == settings.bedrock_embedding_model_id
    sent_body = json.loads(call_kwargs["body"])
    assert sent_body["dimensions"] == 1024
    assert sent_body["normalize"] is True


async def test_stream_rag_answer_sets_explicit_max_tokens_and_streams_events() -> None:
    mock_client = MagicMock()
    mock_client.converse_stream.return_value = {
        "stream": [
            {"messageStart": {"role": "assistant"}},
            {"contentBlockDelta": {"delta": {"text": "Answer "}}},
            {"contentBlockDelta": {"delta": {"text": "[1]."}}},
            {"messageStop": {"stopReason": "end_turn"}},
            {
                "metadata": {
                    "usage": {"inputTokens": 120, "outputTokens": 12, "totalTokens": 132},
                    "metrics": {"latencyMs": 320},
                }
            },
        ]
    }

    service = BedrockService(runtime_client=mock_client)
    sources = [
        {
            "citation_index": 1,
            "filename": "guide.pdf",
            "page_number": 3,
            "content": "PostgreSQL pgvector supports HNSW indexes.",
        }
    ]
    events = [
        event
        async for event in service.stream_rag_answer(
            question="What index does pgvector support?",
            sources=sources,
            history=[],
        )
    ]

    assert events == [
        {"type": "token", "data": {"text": "Answer "}},
        {"type": "token", "data": {"text": "[1]."}},
        {
            "type": "metadata",
            "data": {
                "usage": {"inputTokens": 120, "outputTokens": 12, "totalTokens": 132},
                "metrics": {"latencyMs": 320},
            },
        },
    ]

    call_kwargs = mock_client.converse_stream.call_args.kwargs
    assert call_kwargs["inferenceConfig"]["maxTokens"] == settings.bedrock_max_tokens
