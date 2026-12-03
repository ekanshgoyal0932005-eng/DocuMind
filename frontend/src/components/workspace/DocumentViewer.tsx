
import { useEffect, useRef, useState } from "react";
import * as pdfjsLib from "pdfjs-dist";
import pdfWorkerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import {
  ChevronLeft,
  ChevronRight,
  FileText,
  ScanText,
  Sparkles,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useClerkSafeAuth } from "@/lib/auth";
import { useUIStore } from "@/stores/uiStore";
import type { DocumentDetail } from "@/types/api";

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

interface DocumentViewerProps {
  document: DocumentDetail;
}

function renderHighlightedText(text: string, snippet: string) {
  if (!snippet?.trim()) return text;

  const escapedSnippet = snippet
    .trim()
    .split(/\s+/)
    .map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
    .join("\\s+");

  try {
    const regex = new RegExp(escapedSnippet, "i");
    const match = regex.exec(text);

    if (!match || match.index === undefined) return text;

    const start = match.index;
    const end = start + match[0].length;

    return (
      <>
        {text.slice(0, start)}
        <mark className="rounded bg-yellow-300 px-1 py-0.5 text-black ring-2 ring-yellow-400">
          {text.slice(start, end)}
        </mark>
        {text.slice(end)}
      </>
    );
  } catch {
    return text;
  }
}

