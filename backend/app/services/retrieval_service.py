import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ai_provider import get_ai_service


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    page_number: int
    chunk_index: int
    content: str
    vector_score: float
    fts_score: float
    rrf_score: float


def _build_hybrid_sql(doc_filter: str) -> str:
    return f"""
    WITH vector_search AS (
        SELECT
            c.id,
            1.0 - (c.embedding <=> CAST(:query_embedding AS vector)) AS vector_score,
            ROW_NUMBER() OVER (
                ORDER BY c.embedding <=> CAST(:query_embedding AS vector)
            ) AS vec_rank
        FROM document_chunks c
        JOIN documents d ON d.id = c.document_id
        WHERE d.status = 'ready'
          {doc_filter}
        ORDER BY c.embedding <=> CAST(:query_embedding AS vector)
        LIMIT :candidate_k
    ),
    fts_search AS (
        SELECT
            c.id,
            ts_rank_cd(c.search_vector, websearch_to_tsquery('english', :query_text)) AS fts_score,
            ROW_NUMBER() OVER (
                ORDER BY ts_rank_cd(
                    c.search_vector, websearch_to_tsquery('english', :query_text)
                ) DESC
            ) AS fts_rank
        FROM document_chunks c
        JOIN documents d ON d.id = c.document_id
        WHERE d.status = 'ready'
          AND c.search_vector @@ websearch_to_tsquery('english', :query_text)
          {doc_filter}
        ORDER BY fts_score DESC
        LIMIT :candidate_k
    ),
    fused AS (
        SELECT
            COALESCE(v.id, f.id) AS chunk_id,
            COALESCE(v.vector_score, 0.0) AS vector_score,
            COALESCE(f.fts_score, 0.0) AS fts_score,
            COALESCE(1.0 / (:rrf_k + v.vec_rank), 0.0) +
            COALESCE(1.0 / (:rrf_k + f.fts_rank), 0.0) AS rrf_score
        FROM vector_search v
        FULL OUTER JOIN fts_search f ON v.id = f.id
    )
    SELECT
        c.id AS chunk_id,
        c.document_id,
        d.filename,
        c.page_number,
        c.chunk_index,
        c.content,
        f.vector_score,
        f.fts_score,
        f.rrf_score
    FROM fused f
    JOIN document_chunks c ON c.id = f.chunk_id
    JOIN documents d ON d.id = c.document_id
    ORDER BY f.rrf_score DESC
    LIMIT :top_k
    """


def _build_vector_sql(doc_filter: str) -> str:
    return f"""
    SELECT
        c.id AS chunk_id,
        c.document_id,
        d.filename,
        c.page_number,
        c.chunk_index,
        c.content,
        1.0 - (c.embedding <=> CAST(:query_embedding AS vector)) AS vector_score,
        0.0 AS fts_score,
        1.0 - (c.embedding <=> CAST(:query_embedding AS vector)) AS rrf_score
    FROM document_chunks c
    JOIN documents d ON d.id = c.document_id
    WHERE d.status = 'ready'
      {doc_filter}
    ORDER BY c.embedding <=> CAST(:query_embedding AS vector)
    LIMIT :top_k
    """


def _build_keyword_sql(doc_filter: str) -> str:
    return f"""
    SELECT
        c.id AS chunk_id,
        c.document_id,
        d.filename,
        c.page_number,
        c.chunk_index,
        c.content,
        0.0 AS vector_score,
        ts_rank_cd(c.search_vector, websearch_to_tsquery('english', :query_text)) AS fts_score,
        ts_rank_cd(c.search_vector, websearch_to_tsquery('english', :query_text)) AS rrf_score
    FROM document_chunks c
    JOIN documents d ON d.id = c.document_id
    WHERE d.status = 'ready'
      AND c.search_vector @@ websearch_to_tsquery('english', :query_text)
      {doc_filter}
    ORDER BY fts_score DESC
    LIMIT :top_k
    """


def _format_vector_literal(embedding: list[float]) -> str:
    return "[" + ",".join(f"{val:.8f}" for val in embedding) + "]"


async def search_chunks(
    db: AsyncSession,
    query: str,
    top_k: int = 6,
    mode: str = "hybrid",
    document_ids: list[uuid.UUID] | None = None,
    rrf_k: int = 60,
) -> list[RetrievedChunk]:
    """Retrieve ranked document chunks via hybrid RRF, pure vector, or keyword search."""
    doc_filter = "AND c.document_id = ANY(CAST(:document_ids AS uuid[]))" if document_ids else ""
    candidate_k = max(top_k * 4, 24)

    params: dict = {
        "query_text": query,
        "top_k": top_k,
        "candidate_k": candidate_k,
        "rrf_k": rrf_k,
    }
    if document_ids:
        params["document_ids"] = [str(doc_id) for doc_id in document_ids]

    if mode in ("hybrid", "vector"):
        query_embedding = await get_ai_service().embed_text(query)
        params["query_embedding"] = _format_vector_literal(query_embedding)

    if mode == "vector":
        sql = _build_vector_sql(doc_filter)
    elif mode == "keyword":
        sql = _build_keyword_sql(doc_filter)
    else:
        sql = _build_hybrid_sql(doc_filter)

    result = await db.execute(text(sql), params)
    rows = result.mappings().all()

    return [
        RetrievedChunk(
            chunk_id=row["chunk_id"],
            document_id=row["document_id"],
            filename=row["filename"],
            page_number=row["page_number"],
            chunk_index=row["chunk_index"],
            content=row["content"],
            vector_score=float(row["vector_score"]),
            fts_score=float(row["fts_score"]),
            rrf_score=float(row["rrf_score"]),
        )
        for row in rows
    ]
