
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  BookOpenCheck,
  CheckCircle2,
  FileText,
  HardDrive,
  MessageSquareText,
  Sparkles,
  UploadCloud,
  X,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/documents/StatusBadge";
import { api } from "@/lib/api";
import { useClerkSafeAuth } from "@/lib/auth";
import { formatBytes, formatRelativeDate } from "@/lib/utils";
import { useUIStore } from "@/stores/uiStore";

export function DashboardPage() {
  const { getToken, userName } = useClerkSafeAuth();

  const {
    activeWorkspaceId,
    setUploadDialogOpen,
    onboardingDismissed,
    setOnboardingDismissed,
  } = useUIStore();

  const {
    data: stats,
    isLoading,
    isError,
    refetch,
  } = useQuery({
    queryKey: ["dashboard-stats", activeWorkspaceId],
    queryFn: () => api.getDashboardStats(activeWorkspaceId!, getToken),
    enabled: Boolean(activeWorkspaceId),
    refetchInterval: (query) =>
      (query.state.data?.processing_documents ?? 0) > 0 ? 2500 : false,
  });

  const statCards = [
    {
      label: "Documents",
      value: stats?.total_documents ?? 0,
      sub: `${stats?.ready_documents ?? 0} ready for AI`,
      icon: FileText,
    },
    {
      label: "Pages Indexed",
      value: stats?.total_pages ?? 0,
      sub: `${stats?.total_summaries ?? 0} auto-summarized`,
      icon: BookOpenCheck,
    },
    {
      label: "AI Interactions",
      value: stats?.total_chat_messages ?? 0,
      sub: "Grounded RAG turns",
      icon: MessageSquareText,
    },
    {
      label: "Storage Used",
      value: formatBytes(stats?.total_storage_bytes ?? 0),
      sub: "Isolated workspace vault",
      icon: HardDrive,
    },
  ];

  const showOnboarding =
    !onboardingDismissed &&
    !isLoading &&
    !isError &&
    Boolean(stats) &&
    ((stats?.total_documents ?? 0) === 0 ||
      (stats?.total_chat_messages ?? 0) === 0);

  if (!activeWorkspaceId) {
    return (
      <div className="p-8 text-sm text-muted-foreground">
        Loading workspace...
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-4 md:p-8">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Welcome back, {userName?.trim().split(/\s+/)[0] || "there"}
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Upload documents, verify insights with page-level citations, and
            compare files effortlessly.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" asChild>
            <Link to="/chat">Open AI Chat</Link>
          </Button>

          <Button
            size="sm"
            onClick={() => setUploadDialogOpen(true)}
            className="gap-1.5"
          >
            <UploadCloud className="h-4 w-4" />
            Upload PDF / DOCX
          </Button>
        </div>
      </div>

      {showOnboarding && (
        <Card className="border-primary/20 bg-primary/[0.03]">
          <CardHeader className="flex flex-row items-start justify-between pb-3">
            <div>
              <CardTitle className="flex items-center gap-2 text-sm">
                <Sparkles className="h-4 w-4 text-primary" />
                Getting started with DocuMind
              </CardTitle>
              <CardDescription>
                Complete these quick steps to activate your document
                intelligence workspace.
              </CardDescription>
            </div>

            <Button
              variant="ghost"
              size="icon"
              className="h-7 w-7 text-muted-foreground"
              onClick={() => setOnboardingDismissed(true)}
              aria-label="Dismiss onboarding"
            >
              <X className="h-3.5 w-3.5" />
            </Button>
          </CardHeader>

          <CardContent className="grid gap-3 sm:grid-cols-3">
            {[
              {
                title: "1. Workspace Ready",
                done: Boolean(activeWorkspaceId),
                desc: "Your private workspace and Qdrant vector namespace are active.",
              },
              {
                title: "2. Upload a Document",
                done: (stats?.total_documents ?? 0) > 0,
                desc: "Drop a native PDF, scanned PDF (OCR), or DOCX file.",
              },
              {
                title: "3. Ask with Citations",
                done: (stats?.total_chat_messages ?? 0) > 0,
                desc: "Chat in split-screen mode and jump straight to source pages.",
              },
            ].map((step) => (
              <div
                key={step.title}
                className="flex items-start gap-2.5 rounded-lg border border-border/80 bg-background p-3"
              >
                <CheckCircle2
                  className={`mt-0.5 h-4 w-4 shrink-0 ${
                    step.done
                      ? "text-emerald-500"
                      : "text-muted-foreground/40"
                  }`}
                />

                <div>
                  <p className="text-xs font-medium">{step.title}</p>
                  <p className="mt-0.5 text-[11px] text-muted-foreground">
                    {step.desc}
                  </p>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {isLoading ? (
          Array.from({ length: 4 }).map((_, index) => (
            <Card key={index}>
              <CardContent className="space-y-2 p-5">
                <Skeleton className="h-4 w-24" />
                <Skeleton className="h-7 w-16" />
                <Skeleton className="h-3 w-32" />
              </CardContent>
            </Card>
          ))
        ) : isError ? (
          <Card className="sm:col-span-2 lg:col-span-4">
            <CardContent className="flex flex-col items-center gap-2 p-6 text-center">
              <p className="text-sm font-medium">
                Could not load dashboard statistics.
              </p>
              <p className="text-xs text-muted-foreground">
                Please check your connection and try again.
              </p>
              <Button
                size="sm"
                variant="outline"
                onClick={() => void refetch()}
              >
                Retry
              </Button>
            </CardContent>
          </Card>
        ) : (
          statCards.map((item) => {
            const Icon = item.icon;

            return (
              <Card
                key={item.label}
                className="transition-colors hover:border-border"
              >
                <CardContent className="p-5">
                  <div className="flex items-center justify-between text-muted-foreground">
                    <span className="text-xs font-medium">{item.label}</span>
                    <Icon className="h-4 w-4" />
                  </div>

                  <div className="mt-2 text-2xl font-semibold tracking-tight">
                    {item.value}
                  </div>

                  <p className="mt-1 text-xs text-muted-foreground">
                    {item.sub}
                  </p>
                </CardContent>
              </Card>
            );
          })
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Recent Documents</CardTitle>
              <CardDescription>
                Latest files indexed in this workspace.
              </CardDescription>
            </div>

            <Button variant="ghost" size="sm" asChild className="gap-1 text-xs">
              <Link to="/documents">
                View all <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </Button>
          </CardHeader>

          <CardContent>
            {isLoading ? (
              <div className="space-y-3">
                {Array.from({ length: 3 }).map((_, index) => (
                  <Skeleton
                    key={index}
                    className="h-14 w-full rounded-lg"
                  />
                ))}
              </div>
            ) : isError ? (
              <div className="py-8 text-center">
                <p className="text-sm text-muted-foreground">
                  Recent documents are unavailable.
                </p>
                <Button
                  variant="link"
                  size="sm"
                  onClick={() => void refetch()}
                >
                  Try again
                </Button>
              </div>
            ) : !stats || stats.recent_documents.length === 0 ? (
              <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border py-12 text-center">
                <FileText className="mb-2 h-8 w-8 text-muted-foreground/60" />
                <p className="text-sm font-medium">No documents yet</p>
                <p className="mt-1 max-w-xs text-xs text-muted-foreground">
                  Upload your first PDF or Word document to unlock AI chat,
                  summaries, entities, and quizzes.
                </p>
                <Button
                  size="sm"
                  className="mt-4"
                  onClick={() => setUploadDialogOpen(true)}
                >
                  Upload Document
                </Button>
              </div>
            ) : (
              <div className="divide-y divide-border/70">
                {stats.recent_documents.map((doc) => (
                  <Link
                    key={doc.id}
                    to={`/documents/${encodeURIComponent(doc.id)}`}
                    className="group flex items-center justify-between gap-4 py-3 first:pt-0 last:pb-0"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <p className="truncate text-sm font-medium transition-colors group-hover:text-primary">
                          {doc.title}
                        </p>

                        <Badge
                          variant="outline"
                          className="font-mono text-[10px] uppercase"
                        >
                          {doc.file_type}
                        </Badge>
                      </div>

                      <div className="mt-1 flex items-center gap-3 text-xs text-muted-foreground">
                        <span>{doc.page_count} pages</span>
                        <span>•</span>
                        <span>{formatBytes(doc.file_size)}</span>
                        <span>•</span>
                        <span>{formatRelativeDate(doc.created_at)}</span>
                      </div>

                      {doc.status !== "ready" && doc.status !== "failed" && (
                        <Progress value={doc.progress} className="mt-2 h-1" />
                      )}
                    </div>

                    <StatusBadge status={doc.status} />
                  </Link>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Intelligence Workflows</CardTitle>
            <CardDescription>
              Jump directly into high-value analysis tools.
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-2.5">
            {[
              {
                to: "/chat",
                title: "Multi-Document Q&A",
                desc: "Ask questions across your entire workspace with clickable page citations.",
              },
              {
                to: "/compare",
                title: "Compare Documents",
                desc: "Side-by-side matrix highlighting similarities, deltas, and conflicts.",
              },
              {
                to: "/search",
                title: "Semantic Search",
                desc: "Retrieve exact passages by meaning, not just exact keywords.",
              },
            ].map((action) => (
              <Link
                key={action.to}
                to={action.to}
                className="block rounded-lg border border-border/80 bg-background p-3.5 transition-all hover:border-primary/40 hover:bg-accent/40"
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium">{action.title}</span>
                  <ArrowRight className="h-3.5 w-3.5 text-muted-foreground" />
                </div>

                <p className="mt-1 text-xs text-muted-foreground">
                  {action.desc}
                </p>
              </Link>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
