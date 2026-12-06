# Intelligent Document Vector App

Full-stack PDF semantic search and RAG Q&A web application powered by **FastAPI**, **Next.js (TypeScript)**, **PostgreSQL + pgvector**, **Amazon S3**, and **Amazon Bedrock** (`amazon.titan-embed-text-v2:0` + `us.anthropic.claude-sonnet-4-6` via `ConverseStream`).

## Architecture

- **Backend (`backend/`)**: Python 3.12+ (`uv`), FastAPI, SQLAlchemy 2.0 async (`psycopg` v3), Alembic, `pymupdf`, `boto3`.
- **Database**: PostgreSQL 16 with `pgvector` (`VECTOR(1024)` + HNSW cosine index) and native `TSVECTOR` + GIN index, combined via Reciprocal Rank Fusion (RRF).
- **Storage**: Amazon S3 for PDF persistence and short-lived presigned GET URLs for browser preview.
- **Frontend (`frontend/`)**: Next.js App Router, React 19, TypeScript, Tailwind CSS with drag-and-drop PDF upload, hybrid/vector/keyword search, streaming Q&A chat, and a page-jumping PDF citation drawer.

## Quick Start

### 1. Environment Configuration

```bash
cp .env.example .env
```

Update `S3_BUCKET_NAME`, `AWS_REGION` (default `us-east-1`), and `AWS_PROFILE` (if not using default environment/instance credentials) in `.env`.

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

### 4. Start the Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000` in your browser.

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
