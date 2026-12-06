import logging
import uuid

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Document, DocumentChunk
from app.db.session import AsyncSessionLocal
from app.services.ai_provider import get_ai_service
from app.services.pdf_parser import parse_pdf_bytes
from app.services.storage_service import storage_service

logger = logging.getLogger(__name__)


async def _mark_document_failed(db: AsyncSession, document: Document, message: str) -> None:
    document.status = "failed"
    document.error_message = message[:2000]
    await db.commit()


async def ingest_document(document_id: uuid.UUID) -> None:
    """Background task: download PDF from S3, parse, embed chunks, and store in pgvector."""
    async with AsyncSessionLocal() as db:
        document = await db.get(Document, document_id)
        if document is None:
            logger.warning("Document %s not found for ingestion", document_id)
            return

        try:
            document.status = "processing"
            document.error_message = None
            await db.commit()

            pdf_bytes = await storage_service.download_pdf(document.s3_key)
            parsed = parse_pdf_bytes(pdf_bytes)

            if not parsed.chunks:
                await _mark_document_failed(
                    db,
                    document,
                    "No extractable text found in PDF (scanned image-only PDFs require OCR).",
                )
                return

            embeddings = await get_ai_service().embed_batch(
                [chunk.content for chunk in parsed.chunks]
            )

            await db.execute(
                delete(DocumentChunk).where(DocumentChunk.document_id == document.id)
            )

            chunk_rows = [
                DocumentChunk(
                    document_id=document.id,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    content=chunk.content,
                    token_count=chunk.token_count,
                    embedding=embedding,
                    metadata_json=chunk.metadata,
                )
                for chunk, embedding in zip(parsed.chunks, embeddings, strict=True)
            ]
            db.add_all(chunk_rows)

            document.status = "ready"
            document.page_count = parsed.page_count
            document.chunk_count = len(chunk_rows)
            document.error_message = None
            await db.commit()
        except Exception as exc:  # noqa: BLE001 - record failure state for UI polling
            logger.exception("Ingestion failed for document %s", document_id)
            await db.rollback()
            fresh_doc = await db.get(Document, document_id)
            if fresh_doc is not None:
                await _mark_document_failed(db, fresh_doc, str(exc))
