from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import chat, documents, health, search
from app.core.config import settings

app = FastAPI(
    title="Intelligent Document Vector App API",
    version="0.1.0",
    description="PDF ingestion, pgvector + FTS hybrid search, and Amazon Bedrock RAG Q&A",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(search.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
