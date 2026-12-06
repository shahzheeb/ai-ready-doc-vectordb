import hashlib
import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import Document
from app.db.session import get_db
from app.schemas import DocumentOut, PresignedUrlOut
from app.services.ingestion_service import ingest_document
from app.services.storage_service import build_s3_key, sanitize_filename, storage_service

router = APIRouter(prefix="/documents", tags=["documents"])
DbSession = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=list[DocumentOut])
async def list_documents(db: DbSession) -> list[Document]:
    """List all uploaded documents ordered newest first."""
    result = await db.execute(select(Document).order_by(Document.created_at.desc()))
    return list(result.scalars().all())


@router.get("/{document_id}", response_model=DocumentOut)
async def get_document(document_id: uuid.UUID, db: DbSession) -> Document:
    """Fetch a single document's metadata and ingestion status."""
    document = await db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return document


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: Annotated[UploadFile, File(...)],
    db: DbSession,
) -> Document:
    """Validate and store a PDF in S3, create its DB record, and queue async ingestion."""
    filename = file.filename or "document.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files (.pdf) are supported.",
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if len(raw_bytes) > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.max_upload_size_mb} MB.",
        )
    if not raw_bytes.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid PDF file header.",
        )

    doc_id = uuid.uuid4()
    safe_name = sanitize_filename(filename)
    s3_key = build_s3_key(str(doc_id), safe_name)
    sha256_hash = hashlib.sha256(raw_bytes).hexdigest()

    await storage_service.upload_pdf(raw_bytes, s3_key, content_type="application/pdf")

    document = Document(
        id=doc_id,
        filename=filename,
        content_type="application/pdf",
        file_size_bytes=len(raw_bytes),
        sha256_hash=sha256_hash,
        s3_bucket=storage_service.bucket,
        s3_key=s3_key,
        status="pending",
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)

    background_tasks.add_task(ingest_document, document.id)
    return document


@router.get("/{document_id}/view-url", response_model=PresignedUrlOut)
async def get_document_view_url(document_id: uuid.UUID, db: DbSession) -> PresignedUrlOut:
    """Generate a short-lived S3 presigned URL to view the PDF inline."""
    document = await db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    expires_in = 3600
    url = await storage_service.generate_presigned_view_url(
        document.s3_key, document.filename, expires_in=expires_in
    )
    return PresignedUrlOut(
        document_id=document.id,
        filename=document.filename,
        url=url,
        expires_in=expires_in,
    )


@router.post("/{document_id}/reindex", response_model=DocumentOut)
async def reindex_document(
    document_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: DbSession,
) -> Document:
    """Re-download a PDF from S3 and rebuild its chunks and Bedrock embeddings."""
    document = await db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    document.status = "pending"
    document.error_message = None
    await db.commit()
    await db.refresh(document)

    background_tasks.add_task(ingest_document, document.id)
    return document


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: uuid.UUID, db: DbSession) -> None:
    """Delete a document from Amazon S3 and remove its chunks from PostgreSQL."""
    document = await db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    await storage_service.delete_pdf(document.s3_key)
    await db.delete(document)
    await db.commit()
