
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  GraduationCap,
  ListChecks,
  MessageSquareText,
  Sparkles,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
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
import { formatBytes } from "@/lib/utils";

export function DocumentWorkbenchPage() {
  const { documentId } = useParams<{ documentId: string }>();
  const { getToken } = useClerkSafeAuth();

  const [mobileView, setMobileView] = useState<
    "viewer" | "intelligence"
  >("intelligence");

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
        <Button
          variant="outline"
          size="sm"
          className="mt-4"
          asChild
        >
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

  return (
    <div className="flex h-[calc(100vh-3.25rem)] flex-col overflow-hidden">
      {/* Sub-header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/80 bg-card/40 px-4 py-2.5">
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
              <h1 className="truncate text-sm font-semibold">
                {doc.title}
              </h1>
              <StatusBadge status={doc.status} />
            </div>

            <p className="text-[11px] text-muted-foreground">
              {doc.page_count} pages •{" "}
              {doc.word_count.toLocaleString()} words •{" "}
              {formatBytes(doc.file_size)}
            </p>
          </div>
        </div>

        {/* Mobile Split Switcher */}
        <div
          className="flex items-center gap-1 rounded-lg border border-border bg-muted p-0.5 lg:hidden"
          aria-label="Workbench view"
        >
          <button
            type="button"
            aria-pressed={mobileView === "viewer"}
            onClick={() => setMobileView("viewer")}
            className={`rounded-md px-2.5 py-1 text-xs font-medium ${
              mobileView === "viewer"
                ? "bg-background shadow-subtle"
                : "text-muted-foreground"
            }`}
          >
            Document
          </button>

          <button
            type="button"
            aria-pressed={mobileView === "intelligence"}
            onClick={() => setMobileView("intelligence")}
            className={`rounded-md px-2.5 py-1 text-xs font-medium ${
              mobileView === "intelligence"
                ? "bg-background shadow-subtle"
                : "text-muted-foreground"
            }`}
          >
            AI Workbench
          </button>
        </div>
      </div>

      {/* Split-Screen Workbench */}
      <div className="grid min-h-0 flex-1 gap-3 p-3 lg:grid-cols-12">
        {/* Left: Document Viewer */}
        <div
          className={`min-h-0 lg:col-span-6 ${
            mobileView === "viewer"
              ? "block h-full"
              : "hidden lg:block"
          }`}
        >
          <DocumentViewer document={doc} />
        </div>

        {/* Right: AI Chat / Summary / Entities / Quiz */}
        <div
          className={`flex min-h-0 flex-col lg:col-span-6 ${
            mobileView === "intelligence"
              ? "flex h-full"
              : "hidden lg:flex"
          }`}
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

            <TabsContent
              value="chat"
              className="mt-2 min-h-0 flex-1"
            >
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
