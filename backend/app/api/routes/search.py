from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas import SearchRequest, SearchResponse, SearchResultChunk
from app.services.retrieval_service import search_chunks

router = APIRouter(prefix="/search", tags=["search"])
DbSession = Annotated[AsyncSession, Depends(get_db)]


@router.post("", response_model=SearchResponse)
async def semantic_search(payload: SearchRequest, db: DbSession) -> SearchResponse:
    """Run hybrid RRF, pure vector, or keyword search over indexed document chunks."""
    chunks = await search_chunks(
        db=db,
        query=payload.query,
        top_k=payload.top_k,
        mode=payload.mode,
        document_ids=payload.document_ids,
    )
    return SearchResponse(
        query=payload.query,
        mode=payload.mode,
        results=[
            SearchResultChunk(
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                filename=chunk.filename,
                page_number=chunk.page_number,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                vector_score=chunk.vector_score,
                fts_score=chunk.fts_score,
                rrf_score=chunk.rrf_score,
            )
            for chunk in chunks
        ],
    )
