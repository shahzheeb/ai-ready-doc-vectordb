from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_db
from app.schemas import HealthResponse
from app.services.storage_service import storage_service

router = APIRouter(tags=["health"])
DbSession = Annotated[AsyncSession, Depends(get_db)]


@router.get("/health", response_model=HealthResponse)
async def health_check(db: DbSession) -> HealthResponse:
    """Report connectivity to PostgreSQL, pgvector extension, S3 bucket, and Bedrock config."""
    db_status = "ok"
    pgvector_status = "missing"
    try:
        await db.execute(text("SELECT 1"))
        ext = await db.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        )
        version = ext.scalar_one_or_none()
        pgvector_status = f"ok:{version}" if version else "missing"
    except Exception as exc:  # noqa: BLE001 - health endpoint reports status
        db_status = f"error:{type(exc).__name__}"
        pgvector_status = "unknown"

    s3_ok, s3_status = await storage_service.check_bucket()
    ai_configured = (
        bool(settings.gemini_api_key) if settings.ai_provider == "gemini" else True
    )
    db_healthy = db_status == "ok" and pgvector_status.startswith("ok")
    overall = "ok" if (db_healthy and s3_ok and ai_configured) else "degraded"

    return HealthResponse(
        status=overall,
        database=db_status,
        pgvector=pgvector_status,
        s3=s3_status,
        ai_provider=settings.ai_provider,
        embedding_model=settings.active_embedding_model,
        chat_model=settings.active_chat_model,
        ai_configured=ai_configured,
        aws_region=settings.aws_region,
    )
