# Intelligent Document Vector App

Full-stack PDF semantic search and RAG Q&A web application powered by **FastAPI**, **Next.js (TypeScript)**, **PostgreSQL + pgvector**, **Amazon S3**, and configurable **Google Gemini (AI Studio)** or **Amazon Bedrock** models.

## Architecture

- **Backend (`backend/`)**: Python 3.12+ (`uv`), FastAPI, SQLAlchemy 2.0 async (`psycopg` v3), Alembic, `pymupdf`, `google-genai`, and `boto3` (`botocore[crt]`).
- **Database**: PostgreSQL 16 with `pgvector` (`VECTOR(1024)` + HNSW cosine index) and native persisted `TSVECTOR` + GIN index, combined via Reciprocal Rank Fusion (RRF).
- **Storage**: Amazon S3 for PDF persistence (`AES256` server-side encryption) and short-lived SigV4 presigned GET URLs for inline browser PDF preview.
- **AI Providers (`AI_PROVIDER`)**:
  - `gemini` (default): `gemini-embedding-001` (`output_dimensionality=1024`, L2-normalized) + `gemini-3.5-flash-lite` streaming chat.
  - `bedrock`: `amazon.titan-embed-text-v2:0` (`1024` dimensions) + `us.anthropic.claude-sonnet-4-6` via `ConverseStream`.
- **Frontend (`frontend/`)**: Next.js App Router, React 19, TypeScript, and Tailwind CSS with drag-and-drop PDF upload, hybrid/vector/keyword search, SSE streaming Q&A chat, and a page-jumping PDF citation drawer.

## Project Structure

```text
.
├── docker-compose.yml        # PostgreSQL 16 + pgvector local service
├── .env.example              # Environment variable template
├── backend/
│   ├── alembic/              # Database schema migrations
│   ├── app/
│   │   ├── api/routes/       # health, documents, search, chat SSE routes
│   │   ├── core/             # Pydantic settings and AWS S3/Bedrock clients
│   │   ├── db/               # Async SQLAlchemy engine and ORM models
│   │   └── services/         # PDF parser, S3 storage, Gemini/Bedrock, RRF retrieval, ingestion
│   └── tests/                # Pytest unit and API route tests
└── frontend/
    └── src/
        ├── app/              # Next.js App Router pages & layout
        ├── components/       # DocumentSidebar, SearchPanel, ChatPanel, PdfViewerDrawer
        ├── lib/              # Typed REST + SSE client
        └── types/            # Shared TypeScript interfaces
```

## Prerequisites

- **Docker** (for running `pgvector/pgvector:pg16` locally, or an existing PostgreSQL 16+ database with `pgvector`)
- **`uv`** (manages Python 3.12 and `backend/.venv`)
- **Node.js 22+** and **npm**
- **Amazon S3 bucket** and AWS credentials with `s3:PutObject`, `s3:GetObject`, `s3:DeleteObject`, and `s3:ListBucket` permissions (run `aws login` if using a local AWS CLI login profile)
- **Google AI Studio API key** (`GEMINI_API_KEY`) for `AI_PROVIDER=gemini`, or enabled Bedrock model access for `AI_PROVIDER=bedrock`

## Quick Start

### 1. Environment Configuration

```bash
cp .env.example .env
```

Update `.env` with your environment settings:
- **AI Provider**: Keep `AI_PROVIDER=gemini` and set `GEMINI_API_KEY` (or set `AI_PROVIDER=bedrock` to use Amazon Bedrock).
- **S3 Storage**: Set `S3_BUCKET_NAME`, `AWS_REGION`, `S3_REGION` (set explicitly if your S3 bucket lives in a different region than `AWS_REGION`, e.g., `us-east-2` vs. `us-east-1`, so SigV4 presigned view URLs match the bucket region), and `AWS_PROFILE` (if using a named profile).

### 2. Start PostgreSQL with pgvector

