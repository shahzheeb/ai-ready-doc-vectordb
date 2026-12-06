"use client";

import { useCallback, useEffect, useState } from "react";
import { Database, FileSearch, MessageSquare, Sparkles } from "lucide-react";
import { ChatPanel } from "@/components/ChatPanel";
import { DocumentSidebar } from "@/components/DocumentSidebar";
import { PdfViewerDrawer } from "@/components/PdfViewerDrawer";
import { SearchPanel } from "@/components/SearchPanel";
import { fetchHealth, listDocuments } from "@/lib/api";
import type { DocumentItem, HealthStatus, PdfPreviewTarget } from "@/types";

export default function HomePage() {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [activeTab, setActiveTab] = useState<"chat" | "search">("chat");
  const [previewTarget, setPreviewTarget] = useState<PdfPreviewTarget | null>(null);
  const [health, setHealth] = useState<HealthStatus | null>(null);

  const refreshDocuments = useCallback(async () => {
    try {
      const docs = await listDocuments();
      setDocuments(docs);
      setSelectedDocIds((prev) =>
        prev.filter((id) => docs.some((d) => d.id === id && d.status === "ready"))
      );
    } catch {
      // keep existing UI state if backend is momentarily unreachable
    }
  }, []);

  useEffect(() => {
    void refreshDocuments();
    void fetchHealth().then(setHealth).catch(() => setHealth(null));
  }, [refreshDocuments]);

  useEffect(() => {
    const hasInFlight = documents.some(
      (doc) => doc.status === "pending" || doc.status === "processing"
    );
    if (!hasInFlight) return;

    const timer = setInterval(() => {
      void refreshDocuments();
    }, 2500);
    return () => clearInterval(timer);
  }, [documents, refreshDocuments]);

  function handleToggleSelect(id: string) {
    setSelectedDocIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  }

  const readyDocCount = documents.filter((d) => d.status === "ready").length;

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-slate-950 text-slate-100">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900/90 px-4 py-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/20 text-sky-400">
            <Sparkles className="h-4 w-4" />
          </div>
          <div>
            <h1 className="text-sm font-semibold tracking-tight text-slate-100">
              Intelligent Document Vector Workspace
            </h1>
            <p className="text-[11px] text-slate-400">
              PostgreSQL pgvector + Amazon S3 + {health?.ai_provider === "bedrock" ? "Amazon Bedrock" : "Google Gemini"}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex rounded-xl border border-slate-800 bg-slate-950 p-1">
            <button
              onClick={() => setActiveTab("chat")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                activeTab === "chat"
                  ? "bg-sky-500 text-slate-950"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <MessageSquare className="h-3.5 w-3.5" /> Q&amp;A Chat
            </button>
            <button
              onClick={() => setActiveTab("search")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                activeTab === "search"
                  ? "bg-sky-500 text-slate-950"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <FileSearch className="h-3.5 w-3.5" /> Hybrid Search
            </button>
          </div>

          {health && (
            <div
              className={`hidden sm:inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] ${
                health.status === "ok"
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : "border-amber-500/30 bg-amber-500/10 text-amber-300"
              }`}
              title={`DB: ${health.database} | pgvector: ${health.pgvector} | S3: ${health.s3}`}
            >
              <Database className="h-3 w-3" />
              <span>{health.status === "ok" ? "Connected" : "Degraded"}</span>
            </div>
          )}
        </div>
      </header>

      <main className="flex flex-1 flex-col overflow-hidden md:flex-row">
        <DocumentSidebar
          documents={documents}
          selectedDocIds={selectedDocIds}
          onToggleSelect={handleToggleSelect}
          onClearSelection={() => setSelectedDocIds([])}
          onRefresh={refreshDocuments}
          onPreview={setPreviewTarget}
        />

        <section className="flex-1 overflow-hidden bg-slate-950">
          {activeTab === "chat" ? (
            <ChatPanel
              selectedDocIds={selectedDocIds}
              readyDocCount={readyDocCount}
              onOpenCitation={setPreviewTarget}
            />
          ) : (
            <SearchPanel
              selectedDocIds={selectedDocIds}
              onOpenCitation={setPreviewTarget}
            />
          )}
        </section>
      </main>

      <PdfViewerDrawer target={previewTarget} onClose={() => setPreviewTarget(null)} />
    </div>
  );
}
