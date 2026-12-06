import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from httpx import ASGITransport, AsyncClient

from app.api.routes import chat as chat_route
from app.api.routes import documents as docs_route
from app.api.routes import health as health_route
from app.api.routes import search as search_route
from app.core.config import settings
from app.db.session import get_db
from app.main import app
from app.services.retrieval_service import RetrievedChunk


class _DummyScalarResult:
    def __init__(self, value=None) -> None:
        self._value = value

    def scalar_one_or_none(self):
        return self._value


async def test_health_endpoint(monkeypatch) -> None:
    mock_db = AsyncMock()
    mock_db.execute.side_effect = [
        _DummyScalarResult(),
        _DummyScalarResult("0.8.0"),
    ]

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(
        health_route.storage_service,
        "check_bucket",
        AsyncMock(return_value=(True, "ok")),
    )
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/health")
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["pgvector"] == "ok:0.8.0"
    assert data["s3"] == "ok"
    assert data["ai_provider"] == "gemini"
    assert data["ai_configured"] is True


async def test_upload_rejects_non_pdf() -> None:
    mock_db = AsyncMock()

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.post(
                "/api/documents/upload",
                files={"file": ("notes.txt", b"hello", "text/plain")},
            )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 400
    assert "Only PDF files" in resp.json()["detail"]


async def test_upload_valid_pdf_queues_ingestion(monkeypatch) -> None:
    mock_db = AsyncMock()
    mock_db.add = MagicMock()

    async def fake_refresh(doc) -> None:
        now = datetime.now(UTC)
        doc.page_count = 0
        doc.chunk_count = 0
        doc.created_at = now
        doc.updated_at = now

    mock_db.refresh.side_effect = fake_refresh

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(docs_route.storage_service, "upload_pdf", AsyncMock())
    monkeypatch.setattr(docs_route.storage_service, "_bucket_override", "unit-test-bucket")
    ingest_mock = AsyncMock()
    monkeypatch.setattr(docs_route, "ingest_document", ingest_mock)

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.post(
                "/api/documents/upload",
                files={"file": ("report.pdf", b"%PDF-1.7\n...", "application/pdf")},
            )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 201
    payload = resp.json()
    assert payload["filename"] == "report.pdf"
    assert payload["status"] == "pending"
    ingest_mock.assert_awaited_once()


async def test_search_endpoint(monkeypatch) -> None:
    mock_db = AsyncMock()

    async def override_db():
        yield mock_db

    chunk_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    monkeypatch.setattr(
        search_route,
        "search_chunks",
        AsyncMock(
            return_value=[
                RetrievedChunk(
                    chunk_id=chunk_id,
                    document_id=doc_id,
                    filename="architecture.pdf",
                    page_number=2,
                    chunk_index=1,
                    content="Hybrid search fuses pgvector and tsvector via RRF.",
                    vector_score=0.89,
                    fts_score=0.45,
                    rrf_score=0.032,
                )
            ]
        ),
    )

    app.dependency_overrides[get_db] = override_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.post(
                "/api/search",
                json={"query": "hybrid search RRF", "top_k": 5, "mode": "hybrid"},
            )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    data = resp.json()
    assert len(data["results"]) == 1
    assert data["results"][0]["filename"] == "architecture.pdf"
    assert data["results"][0]["page_number"] == 2


async def test_chat_stream_emits_sources_tokens_and_done(monkeypatch) -> None:
    mock_db = AsyncMock()
    mock_db.add = MagicMock()

    async def fake_flush() -> None:
        # Ensure newly added ChatSession gets a UUID before flush returns
        for call in mock_db.add.call_args_list:
            obj = call.args[0]
            if getattr(obj, "id", None) is None:
                obj.id = uuid.uuid4()

    mock_db.flush.side_effect = fake_flush

    class _DummySessionCtx:
        async def __aenter__(self):
            return SimpleNamespace(add=MagicMock(), commit=AsyncMock())

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(chat_route, "AsyncSessionLocal", lambda: _DummySessionCtx())

    async def override_db():
        yield mock_db

    chunk_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    monkeypatch.setattr(
        chat_route,
        "search_chunks",
        AsyncMock(
            return_value=[
                RetrievedChunk(
                    chunk_id=chunk_id,
                    document_id=doc_id,
                    filename="spec.pdf",
                    page_number=5,
                    chunk_index=0,
                    content="Titan Text Embeddings V2 outputs 1024 dimensions.",
                    vector_score=0.92,
                    fts_score=0.5,
                    rrf_score=0.033,
                )
            ]
        ),
    )

    async def fake_stream(**kwargs):
        yield {"type": "token", "data": {"text": "Titan V2 "}}
        yield {"type": "token", "data": {"text": "outputs 1024 dims [1]."}}
        yield {"type": "metadata", "data": {"usage": {"inputTokens": 50, "outputTokens": 10}}}

    monkeypatch.setattr(
        chat_route,
        "get_ai_service",
        lambda: SimpleNamespace(stream_rag_answer=fake_stream),
    )

    app.dependency_overrides[get_db] = override_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.post(
                "/api/chat/stream",
                json={"message": "What embedding dimension does Titan V2 output?"},
            )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    body = resp.text
    assert "event: sources" in body
    assert "event: token" in body
    assert "event: done" in body
    assert body.index("event: sources") < body.index("event: token") < body.index("event: done")