```bash
docker compose up -d db
```

### 3. Run Database Migrations and Start the Backend

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs are available at `http://localhost:8000/docs`, and `GET http://localhost:8000/api/health` checks PostgreSQL (`pgvector`), S3 bucket access, and AI provider configuration.

### 4. Start the Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000` in your browser.

## API Reference

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/health` | `GET` | Database, `pgvector`, S3 bucket, and AI provider status |
| `/api/documents` | `GET` | List uploaded documents and indexing status |
| `/api/documents/{document_id}` | `GET` | Get metadata and status for one document |
| `/api/documents/upload` | `POST` | Validate PDF, upload to S3, and queue background indexing |
| `/api/documents/{document_id}/view-url` | `GET` | Generate short-lived S3 presigned inline PDF URL |
| `/api/documents/{document_id}/reindex` | `POST` | Re-parse from S3 and regenerate embeddings |
| `/api/documents/{document_id}` | `DELETE` | Delete PDF from S3 and cascade-delete chunks |
| `/api/search` | `POST` | Search chunks in `hybrid` (RRF), `vector`, or `keyword` mode |
| `/api/chat/stream` | `POST` | Stream RAG Q&A response (`sources`, `token`, `done` SSE events) |
| `/api/chat/sessions` | `GET` | List persisted workspace chat sessions |
| `/api/chat/sessions/{session_id}` | `GET` / `DELETE` | Load or delete a chat session and its messages |

## Database Schema & ER Diagram

PostgreSQL 16 runs with the `vector` (`pgvector`) extension enabled via [0001_initial_schema.py](backend/alembic/versions/0001_initial_schema.py).

```mermaid
erDiagram
    documents ||--o{ document_chunks : "has chunks (CASCADE)"
    chat_sessions ||--o{ chat_messages : "has messages (CASCADE)"

    documents {
        uuid id PK
        text filename
        text content_type
        int8 file_size_bytes
        varchar_64 sha256_hash
        text s3_bucket
        text s3_key UK
        varchar_20 status
        text error_message
        int4 page_count
        int4 chunk_count
        timestamptz created_at
        timestamptz updated_at
    }

    document_chunks {
        uuid id PK
        uuid document_id FK
        int4 chunk_index
        int4 page_number
        text content
        int4 token_count
        vector_1024 embedding
        tsvector search_vector
        jsonb metadata_json
        timestamptz created_at
    }

    chat_sessions {
        uuid id PK
        text title
        timestamptz created_at
        timestamptz updated_at
    }

    chat_messages {
        uuid id PK
        uuid session_id FK
        varchar_20 role
        text content
        jsonb citations
        jsonb usage
        timestamptz created_at
    }
```

### Tables & Indexes

- **`documents`**: Tracks uploaded PDFs stored in Amazon S3 and their async ingestion status (`pending`, `processing`, `ready`, `failed`).
  - Indexes: `documents_pkey` (`id`), `documents_s3_key_key` (`s3_key` unique), `ix_documents_sha256_hash` (`sha256_hash`), `ix_documents_status` (`status`).
- **`document_chunks`**: Stores overlapping page chunks, 1024-dimensional embeddings, and a persisted generated `TSVECTOR` (`to_tsvector('english', content)`). Rows cascade-delete when the parent document is deleted.
  - Indexes: `document_chunks_pkey` (`id`), `ix_document_chunks_doc_idx` (`document_id`, `chunk_index`), `ix_document_chunks_embedding_hnsw` (`USING hnsw (embedding vector_cosine_ops) WITH (m='16', ef_construction='64')`), `ix_document_chunks_search_vector` (`USING gin (search_vector)`).
- **`chat_sessions` & `chat_messages`**: Persist multi-turn Q&A threads, cited chunk snapshots (`citations` JSONB), and token usage (`usage` JSONB).
  - Indexes: `chat_sessions_pkey` (`id`), `chat_messages_pkey` (`id`), `ix_chat_messages_session_id` (`session_id`).
- **`alembic_version`**: Managed by Alembic to record the applied migration revision (`0001_initial_schema`).

### How `document_chunks` Stores Each Chunk

`document_chunks` is the only vector + full-text search table in the schema (`documents`, `chat_sessions`, and `chat_messages` are standard relational tables in the same ACID PostgreSQL database). Each row in `document_chunks` stores three representations of the same PDF passage side by side:

- **`content`** (`TEXT`): The raw readable text extracted from the PDF page, returned in search results and passed to the LLM for RAG answers.
- **`search_vector`** (`TSVECTOR`, GIN-indexed): Not raw text or AI vectors—it is a PostgreSQL full-text search index automatically generated via `to_tsvector('english', content)`. PostgreSQL lowercases words, removes English stop words (`for`, `and`, `the`), stems words to root lexemes (e.g., `combines` -> `'combin'`, `searches` -> `'search'`), and records word positions (e.g., `'search':2,10`).
- **`embedding`** (`VECTOR(1024)`, HNSW-indexed): The 1,024-dimensional AI embedding vector used for semantic similarity search (`<=>` cosine distance).

### Sample Table Data

#### `documents`
| id | filename | status | page_count | chunk_count | file_size_bytes | s3_key |
|---|---|---|---:|---:|---:|---|
| `a884d0bf-2b6d-4e15-b6c3-8ae7f58c316c` | `architecture-guide.pdf` | `ready` | 2 | 4 | 73027 | `documents/a884d0bf-2b6d-4e15-b6c3-8ae7f58c316c/architecture-guide.pdf` |

#### `document_chunks`
| document_id | page_number | chunk_index | token_count | vector_dims | embedding (preview) | search_vector (preview) | content (preview) |
|---|---:|---:|---:|---:|---|---|---|
| `a884d0bf-...` | 1 | 0 | 133 | 1024 | `[-0.01524,-0.00308,-0.00851,...]` | `'combin':3 'cosin':5 'full':8 'hybrid':1 'pgvector':4 'search':2,10 ...` | `Hybrid search combines pgvector cosine similarity with PostgreSQL full-text search...` |
| `a884d0bf-...` | 2 | 3 | 81 | 1024 | `[-0.03938,-0.00416,-0.01766,...]` | `'fusion':3 'k':10 'keyword':7 'merg':4 'rank':2,8 'reciproc':1 ...` | `Reciprocal Rank Fusion merges vector and keyword ranks using k=60...` |

#### `chat_sessions`
| id | title | created_at (UTC) |
|---|---|---|
| `eebe45ab-c857-42bb-a169-7c7d85546bdc` | `How does hybrid search rank chunks?` | `2026-12-06 05:41:49+00` |

#### `chat_messages`
| session_id | role | citations (count) | usage | content (preview) |
|---|---|---:|---|---|
| `eebe45ab-...` | `user` | 0 | `null` | `How does hybrid search rank chunks?` |
| `eebe45ab-...` | `assistant` | 2 | `{"inputTokens": 783, "outputTokens": 100, "totalTokens": 883}` | `Hybrid search combines pgvector cosine similarity and PostgreSQL FTS via RRF [1][2]...` |

## Notes and Limitations

- **Text-based PDFs**: PDFs must contain an embedded text layer; image-only scanned PDFs fail indexing with a clear error message because OCR is not included in v1.
- **Switching Embedding Providers**: If you switch `AI_PROVIDER` between `gemini` and `bedrock` after indexing documents, click **Re-index** on existing documents so all vectors share the same embedding space.

## Verification

- Backend unit & route tests + linter:
  ```bash
  cd backend
  uv run pytest -v
  uv run ruff check .
  ```
- Frontend lint & production build:
  ```bash
  cd frontend
  npm run lint
  npm run build
  ```
