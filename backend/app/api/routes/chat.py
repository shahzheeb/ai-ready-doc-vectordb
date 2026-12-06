import json
import logging
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import ChatMessage, ChatSession
from app.db.session import AsyncSessionLocal, get_db
from app.schemas import ChatSessionDetailOut, ChatSessionOut, ChatStreamRequest
from app.services.ai_provider import get_ai_service
from app.services.retrieval_service import search_chunks

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])


DbSession = Annotated[AsyncSession, Depends(get_db)]


def _format_sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.get("/sessions", response_model=list[ChatSessionOut])
async def list_sessions(db: DbSession) -> list[ChatSession]:
    """List workspace chat sessions ordered by most recently updated."""
    result = await db.execute(select(ChatSession).order_by(ChatSession.updated_at.desc()))
    return list(result.scalars().all())


@router.get("/sessions/{session_id}", response_model=ChatSessionDetailOut)
async def get_session(session_id: uuid.UUID, db: DbSession) -> ChatSession:
    """Return a chat session along with its persisted message history."""
    stmt = (
        select(ChatSession)
        .options(selectinload(ChatSession.messages))
        .where(ChatSession.id == session_id)
    )
    session = (await db.execute(stmt)).scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found")
    return session


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(session_id: uuid.UUID, db: DbSession) -> None:
    """Delete a chat session and all its messages."""
    session = await db.get(ChatSession, session_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found")
    await db.delete(session)
    await db.commit()


@router.post("/stream")
async def stream_chat(payload: ChatStreamRequest, db: DbSession) -> StreamingResponse:
    """Run hybrid retrieval and stream a grounded Claude response over SSE."""
    session: ChatSession | None = None
    history: list[dict[str, str]] = []

    if payload.session_id is not None:
        stmt = (
            select(ChatSession)
            .options(selectinload(ChatSession.messages))
            .where(ChatSession.id == payload.session_id)
        )
        session = (await db.execute(stmt)).scalar_one_or_none()
        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found"
            )
        history = [{"role": msg.role, "content": msg.content} for msg in session.messages]
    else:
        title = payload.message.strip().splitlines()[0][:80] or "New Chat"
        session = ChatSession(title=title)
        db.add(session)
        await db.flush()

    user_msg = ChatMessage(session_id=session.id, role="user", content=payload.message)
    db.add(user_msg)
    await db.commit()

    session_id = session.id

    chunks = await search_chunks(
        db=db,
        query=payload.message,
        top_k=payload.top_k,
        mode="hybrid",
        document_ids=payload.document_ids,
    )

    prompt_sources = [
        {
            "citation_index": idx,
            "chunk_id": str(chunk.chunk_id),
            "document_id": str(chunk.document_id),
            "filename": chunk.filename,
            "page_number": chunk.page_number,
            "content": chunk.content,
            "snippet": chunk.content[:320],
            "vector_score": chunk.vector_score,
            "fts_score": chunk.fts_score,
            "rrf_score": chunk.rrf_score,
        }
        for idx, chunk in enumerate(chunks, start=1)
    ]

    citation_payload = [
        {k: v for k, v in source.items() if k != "content"} for source in prompt_sources
    ]

    async def event_generator() -> AsyncIterator[str]:
        yield _format_sse(
            "sources",
            {"session_id": str(session_id), "citations": citation_payload},
        )

        collected_tokens: list[str] = []
        usage_payload: dict | None = None

        try:
            async for event in get_ai_service().stream_rag_answer(
                question=payload.message,
                sources=prompt_sources,
                history=history,
            ):
                if event["type"] == "token":
                    text_delta = event["data"]["text"]
                    collected_tokens.append(text_delta)
                    yield _format_sse("token", {"text": text_delta})
                elif event["type"] == "metadata":
                    usage_payload = event["data"].get("usage")
        except Exception as exc:  # noqa: BLE001 - emit SSE error frame cleanly
            logger.exception("AI stream failed for session %s", session_id)
            yield _format_sse("error", {"message": str(exc)})
            return

        full_answer = "".join(collected_tokens)
        async with AsyncSessionLocal() as save_db:
            assistant_msg = ChatMessage(
                session_id=session_id,
                role="assistant",
                content=full_answer,
                citations=citation_payload,
                usage=usage_payload,
            )
            save_db.add(assistant_msg)
            await save_db.commit()

        yield _format_sse(
            "done",
            {"session_id": str(session_id), "usage": usage_payload},
        )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
