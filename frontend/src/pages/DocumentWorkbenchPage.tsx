import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  BookOpen,
  FileText,
  GraduationCap,
  Info,
  Layers,
  ListChecks,
  MessageSquareText,
  PanelLeft,
  Sparkles,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@/components/ui/tabs";
import { StatusBadge } from "@/components/documents/StatusBadge";
import { ChatPanel } from "@/components/intelligence/ChatPanel";
import {
  EntitiesTab,
  QuizTab,
  SummaryTab,
} from "@/components/intelligence/IntelligenceTabs";
import { DocumentViewer } from "@/components/workspace/DocumentViewer";
import { api } from "@/lib/api";
import { useClerkSafeAuth } from "@/lib/auth";
import { cn, formatBytes, formatRelativeDate } from "@/lib/utils";
import { useUIStore } from "@/stores/uiStore";

export function DocumentWorkbenchPage() {
  const { documentId } = useParams<{ documentId: string }>();
  const { getToken } = useClerkSafeAuth();
  const { activeViewerPage, setActiveViewerPage } = useUIStore();

  const [mobileView, setMobileView] = useState<
    "viewer" | "intelligence" | "outline"
  >("intelligence");
  const [showContextRail, setShowContextRail] = useState(true);

  useEffect(() => {
    setMobileView("intelligence");
  }, [documentId]);

  const {
    data: doc,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["document", documentId],
    queryFn: () => api.getDocument(documentId!, getToken),
    enabled: Boolean(documentId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status && status !== "ready" && status !== "failed"
        ? 2000
        : false;
    },
  });

  if (!documentId) {
    return (
      <div className="flex h-full flex-col items-center justify-center p-8 text-center">
        <p className="text-sm font-semibold">Invalid document</p>
        <p className="mt-1 text-xs text-muted-foreground">
          No document ID was provided.
        </p>
        <Button variant="outline" size="sm" className="mt-4" asChild>
          <Link to="/documents">Back to Documents</Link>
        </Button>
      </div>
    );
  }

  if (isLoading) {
    return (
      <div className="grid h-full gap-4 p-4 lg:grid-cols-12">
        <Skeleton className="h-[75vh] rounded-xl lg:col-span-6" />
        <Skeleton className="h-[75vh] rounded-xl lg:col-span-6" />
      </div>
    );
  }

  if (isError || !doc) {
    return (
      <div className="flex h-full flex-col items-center justify-center p-8 text-center">
        <p className="text-sm font-semibold">
          {isError ? "Unable to load document" : "Document not found"}
        </p>

        <p className="mt-1 max-w-md text-xs text-muted-foreground">
          {isError
            ? error instanceof Error
              ? error.message
              : "Something went wrong while loading this document."
            : "It may have been deleted or belongs to another workspace."}
        </p>

        <div className="mt-4 flex items-center gap-2">
          {isError && (
            <Button
              variant="default"
              size="sm"
              onClick={() => void refetch()}
            >
              Retry
            </Button>
          )}

          <Button variant="outline" size="sm" asChild>
            <Link to="/documents">Back to Documents</Link>
          </Button>
        </div>
      </div>
    );
  }

  const ContextRailContent = () => (
    <div className="flex h-full flex-col divide-y divide-border overflow-y-auto rounded-xl border border-border bg-card">
      {/* Outline */}
      <div className="p-3.5">
        <div className="mb-2.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
          <BookOpen className="h-3.5 w-3.5 text-primary" />
          Document Outline
        </div>
        {doc.outline && doc.outline.length > 0 ? (
          <div className="space-y-1">
            {doc.outline.map((item, idx) => (
              <button
                key={`${item.title}-${item.page_number}-${idx}`}
                type="button"
                onClick={() => {
                  setActiveViewerPage(item.page_number);
                  if (window.matchMedia("(max-width: 1023px)").matches) {
                    setMobileView("viewer");
                  }
                }}
                className={cn(
                  "flex w-full items-center justify-between gap-2 rounded-md px-2 py-1.5 text-left text-xs transition-colors",
                  activeViewerPage === item.page_number
                    ? "bg-primary/10 font-medium text-primary"
                    : "text-muted-foreground hover:bg-accent hover:text-foreground",
                  item.level > 1 && "pl-4"
                )}
              >
                <span className="truncate">{item.title}</span>
                <span className="shrink-0 font-mono text-[10px]">
                  p.{item.page_number}
                </span>
              </button>
            ))}
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">
            No section headings detected.
          </p>
        )}
      </div>

      {/* Metadata */}
      <div className="p-3.5">
        <div className="mb-2.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
          <Info className="h-3.5 w-3.5 text-cyanaccent" />
          Metadata
        </div>
        <dl className="space-y-1.5 text-xs">
          <div className="flex justify-between gap-2">
            <dt className="text-muted-foreground">Format</dt>
            <dd className="font-mono uppercase">{doc.file_type}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-muted-foreground">Pages</dt>
            <dd className="tabular-nums">{doc.page_count}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-muted-foreground">Chunks</dt>
            <dd className="tabular-nums">{doc.chunk_count}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-muted-foreground">Size</dt>
            <dd className="tabular-nums">{formatBytes(doc.file_size)}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-muted-foreground">OCR</dt>
            <dd>{doc.ocr_applied ? "Applied" : "Native text"}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-muted-foreground">Updated</dt>
            <dd>{formatRelativeDate(doc.updated_at)}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-muted-foreground">SHA-256</dt>
            <dd className="font-mono text-[10px] text-muted-foreground">
              {doc.sha256.slice(0, 10)}…
            </dd>
          </div>
        </dl>

        {doc.tags.length > 0 && (
          <div className="mt-2.5 flex flex-wrap gap-1">
            {doc.tags.map((tag) => (
              <Badge key={tag} variant="outline" className="text-[10px]">
                {tag}
              </Badge>
            ))}
          </div>
        )}
      </div>

      {/* Related Documents */}
      <div className="p-3.5">
        <div className="mb-2.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
          <Layers className="h-3.5 w-3.5 text-primary" />
          Related Documents
        </div>
        {doc.related_documents && doc.related_documents.length > 0 ? (
          <div className="space-y-2">
            {doc.related_documents.map((rel) => (
              <Link
                key={rel.id}
                to={`/documents/${encodeURIComponent(rel.id)}`}
                className="block rounded-lg border border-border bg-surface/80 p-2.5 text-xs transition-colors hover:border-primary/40"
              >
                <div className="flex items-center justify-between gap-1.5">
                  <span className="flex min-w-0 items-center gap-1.5 font-medium">
                    <FileText className="h-3.5 w-3.5 shrink-0 text-primary" />
                    <span className="truncate">{rel.title}</span>
                  </span>
                  {rel.similarity_score > 0 && (
                    <Badge variant="secondary" className="font-mono text-[10px]">
                      {Math.round(rel.similarity_score * 100)}%
                    </Badge>
                  )}
                </div>
                {rel.shared_topics.length > 0 && (
                  <p className="mt-1 truncate text-[10px] text-muted-foreground">
                    Shared: {rel.shared_topics.join(", ")}
                  </p>
                )}
              </Link>
            ))}
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">
            No related workspace documents linked yet.
          </p>
        )}
      </div>
    </div>
  );

  return (
    <div className="flex h-[calc(100vh-3.25rem)] flex-col overflow-hidden">
      {/* Sub-header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-surface/70 px-4 py-2.5">
        <div className="flex min-w-0 items-center gap-3">
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7 shrink-0"
            asChild
          >
            <Link to="/documents" aria-label="Back to documents">
              <ArrowLeft className="h-4 w-4" />
            </Link>
          </Button>

          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h1 className="truncate text-sm font-semibold">{doc.title}</h1>
              <StatusBadge status={doc.status} />
            </div>

            <p className="tabular-nums text-[11px] text-muted-foreground">
              {doc.page_count} pages • {doc.word_count.toLocaleString()} words •{" "}
              {formatBytes(doc.file_size)}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            className="hidden h-7 gap-1.5 px-2.5 text-xs lg:inline-flex"
            onClick={() => setShowContextRail((prev) => !prev)}
          >
            <PanelLeft className="h-3.5 w-3.5" />
            {showContextRail ? "Hide Outline" : "Outline & Meta"}
          </Button>

          {/* Mobile View Switcher */}
          <div
            className="flex items-center gap-1 rounded-lg border border-border bg-muted p-0.5 lg:hidden"
            aria-label="Workbench view"
          >
            <button
              type="button"
              aria-pressed={mobileView === "outline"}
              onClick={() => setMobileView("outline")}
              className={`rounded-md px-2 py-1 text-xs font-medium ${
                mobileView === "outline"
                  ? "bg-card text-foreground shadow-subtle"
                  : "text-muted-foreground"
              }`}
            >
              Outline
            </button>
            <button
              type="button"
              aria-pressed={mobileView === "viewer"}
              onClick={() => setMobileView("viewer")}
              className={`rounded-md px-2 py-1 text-xs font-medium ${
                mobileView === "viewer"
                  ? "bg-card text-foreground shadow-subtle"
                  : "text-muted-foreground"
              }`}
            >
              Document
            </button>
            <button
              type="button"
              aria-pressed={mobileView === "intelligence"}
              onClick={() => setMobileView("intelligence")}
              className={`rounded-md px-2 py-1 text-xs font-medium ${
                mobileView === "intelligence"
                  ? "bg-card text-foreground shadow-subtle"
                  : "text-muted-foreground"
              }`}
            >
              AI Panel
            </button>
          </div>
        </div>
      </div>

      {/* Multi-Pane Workbench */}
      <div className="grid min-h-0 flex-1 gap-3 p-3 lg:grid-cols-12">
        {/* Optional Left Context Rail: Outline, Metadata, Related Docs */}
        {showContextRail && (
          <div
            className={`min-h-0 lg:col-span-3 ${
              mobileView === "outline" ? "block h-full" : "hidden lg:block"
            }`}
          >
            <ContextRailContent />
          </div>
        )}
        {!showContextRail && mobileView === "outline" && (
          <div className="block h-full min-h-0 lg:hidden">
            <ContextRailContent />
          </div>
        )}

        {/* Center: Document Viewer */}
        <div
          className={cn(
            "min-h-0",
            showContextRail ? "lg:col-span-5" : "lg:col-span-6",
            mobileView === "viewer" ? "block h-full" : "hidden lg:block"
          )}
        >
          <DocumentViewer document={doc} />
        </div>

        {/* Right: Context-Aware AI Chat / Summary / Entities / Quiz */}
        <div
          className={cn(
            "flex min-h-0 flex-col",
            showContextRail ? "lg:col-span-4" : "lg:col-span-6",
            mobileView === "intelligence" ? "flex h-full" : "hidden lg:flex"
          )}
        >
          <Tabs
            key={doc.id}
            defaultValue="chat"
            className="flex h-full flex-col"
          >
            <TabsList className="grid w-full shrink-0 grid-cols-4">
              <TabsTrigger value="chat" className="gap-1.5">
                <MessageSquareText className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">AI Chat</span>
              </TabsTrigger>

              <TabsTrigger value="summary" className="gap-1.5">
                <Sparkles className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Summary</span>
              </TabsTrigger>

              <TabsTrigger value="entities" className="gap-1.5">
                <ListChecks className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Entities</span>
              </TabsTrigger>

              <TabsTrigger value="quiz" className="gap-1.5">
                <GraduationCap className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Quiz</span>
              </TabsTrigger>
            </TabsList>

            <TabsContent value="chat" className="mt-2 min-h-0 flex-1">
              <ChatPanel
                workspaceId={doc.workspace_id}
                documentId={doc.id}
                documentIds={[doc.id]}
                onSelectCitation={() => {
                  if (window.matchMedia("(max-width: 1023px)").matches) {
                    setMobileView("viewer");
                  }
                }}
              />
            </TabsContent>

            <TabsContent
              value="summary"
              className="mt-2 min-h-0 flex-1 overflow-y-auto rounded-xl border border-border bg-card p-4 shadow-subtle"
            >
              <SummaryTab document={doc} />
            </TabsContent>

            <TabsContent
              value="entities"
              className="mt-2 min-h-0 flex-1 overflow-y-auto rounded-xl border border-border bg-card p-4 shadow-subtle"
            >
              <EntitiesTab document={doc} />
            </TabsContent>

            <TabsContent
              value="quiz"
              className="mt-2 min-h-0 flex-1 overflow-y-auto rounded-xl border border-border bg-card p-4 shadow-subtle"
            >
              <QuizTab document={doc} />
            </TabsContent>
          </Tabs>
        </div>
      </div>
    </div>
  );
}
