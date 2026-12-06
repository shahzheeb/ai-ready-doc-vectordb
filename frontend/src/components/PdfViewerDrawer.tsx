"use client";

import { useEffect, useState } from "react";
import { ExternalLink, FileText, Loader2, X } from "lucide-react";
import { getDocumentViewUrl } from "@/lib/api";
import type { PdfPreviewTarget } from "@/types";

interface PdfViewerDrawerProps {
  target: PdfPreviewTarget | null;
  onClose: () => void;
}

export function PdfViewerDrawer({ target, onClose }: PdfViewerDrawerProps) {
  const [url, setUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!target) {
      setUrl(null);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);

    void getDocumentViewUrl(target.documentId)
      .then((res) => {
        if (!cancelled) {
          setUrl(`${res.url}#page=${target.pageNumber}`);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load PDF preview");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [target]);

  if (!target) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-xs">
      <div className="flex h-full w-full max-w-3xl flex-col border-l border-slate-800 bg-slate-950 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
          <div className="flex items-center gap-2 min-w-0">
            <FileText className="h-4 w-4 shrink-0 text-sky-400" />
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-slate-100">{target.filename}</p>
              <p className="text-xs text-slate-400">Page {target.pageNumber}</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {url && (
              <a
                href={url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-300 hover:border-sky-500/60 hover:text-sky-300"
              >
                New Tab <ExternalLink className="h-3 w-3" />
              </a>
            )}
            <button
              onClick={onClose}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
              aria-label="Close PDF preview"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {target.highlightSnippet && (
          <div className="border-b border-slate-800 bg-slate-900/70 px-4 py-2.5">
            <p className="text-[11px] font-medium uppercase tracking-wider text-sky-400">
              Cited Excerpt
            </p>
            <p className="mt-1 line-clamp-3 text-xs text-slate-300">{target.highlightSnippet}</p>
          </div>
        )}

        <div className="relative flex-1 bg-slate-900">
          {loading && (
            <div className="flex h-full items-center justify-center gap-2 text-sm text-slate-400">
              <Loader2 className="h-5 w-5 animate-spin text-sky-400" />
              Generating presigned S3 view URL...
            </div>
          )}
          {error && (
            <div className="p-6 text-sm text-rose-300">{error}</div>
          )}
          {!loading && !error && url && (
            <iframe
              key={url}
              src={url}
              title={`${target.filename} page ${target.pageNumber}`}
              className="h-full w-full border-0"
            />
          )}
        </div>
      </div>
    </div>
  );
}
