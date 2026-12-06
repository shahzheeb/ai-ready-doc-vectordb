export type DocumentStatus = "pending" | "processing" | "ready" | "failed";

export interface DocumentItem {
  id: string;
  filename: string;
  content_type: string;
  file_size_bytes: number;
  s3_bucket: string;
  s3_key: string;
  status: DocumentStatus;
  error_message: string | null;
  page_count: number;
  chunk_count: number;
  created_at: string;
  updated_at: string;
}

export interface PresignedUrlResponse {
  document_id: string;
  filename: string;
  url: string;
  expires_in: number;
}

export type SearchMode = "hybrid" | "vector" | "keyword";

export interface SearchResultChunk {
  chunk_id: string;
  document_id: string;
  filename: string;
  page_number: number;
  chunk_index: number;
  content: string;
  vector_score: number;
  fts_score: number;
  rrf_score: number;
}

export interface SearchResponse {
  query: string;
  mode: SearchMode;
  results: SearchResultChunk[];
}

export interface CitationItem {
  citation_index: number;
  chunk_id: string;
  document_id: string;
  filename: string;
  page_number: number;
  snippet: string;
  vector_score: number;
  fts_score: number;
  rrf_score: number;
}

export interface ChatMessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: CitationItem[];
  usage?: {
    inputTokens?: number;
    outputTokens?: number;
    totalTokens?: number;
  } | null;
  created_at?: string;
}

export interface ChatSessionSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatSessionDetail extends ChatSessionSummary {
  messages: ChatMessageItem[];
}

export interface HealthStatus {
  status: "ok" | "degraded";
  database: string;
  pgvector: string;
  s3: string;
  ai_provider: string;
  embedding_model: string;
  chat_model: string;
  ai_configured: boolean;
  aws_region: string;
}

export interface PdfPreviewTarget {
  documentId: string;
  filename: string;
  pageNumber: number;
  highlightSnippet?: string;
}
