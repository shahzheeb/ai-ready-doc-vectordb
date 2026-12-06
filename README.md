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