export function DocumentViewer({ document }: DocumentViewerProps) {
  const { getToken } = useClerkSafeAuth();

  const {
    activeViewerPage,
    setActiveViewerPage,
    highlightedCitation,
    setHighlightedCitation,
  } = useUIStore();

  const [viewMode, setViewMode] = useState<"visual" | "text">(
    document.file_type === "pdf" ? "visual" : "text"
  );
  const [scale, setScale] = useState(1.1);
  const [pdfDoc, setPdfDoc] = useState<pdfjsLib.PDFDocumentProxy | null>(null);
  const [pdfLoading, setPdfLoading] = useState(false);
  const [pdfError, setPdfError] = useState<string | null>(null);
  const [pdfRenderError, setPdfRenderError] = useState<string | null>(null);

  const canvasRef = useRef<HTMLCanvasElement>(null);

  const totalPages = Math.max(
    1,
    pdfDoc?.numPages ||
      document.page_count ||
      document.pages_preview.length ||
      1
  );

  const currentPage = Math.min(Math.max(1, activeViewerPage), totalPages);

  useEffect(() => {
    setActiveViewerPage(1);
    setHighlightedCitation(null);
    setViewMode(document.file_type === "pdf" ? "visual" : "text");
    setScale(1.1);
  }, [
    document.id,
    document.file_type,
    setActiveViewerPage,
    setHighlightedCitation,
  ]);

  useEffect(() => {
    if (
      !highlightedCitation ||
      highlightedCitation.document_id !== document.id
    ) {
      return;
    }

    setActiveViewerPage(highlightedCitation.page_number);
    setViewMode("text");
  }, [highlightedCitation, document.id, setActiveViewerPage]);

  // Load PDF and release resources on cleanup.
  useEffect(() => {
    if (document.file_type !== "pdf") {
      setPdfDoc(null);
      setPdfLoading(false);
      setPdfError(null);
      return;
    }

    let cancelled = false;
    let objectUrl: string | null = null;
    let loadingTask: pdfjsLib.PDFDocumentLoadingTask | null = null;
    let loadedDocument: pdfjsLib.PDFDocumentProxy | null = null;

    setPdfDoc(null);
    setPdfLoading(true);
    setPdfError(null);
    setPdfRenderError(null);

    async function loadPdf() {
      try {
        objectUrl = await api.fetchDocumentFileBlob(document.id, getToken);

        if (cancelled) {
          URL.revokeObjectURL(objectUrl);
          return;
        }

        loadingTask = pdfjsLib.getDocument(objectUrl);
        loadedDocument = await loadingTask.promise;

        if (cancelled) {
          await loadedDocument.destroy();
          return;
        }

        setPdfDoc(loadedDocument);
      } catch (err) {
        if (!cancelled) {
          setPdfError(
            err instanceof Error
              ? err.message
              : "Could not render PDF preview."
          );
        }
      } finally {
        if (!cancelled) {
          setPdfLoading(false);
        }
      }
    }

    void loadPdf();

    return () => {
      cancelled = true;

      if (loadedDocument) {
        void loadedDocument.destroy().catch(() => {});
      } else if (loadingTask) {
        void loadingTask.destroy().catch(() => {});
      }

      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [document.id, document.file_type, getToken]);

  // Render the selected PDF page.
  useEffect(() => {
    if (!pdfDoc || viewMode !== "visual") return;

    let cancelled = false;
    let renderTask: pdfjsLib.RenderTask | null = null;
    let pageProxy: pdfjsLib.PDFPageProxy | null = null;

    setPdfRenderError(null);

    async function renderPage() {
      try {
        if (!pdfDoc || !canvasRef.current) return;

        pageProxy = await pdfDoc.getPage(currentPage);

        if (cancelled || !canvasRef.current) return;

        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const viewport = pageProxy.getViewport({ scale });

        const canvas = canvasRef.current;
        const ctx = canvas.getContext("2d");

        if (!ctx) {
          throw new Error("Unable to initialize PDF canvas.");
        }

        canvas.width = Math.floor(viewport.width * dpr);
        canvas.height = Math.floor(viewport.height * dpr);
        canvas.style.width = `${Math.floor(viewport.width)}px`;
        canvas.style.height = `${Math.floor(viewport.height)}px`;

        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

        renderTask = pageProxy.render({
          canvasContext: ctx,
          viewport,
        });

        await renderTask.promise;
      } catch (err) {
        const isCancelled =
          err instanceof Error &&
          err.name === "RenderingCancelledException";

        if (!cancelled && !isCancelled) {
          setPdfRenderError(
            err instanceof Error
              ? err.message
              : "Unable to render this PDF page."
          );
        }
      } finally {
        pageProxy?.cleanup();
      }
    }

    void renderPage();

    return () => {
      cancelled = true;
      renderTask?.cancel();
    };
  }, [pdfDoc, currentPage, scale, viewMode]);

  const currentPreview =
    document.pages_preview.find((p) => p.page_number === currentPage) ||
    document.pages_preview[currentPage - 1];

  const isCitationOnCurrentPage =
    highlightedCitation &&
    highlightedCitation.document_id === document.id &&
    highlightedCitation.page_number === currentPage;

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-xl border border-border bg-card shadow-subtle">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-3 py-2">
        <div className="flex min-w-0 items-center gap-2">
          <FileText className="h-4 w-4 shrink-0 text-primary" />

          <span className="truncate text-xs font-medium">
            {document.original_filename}
          </span>

          {document.ocr_applied && (
            <Badge variant="secondary" className="text-[10px]">
              <ScanText className="h-3 w-3" /> OCR
            </Badge>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          {document.file_type === "pdf" && (
            <div className="mr-1 inline-flex rounded-md border border-border bg-muted p-0.5">
              <button
                type="button"
                onClick={() => setViewMode("visual")}
                className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                  viewMode === "visual"
                    ? "bg-background text-foreground shadow-subtle"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                PDF
              </button>

              <button
                type="button"
                onClick={() => setViewMode("text")}
                className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                  viewMode === "text"
                    ? "bg-background text-foreground shadow-subtle"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                Extracted Text
              </button>
            </div>
          )}

          {viewMode === "visual" && document.file_type === "pdf" && (
            <>
              <Button
                variant="ghost"
                size="icon"
                className="h-7 w-7"
                onClick={() =>
                  setScale((s) =>
                    Math.max(0.6, Number((s - 0.15).toFixed(2)))
                  )
                }
                aria-label="Zoom out"
              >
                <ZoomOut className="h-3.5 w-3.5" />
              </Button>

              <span className="w-10 text-center font-mono text-[11px] text-muted-foreground">
                {Math.round(scale * 100)}%
              </span>

              <Button
                variant="ghost"
                size="icon"
                className="h-7 w-7"
                onClick={() =>
                  setScale((s) =>
                    Math.min(2.2, Number((s + 0.15).toFixed(2)))
                  )
                }
                aria-label="Zoom in"
              >
                <ZoomIn className="h-3.5 w-3.5" />
              </Button>
            </>
          )}

          <div className="ml-1 flex items-center gap-1 rounded-md border border-border px-1 py-0.5">
            <Button
              variant="ghost"
              size="icon"
              className="h-6 w-6"
              disabled={currentPage <= 1}
              onClick={() => setActiveViewerPage(currentPage - 1)}
              aria-label="Previous page"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </Button>

            <span className="px-1 font-mono text-[11px] text-muted-foreground">
              {currentPage} / {totalPages}
            </span>

            <Button
              variant="ghost"
              size="icon"
              className="h-6 w-6"
              disabled={currentPage >= totalPages}
              onClick={() => setActiveViewerPage(currentPage + 1)}
              aria-label="Next page"
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      </div>

      {isCitationOnCurrentPage && highlightedCitation && (
        <div className="flex items-start justify-between gap-2 border-b border-primary/20 bg-primary/5 px-3.5 py-2 text-xs">
          <div className="min-w-0">
            <span className="inline-flex items-center gap-1 font-medium text-primary">
              <Sparkles className="h-3 w-3" />
              Citation [{highlightedCitation.index}] • Page{" "}
              {highlightedCitation.page_number}
            </span>

            <p className="mt-0.5 line-clamp-2 text-[11px] text-muted-foreground">
              “{highlightedCitation.snippet}”
            </p>
          </div>

          <button
            type="button"
            onClick={() => setHighlightedCitation(null)}
            className="shrink-0 text-[11px] text-muted-foreground hover:text-foreground"
          >
            Dismiss
          </button>
        </div>
      )}

      <div className="flex-1 overflow-auto bg-muted/30 p-4">
        {viewMode === "visual" && document.file_type === "pdf" ? (
          pdfLoading ? (
            <div className="mx-auto max-w-lg space-y-3">
              <Skeleton className="h-[520px] w-full rounded-lg" />
            </div>
          ) : pdfError || pdfRenderError ? (
            <div className="mx-auto max-w-xl rounded-lg border border-border bg-background p-5 text-xs text-muted-foreground">
              <p className="font-medium text-foreground">
                Showing extracted text view
              </p>

              <p className="mt-1">{pdfError || pdfRenderError}</p>

              <div className="mt-4 whitespace-pre-wrap leading-relaxed text-foreground">
                {currentPreview?.text || "No text available for this page."}
              </div>
            </div>
          ) : (
            <div className="flex justify-center">
              <div className="relative rounded-md border border-border bg-white shadow-elevated">
                <canvas ref={canvasRef} className="block rounded-md" />
              </div>
            </div>
          )
        ) : (
          <div className="mx-auto max-w-2xl rounded-xl border border-border bg-background p-6 shadow-subtle">
            <div className="mb-4 flex items-center justify-between border-b border-border pb-2 text-xs text-muted-foreground">
              <span>Page {currentPage}</span>

              {currentPreview?.ocr_used && (
                <Badge variant="secondary">OCR Extracted</Badge>
              )}
            </div>

            {currentPreview?.text ? (
              <div className="whitespace-pre-wrap text-sm leading-relaxed text-foreground">
                {isCitationOnCurrentPage && highlightedCitation
                  ? renderHighlightedText(
                      currentPreview.text,
                      highlightedCitation.snippet
                    )
                  : currentPreview.text}
              </div>
            ) : (
              <p className="text-xs text-muted-foreground">
                No text extracted on this page.
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
