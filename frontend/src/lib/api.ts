import type {
  ChatSessionDetail,
  ChatSessionSummary,
  CitationItem,
  DocumentItem,
  HealthStatus,
  PresignedUrlResponse,
  SearchMode,
  SearchResponse,
} from "@/types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "http://localhost:8000";

async function parseErrorDetail(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
  } catch {
    // ignore JSON parse errors on non-JSON responses
  }
  return `Request failed with status ${res.status}`;
}

export async function fetchHealth(): Promise<HealthStatus> {
  const res = await fetch(`${API_BASE}/api/health`, { cache: "no-store" });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function listDocuments(): Promise<DocumentItem[]> {
  const res = await fetch(`${API_BASE}/api/documents`, { cache: "no-store" });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function uploadDocument(file: File): Promise<DocumentItem> {
  const formData = new FormData();
  formData.append("file", file);

  const res = await fetch(`${API_BASE}/api/documents/upload`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function reindexDocument(documentId: string): Promise<DocumentItem> {
  const res = await fetch(`${API_BASE}/api/documents/${documentId}/reindex`, {
    method: "POST",
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function deleteDocument(documentId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/api/documents/${documentId}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
}

export async function getDocumentViewUrl(documentId: string): Promise<PresignedUrlResponse> {
  const res = await fetch(`${API_BASE}/api/documents/${documentId}/view-url`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function searchDocuments(params: {
  query: string;
  top_k?: number;
  mode?: SearchMode;
  document_ids?: string[];
}): Promise<SearchResponse> {
  const res = await fetch(`${API_BASE}/api/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function listChatSessions(): Promise<ChatSessionSummary[]> {
  const res = await fetch(`${API_BASE}/api/chat/sessions`, { cache: "no-store" });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function getChatSession(sessionId: string): Promise<ChatSessionDetail> {
  const res = await fetch(`${API_BASE}/api/chat/sessions/${sessionId}`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function deleteChatSession(sessionId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/api/chat/sessions/${sessionId}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
}

export interface StreamCallbacks {
  onSources: (payload: { session_id: string; citations: CitationItem[] }) => void;
  onToken: (text: string) => void;
  onDone: (payload: {
    session_id: string;
    usage?: { inputTokens?: number; outputTokens?: number; totalTokens?: number } | null;
  }) => void;
  onError: (message: string) => void;
}

export async function streamChatMessage(
  params: {
    session_id?: string | null;
    message: string;
    top_k?: number;
    document_ids?: string[];
  },
  callbacks: StreamCallbacks
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });

  if (!res.ok || !res.body) {
    throw new Error(await parseErrorDetail(res));
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      const lines = frame.split("\n");
      let eventType = "message";
      let dataLine = "";

      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventType = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLine += line.slice(5).trim();
        }
      }

      if (!dataLine) continue;
      const parsed = JSON.parse(dataLine);

      if (eventType === "sources") {
        callbacks.onSources(parsed);
      } else if (eventType === "token") {
        callbacks.onToken(parsed.text ?? "");
      } else if (eventType === "done") {
        callbacks.onDone(parsed);
      } else if (eventType === "error") {
        callbacks.onError(parsed.message ?? "Streaming error");
      }
    }
  }
}
