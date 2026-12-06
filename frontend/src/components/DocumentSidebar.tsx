"use client";

import { useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Eye,
  FileText,
  Loader2,
  RefreshCw,
  Trash2,
  Upload,
} from "lucide-react";
import { deleteDocument, reindexDocument, uploadDocument } from "@/lib/api";
import type { DocumentItem, PdfPreviewTarget } from "@/types";

interface DocumentSidebarProps {
  documents: DocumentItem[];
  selectedDocIds: string[];
  onToggleSelect: (id: string) => void;
  onClearSelection: () => void;
  onRefresh: () => Promise<void>;
  onPreview: (target: PdfPreviewTarget) => void;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function StatusBadge({ status }: { status: DocumentItem["status"] }) {
  if (status === "ready") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
        <CheckCircle2 className="h-3 w-3" /> Ready
      </span>
    );
  }
  if (status === "processing") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-sky-500/15 px-2 py-0.5 text-[11px] font-medium text-sky-300">
        <Loader2 className="h-3 w-3 animate-spin" /> Indexing
      </span>
    );
  }
  if (status === "failed") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/15 px-2 py-0.5 text-[11px] font-medium text-rose-300">
        <AlertCircle className="h-3 w-3" /> Failed
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2 py-0.5 text-[11px] font-medium text-amber-300">
      <Clock className="h-3 w-3" /> Queued
    </span>
  );
}

export function DocumentSidebar({
  documents,
  selectedDocIds,
  onToggleSelect,
  onClearSelection,
  onRefresh,
  onPreview,
}: DocumentSidebarProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  async function handleFiles(files: FileList | null) {
    if (!files || files.length === 0) return;
    setUploadError(null);
    setUploading(true);
    try {
      for (const file of Array.from(files)) {
        await uploadDocument(file);
      }
      await onRefresh();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  async function handleDelete(doc: DocumentItem) {
    setBusyId(doc.id);
    try {
      await deleteDocument(doc.id);
      await onRefresh();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setBusyId(null);
    }
  }

  async function handleReindex(doc: DocumentItem) {
    setBusyId(doc.id);
    try {
      await reindexDocument(doc.id);
      await onRefresh();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Re-index failed");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <aside className="flex h-full w-full flex-col border-r border-slate-800 bg-slate-900/70 md:w-80 lg:w-96 shrink-0">
      <div className="border-b border-slate-800 p-4">
        <div className="flex items-center justify-between mb-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-100">Document Library</h2>
            <p className="text-xs text-slate-400">
              {documents.length} PDF{documents.length === 1 ? "" : "s"} in S3 + pgvector
            </p>
          </div>
          {selectedDocIds.length > 0 && (
            <button
              onClick={onClearSelection}
              className="text-xs font-medium text-sky-400 hover:text-sky-300"
            >
              Clear scope ({selectedDocIds.length})
            </button>
          )}
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            void handleFiles(e.dataTransfer.files);
          }}
          onClick={() => inputRef.current?.click()}
          className={`cursor-pointer rounded-xl border-2 border-dashed p-4 text-center transition ${
            dragging
              ? "border-sky-400 bg-sky-500/10"
              : "border-slate-700 bg-slate-950/50 hover:border-slate-500"
          }`}
        >
          <input
            ref={inputRef}
            type="file"
            accept="application/pdf,.pdf"
            multiple
            className="hidden"
            onChange={(e) => void handleFiles(e.target.files)}
          />
          <div className="flex flex-col items-center gap-1.5">
            {uploading ? (
              <Loader2 className="h-5 w-5 animate-spin text-sky-400" />
            ) : (
              <Upload className="h-5 w-5 text-sky-400" />
            )}
            <span className="text-xs font-medium text-slate-200">
              {uploading ? "Uploading to S3..." : "Drop PDFs here or click to upload"}
            </span>
            <span className="text-[11px] text-slate-500">Max 50 MB per PDF</span>
          </div>
        </div>

        {uploadError && (
          <div className="mt-2 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
            {uploadError}
          </div>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-2">
        {documents.length === 0 ? (
          <div className="rounded-xl border border-slate-800/80 bg-slate-950/40 p-6 text-center text-xs text-slate-500">
            No PDFs uploaded yet. Upload a document to start indexing with Bedrock Titan V2.
          </div>
        ) : (
          documents.map((doc) => {
            const checked = selectedDocIds.includes(doc.id);
            const isBusy = busyId === doc.id;
            return (
              <div
                key={doc.id}
                className={`rounded-xl border p-3 transition ${
                  checked
                    ? "border-sky-500/60 bg-sky-500/10"
                    : "border-slate-800 bg-slate-950/50 hover:border-slate-700"
                }`}
              >
                <div className="flex items-start gap-2.5">
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={doc.status !== "ready"}
                    onChange={() => onToggleSelect(doc.id)}
                    title={
                      doc.status === "ready"
                        ? "Include in search/chat scope"
                        : "Available once indexed"
                    }
                    className="mt-1 h-4 w-4 rounded border-slate-600 bg-slate-900 text-sky-500 focus:ring-sky-500"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <FileText className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                      <p className="truncate text-xs font-medium text-slate-100" title={doc.filename}>
                        {doc.filename}
                      </p>
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-2">
                      <StatusBadge status={doc.status} />
                      <span className="text-[11px] text-slate-500">
                        {formatBytes(doc.file_size_bytes)}
                      </span>
                      {doc.status === "ready" && (
                        <span className="text-[11px] text-slate-400">
                          {doc.page_count}p / {doc.chunk_count} chunks
                        </span>
                      )}
                    </div>
                    {doc.error_message && (
                      <p className="mt-1.5 text-[11px] text-rose-300 line-clamp-2">
                        {doc.error_message}
                      </p>
                    )}
                  </div>
                </div>

                <div className="mt-2.5 flex items-center justify-end gap-1 border-t border-slate-800/70 pt-2">
                  <button
                    onClick={() =>
                      onPreview({
                        documentId: doc.id,
                        filename: doc.filename,
                        pageNumber: 1,
                      })
                    }
                    className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
                  >
                    <Eye className="h-3 w-3" /> View
                  </button>
                  <button
                    onClick={() => void handleReindex(doc)}
                    disabled={isBusy}
                    className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800 disabled:opacity-50"
                  >
                    <RefreshCw className={`h-3 w-3 ${isBusy ? "animate-spin" : ""}`} /> Re-index
                  </button>
                  <button
                    onClick={() => void handleDelete(doc)}
                    disabled={isBusy}
                    className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] text-rose-300 hover:bg-rose-500/15 disabled:opacity-50"
                  >
                    <Trash2 className="h-3 w-3" /> Delete
                  </button>
                </div>
              </div>
            );
          })
        )}
      </div>
    </aside>
  );
}
