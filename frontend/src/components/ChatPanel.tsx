"use client";

import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import {
  BookOpen,
  Bot,
  Loader2,
  MessageSquarePlus,
  Send,
  Trash2,
  User,
} from "lucide-react";
import {
  deleteChatSession,
  getChatSession,
  listChatSessions,
  streamChatMessage,
} from "@/lib/api";
import type {
  ChatMessageItem,
  ChatSessionSummary,
  CitationItem,
  PdfPreviewTarget,
} from "@/types";

interface ChatPanelProps {
  selectedDocIds: string[];
  readyDocCount: number;
  onOpenCitation: (target: PdfPreviewTarget) => void;
}

export function ChatPanel({ selectedDocIds, readyDocCount, onOpenCitation }: ChatPanelProps) {
  const [sessions, setSessions] = useState<ChatSessionSummary[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  async function refreshSessions() {
    try {
      const data = await listChatSessions();
      setSessions(data);
    } catch {
      // non-fatal sidebar history refresh
    }
  }

  useEffect(() => {
    void refreshSessions();
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  async function handleSelectSession(sessionId: string) {
    setError(null);
    try {
      const detail = await getChatSession(sessionId);
      setActiveSessionId(detail.id);
      setMessages(detail.messages);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load session");
    }
  }

  async function handleDeleteSession(sessionId: string) {
    try {
      await deleteChatSession(sessionId);
      if (activeSessionId === sessionId) {
        setActiveSessionId(null);
        setMessages([]);
      }
      await refreshSessions();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete session");
    }
  }

  function handleNewChat() {
    setActiveSessionId(null);
    setMessages([]);
    setError(null);
  }

  async function handleSend(e: React.FormEvent) {
    e.preventDefault();
    const question = input.trim();
    if (!question || streaming) return;

    setInput("");
    setError(null);
    setStreaming(true);

    const userMsgId = `local-user-${Date.now()}`;
    const assistantMsgId = `local-assistant-${Date.now()}`;

    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", content: question, citations: [] },
      { id: assistantMsgId, role: "assistant", content: "", citations: [] },
    ]);

    try {
      await streamChatMessage(
        {
          session_id: activeSessionId,
          message: question,
          top_k: 6,
          document_ids: selectedDocIds.length > 0 ? selectedDocIds : undefined,
        },
        {
          onSources: ({ session_id, citations }) => {
            setActiveSessionId(session_id);
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantMsgId ? { ...m, citations } : m))
            );
          },
          onToken: (delta) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, content: m.content + delta } : m
              )
            );
          },
          onDone: ({ session_id, usage }) => {
            setActiveSessionId(session_id);
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantMsgId ? { ...m, usage } : m))
            );
            void refreshSessions();
          },
          onError: (msg) => {
            setError(msg);
          },
        }
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Streaming request failed");
    } finally {
      setStreaming(false);
    }
  }

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="flex items-center justify-between border-b border-slate-800 px-4 py-2.5 bg-slate-900/40">
        <div className="flex items-center gap-2 overflow-x-auto">
          <button
            onClick={handleNewChat}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:border-sky-500/60"
          >
            <MessageSquarePlus className="h-3.5 w-3.5 text-sky-400" /> New Chat
          </button>

          {sessions.slice(0, 6).map((s) => (
            <div
              key={s.id}
              className={`group inline-flex shrink-0 items-center gap-1 rounded-lg border px-2.5 py-1 text-xs transition ${
                activeSessionId === s.id
                  ? "border-sky-500/50 bg-sky-500/15 text-sky-200"
                  : "border-slate-800 bg-slate-900/60 text-slate-400 hover:text-slate-200"
              }`}
            >
              <button
                onClick={() => void handleSelectSession(s.id)}
                className="max-w-[140px] truncate text-left"
                title={s.title}
              >
                {s.title}
              </button>
              <button
                onClick={() => void handleDeleteSession(s.id)}
                className="opacity-0 group-hover:opacity-100 text-slate-500 hover:text-rose-300"
                title="Delete session"
              >
                <Trash2 className="h-3 w-3" />
              </button>
            </div>
          ))}
        </div>

        {selectedDocIds.length > 0 && (
          <span className="ml-2 shrink-0 rounded-md bg-sky-500/15 px-2 py-0.5 text-[11px] text-sky-300">
            Scoped: {selectedDocIds.length} PDF{selectedDocIds.length > 1 ? "s" : ""}
          </span>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-4 md:p-6 space-y-5">
        {messages.length === 0 ? (
          <div className="mx-auto mt-12 max-w-xl rounded-2xl border border-slate-800 bg-slate-900/50 p-8 text-center">
            <Bot className="mx-auto h-8 w-8 text-sky-400" />
            <h3 className="mt-3 text-base font-semibold text-slate-100">
              Ask Questions Across Your PDFs
            </h3>
            <p className="mt-1.5 text-sm text-slate-400">
              Retrieves relevant chunks via pgvector + PostgreSQL full-text RRF and streams
              grounded answers from Amazon Bedrock Claude with clickable page citations.
            </p>
            <p className="mt-3 text-xs text-slate-500">
              {readyDocCount === 0
                ? "Upload and index at least one PDF in the Document Library to start."
                : `${readyDocCount} ready PDF${readyDocCount > 1 ? "s" : ""} available for Q&A.`}
            </p>
          </div>
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex gap-3 ${msg.role === "user" ? "justify-end" : "justify-start"}`}
            >
              {msg.role === "assistant" && (
                <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-sky-500/15 text-sky-300">
                  <Bot className="h-4 w-4" />
                </div>
              )}

              <div
                className={`max-w-3xl rounded-2xl px-4 py-3 text-sm ${
                  msg.role === "user"
                    ? "bg-sky-600/25 border border-sky-500/40 text-slate-100"
                    : "bg-slate-900/80 border border-slate-800 text-slate-200 w-full"
                }`}
              >
                {msg.role === "user" ? (
                  <p className="whitespace-pre-wrap">{msg.content}</p>
                ) : (
                  <>
                    {msg.content ? (
                      <div className="prose prose-invert prose-sm max-w-none leading-relaxed">
                        <ReactMarkdown>{msg.content}</ReactMarkdown>
                      </div>
                    ) : (
                      <div className="flex items-center gap-2 text-xs text-slate-400">
                        <Loader2 className="h-3.5 w-3.5 animate-spin text-sky-400" />
                        Retrieving citations and streaming response...
                      </div>
                    )}

                    {msg.citations && msg.citations.length > 0 && (
                      <div className="mt-4 border-t border-slate-800 pt-3">
                        <p className="mb-2 flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-slate-400">
                          <BookOpen className="h-3.5 w-3.5 text-sky-400" /> Sources
                        </p>
                        <div className="flex flex-wrap gap-2">
                          {msg.citations.map((cit: CitationItem) => (
                            <button
                              key={cit.chunk_id}
                              onClick={() =>
                                onOpenCitation({
                                  documentId: cit.document_id,
                                  filename: cit.filename,
                                  pageNumber: cit.page_number,
                                  highlightSnippet: cit.snippet,
                                })
                              }
                              title={cit.snippet}
                              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950/70 px-2.5 py-1 text-xs text-slate-200 transition hover:border-sky-500/60 hover:text-sky-300"
                            >
                              <span className="font-semibold text-sky-400">
                                [{cit.citation_index}]
                              </span>
                              <span className="max-w-[180px] truncate">{cit.filename}</span>
                              <span className="text-slate-400">p.{cit.page_number}</span>
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {msg.usage && (
                      <div className="mt-2 text-[11px] text-slate-500">
                        Tokens: {msg.usage.inputTokens ?? 0} in / {msg.usage.outputTokens ?? 0} out
                      </div>
                    )}
                  </>
                )}
              </div>

              {msg.role === "user" && (
                <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-800 text-slate-300">
                  <User className="h-4 w-4" />
                </div>
              )}
            </div>
          ))
        )}
        <div ref={bottomRef} />
      </div>

      {error && (
        <div className="mx-4 mb-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}

      <form
        onSubmit={(e) => void handleSend(e)}
        className="border-t border-slate-800 bg-slate-900/60 p-4"
      >
        <div className="mx-auto flex max-w-4xl items-center gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={
              readyDocCount > 0
                ? "Ask a question about your uploaded PDFs..."
                : "Upload a PDF to begin asking questions..."
            }
            disabled={streaming}
            className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-4 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none disabled:opacity-60"
          />
          <button
            type="submit"
            disabled={streaming || !input.trim() || readyDocCount === 0}
            className="inline-flex items-center gap-1.5 rounded-xl bg-sky-500 px-4 py-2.5 text-sm font-medium text-slate-950 transition hover:bg-sky-400 disabled:opacity-50"
          >
            {streaming ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            Send
          </button>
        </div>
      </form>
    </div>
  );
}
