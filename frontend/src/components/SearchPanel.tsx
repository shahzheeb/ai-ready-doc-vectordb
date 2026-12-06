"use client";

import { useState } from "react";
import { ExternalLink, FileSearch, Loader2, Search } from "lucide-react";
import { searchDocuments } from "@/lib/api";
import type { PdfPreviewTarget, SearchMode, SearchResultChunk } from "@/types";

interface SearchPanelProps {
  selectedDocIds: string[];
  onOpenCitation: (target: PdfPreviewTarget) => void;
}

export function SearchPanel({ selectedDocIds, onOpenCitation }: SearchPanelProps) {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<SearchMode>("hybrid");
  const [topK, setTopK] = useState(6);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [results, setResults] = useState<SearchResultChunk[] | null>(null);

  async function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = query.trim();
    if (!trimmed) return;

    setLoading(true);
    setError(null);
    try {
      const response = await searchDocuments({
        query: trimmed,
        top_k: topK,
        mode,
        document_ids: selectedDocIds.length > 0 ? selectedDocIds : undefined,
      });
      setResults(response.results);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex h-full flex-col overflow-hidden p-4 md:p-6">
      <form onSubmit={(e) => void handleSearch(e)} className="space-y-3">
        <div className="flex flex-col gap-2 sm:flex-row">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search indexed PDFs by meaning, concepts, or exact keywords..."
              className="w-full rounded-xl border border-slate-700 bg-slate-900 py-2.5 pl-10 pr-4 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            disabled={loading || !query.trim()}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-sky-500 px-5 py-2.5 text-sm font-medium text-slate-950 transition hover:bg-sky-400 disabled:opacity-50"
          >
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileSearch className="h-4 w-4" />}
            Search
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs text-slate-400">
          <div className="flex items-center gap-1.5">
            <span>Mode:</span>
            {(["hybrid", "vector", "keyword"] as SearchMode[]).map((option) => (
              <button
                key={option}
                type="button"
                onClick={() => setMode(option)}
                className={`rounded-lg px-2.5 py-1 font-medium capitalize transition ${
                  mode === option
                    ? "bg-sky-500/20 text-sky-300 border border-sky-500/40"
                    : "bg-slate-900 text-slate-400 border border-slate-800 hover:text-slate-200"
                }`}
              >
                {option === "hybrid" ? "Hybrid (RRF)" : option}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-1.5">
            <span>Results:</span>
            <select
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              className="rounded-lg border border-slate-800 bg-slate-900 px-2 py-1 text-slate-200 focus:outline-none"
            >
              {[4, 6, 10, 15].map((n) => (
                <option key={n} value={n}>
                  Top {n}
                </option>
              ))}
            </select>
          </div>

          {selectedDocIds.length > 0 && (
            <span className="rounded-md bg-sky-500/10 px-2 py-0.5 text-sky-300">
              Filtered to {selectedDocIds.length} selected PDF{selectedDocIds.length > 1 ? "s" : ""}
            </span>
          )}
        </div>
      </form>

      {error && (
        <div className="mt-4 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
          {error}
        </div>
      )}

      <div className="mt-5 flex-1 overflow-y-auto space-y-3 pr-1">
        {results === null ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-10 text-center text-sm text-slate-400">
            Run a query to inspect ranked chunks from pgvector cosine similarity and PostgreSQL
            full-text search fused with Reciprocal Rank Fusion.
          </div>
        ) : results.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-10 text-center text-sm text-slate-400">
            No matching passages found in ready documents.
          </div>
        ) : (
          results.map((item, idx) => (
            <div
              key={item.chunk_id}
              className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 transition hover:border-slate-700"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="inline-flex h-6 w-6 items-center justify-center rounded-md bg-sky-500/20 text-xs font-semibold text-sky-300">
                    {idx + 1}
                  </span>
                  <span className="text-sm font-medium text-slate-100">{item.filename}</span>
                  <span className="rounded-md bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                    Page {item.page_number}
                  </span>
                </div>

                <div className="flex items-center gap-3 text-[11px] text-slate-400">
                  <span>RRF: {item.rrf_score.toFixed(4)}</span>
                  <span>Cosine: {item.vector_score.toFixed(3)}</span>
                  <span>FTS: {item.fts_score.toFixed(3)}</span>
                  <button
                    onClick={() =>
                      onOpenCitation({
                        documentId: item.document_id,
                        filename: item.filename,
                        pageNumber: item.page_number,
                        highlightSnippet: item.content,
                      })
                    }
                    className="inline-flex items-center gap-1 rounded-lg bg-slate-800 px-2.5 py-1 text-xs font-medium text-sky-300 hover:bg-slate-700"
                  >
                    Open Page <ExternalLink className="h-3 w-3" />
                  </button>
                </div>
              </div>
              <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-slate-300">
                {item.content}
              </p>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
