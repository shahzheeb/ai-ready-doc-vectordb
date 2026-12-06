import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: str
    pgvector: str
    s3: str
    ai_provider: str
    embedding_model: str
    chat_model: str
    ai_configured: bool
    aws_region: str


class DocumentOut(BaseModel):
    id: uuid.UUID
    filename: str
    content_type: str
    file_size_bytes: int
    s3_bucket: str
    s3_key: str
    status: str
    error_message: str | None = None
    page_count: int
    chunk_count: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PresignedUrlOut(BaseModel):
    document_id: uuid.UUID
    filename: str
    url: str
    expires_in: int


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=6, ge=1, le=30)
    mode: Literal["hybrid", "vector", "keyword"] = "hybrid"
    document_ids: list[uuid.UUID] | None = None


class SearchResultChunk(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    page_number: int
    chunk_index: int
    content: str
    vector_score: float
    fts_score: float
    rrf_score: float


class SearchResponse(BaseModel):
    query: str
    mode: str
    results: list[SearchResultChunk]


class CitationOut(BaseModel):
    citation_index: int
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    page_number: int
    snippet: str
    vector_score: float
    fts_score: float
    rrf_score: float


class ChatStreamRequest(BaseModel):
    session_id: uuid.UUID | None = None
    message: str = Field(..., min_length=1, max_length=4000)
    top_k: int = Field(default=6, ge=1, le=20)
    document_ids: list[uuid.UUID] | None = None


class ChatMessageOut(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    citations: list[dict]
    usage: dict | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatSessionOut(BaseModel):
    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ChatSessionDetailOut(ChatSessionOut):
    messages: list[ChatMessageOut]
