import { useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  ArrowRight,
  BookOpenCheck,
  CheckCircle2,
  Clock,
  FileText,
  GitCompare,
  HardDrive,
  MessageSquareText,
  Radar,
  Search,
  Sparkles,
  UploadCloud,
  X,
} from "lucide-react";
import { Link } from "react-router-dom";
import {
  CorpusDistributionBar,
  WorkspaceActivityChart,
} from "@/components/dashboard/DashboardCharts";
import { StatusBadge } from "@/components/documents/StatusBadge";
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
      label: "Total Documents",
      value: stats?.total_documents ?? 0,
      sub: `${stats?.processing_documents ?? 0} processing • ${stats?.failed_documents ?? 0} failed`,
      icon: FileText,
    },
    {
      label: "Processed Documents",
      value: stats?.ready_documents ?? 0,
      sub: `${stats?.total_pages ?? 0} pages indexed • ${stats?.total_summaries ?? 0} summarized`,
      icon: BookOpenCheck,
    },
    {
      label: "Storage Used",
      value: formatBytes(stats?.total_storage_bytes ?? 0),
      sub: `${stats?.total_chat_messages ?? 0} grounded AI messages`,
      icon: HardDrive,
    },
    {
      label: "Impact Radar Score",
      value: stats?.radar_summary ? `${stats.radar_summary.overall_score}/100` : "—",
      sub: stats?.radar_summary
        ? `${stats.radar_summary.signal_count} signals • ${stats.radar_summary.connection_count} links`
        : "Run a Radar scan to score corpus",
      icon: Radar,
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

  const firstName = userName?.trim().split(/\s+/)[0] || "there";

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.25 }}
      className="mx-auto max-w-6xl space-y-6 p-4 md:p-8"
    >
      {/* Top Bento Row: Left Command Hero + 2x2 KPIs | Right Impact Radar Spotlight */}
      <div className="grid gap-5 lg:grid-cols-12">
        <div className="flex flex-col gap-4 lg:col-span-7">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.32, ease: [0.22, 1, 0.36, 1] }}
          >
            <Card className="relative overflow-hidden border-primary/25 bg-gradient-to-br from-card via-card to-surface/90">
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -right-12 -top-12 h-40 w-40 rounded-full bg-primary/10 blur-2xl"
              />
              <CardContent className="relative space-y-4 p-5 md:p-6">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Badge
                    variant="outline"
                    className="gap-1.5 border-primary/30 bg-primary/10 font-mono text-[10px] uppercase tracking-wider text-primary"
                  >
                    <Sparkles className="h-3 w-3" />
                    Document Intelligence Studio
                  </Badge>
                  <span className="font-mono text-[11px] text-muted-foreground">
                    RAG • Citations • Radar
                  </span>
                </div>

                <div>
                  <h1 className="text-2xl font-semibold tracking-tight md:text-[26px]">
                    Welcome back, {firstName}
                  </h1>
                  <p className="mt-1.5 max-w-xl text-sm leading-relaxed text-muted-foreground">
                    Monitor corpus health, explore Knowledge Impact Radar
                    signals, and query documents with verifiable citations.
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <Button
                    size="sm"
                    onClick={() => setUploadDialogOpen(true)}
                    className="gap-1.5"
                  >
                    <UploadCloud className="h-4 w-4" />
                    Upload PDF / DOCX
                  </Button>
                  <Button variant="outline" size="sm" asChild className="gap-1.5">
                    <Link to="/chat">
                      <MessageSquareText className="h-3.5 w-3.5 text-cyanaccent" />
                      AI Workspace
                    </Link>
                  </Button>
                  <Button variant="outline" size="sm" asChild className="gap-1.5">
                    <Link to="/radar">
                      <Radar className="h-3.5 w-3.5 text-primary" />
                      Impact Radar
                    </Link>
                  </Button>
                </div>
              </CardContent>
            </Card>
          </motion.div>

          {/* 2x2 Bento KPI Grid */}
          <div className="grid gap-3.5 sm:grid-cols-2">
            {isLoading ? (
              Array.from({ length: 4 }).map((_, index) => (
                <Card key={index}>
                  <CardContent className="space-y-2 p-4">
                    <Skeleton className="h-4 w-24" />
                    <Skeleton className="h-7 w-16" />
                    <Skeleton className="h-3 w-32" />
                  </CardContent>
                </Card>
              ))
            ) : isError ? (
              <Card className="sm:col-span-2">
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
              statCards.map((item, idx) => {
                const Icon = item.icon;
                return (
                  <motion.div
                    key={item.label}
                    initial={{ opacity: 0, y: 12 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{
                      duration: 0.28,
                      delay: 0.06 * (idx + 1),
                      ease: [0.22, 1, 0.36, 1],
                    }}
                    whileHover={{ y: -3 }}
                  >
                    <Card className="h-full hover:border-primary/45 hover:shadow-elevated">
                      <CardContent className="p-4">
                        <div className="flex items-center justify-between text-muted-foreground">
                          <span className="text-xs font-medium">
                            {item.label}
                          </span>
                          <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-primary/20 bg-primary/10 text-primary">
                            <Icon className="h-3.5 w-3.5" />
                          </span>
                        </div>

                        <div className="mt-2 font-display tabular-nums text-2xl font-semibold tracking-tight">
                          {item.value}
                        </div>

                        <p className="mt-1 text-xs text-muted-foreground">
                          {item.sub}
                        </p>
                      </CardContent>
                    </Card>
                  </motion.div>
                );
              })
            )}
          </div>
        </div>

        {/* Right Spotlight: Knowledge Impact Radar + Corpus Distribution */}
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.34, delay: 0.12, ease: [0.22, 1, 0.36, 1] }}
          className="lg:col-span-5"
        >
          <Card className="flex h-full flex-col justify-between border-border/90 hover:border-primary/35">
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between">
                <div>
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <Radar className="h-4 w-4 text-primary" />
                    Knowledge Impact Radar
                  </CardTitle>
                  <CardDescription>
                    Cross-document risk & dependency telemetry.
                  </CardDescription>
                </div>
                <Button variant="ghost" size="sm" asChild className="h-7 text-xs">
                  <Link to="/radar">
                    Open <ArrowRight className="ml-1 h-3 w-3" />
                  </Link>
                </Button>
              </div>
            </CardHeader>
            <CardContent className="flex flex-1 flex-col justify-between space-y-4">
              {isLoading ? (
                <div className="space-y-3">
                  <Skeleton className="h-28 w-full rounded-xl" />
                  <Skeleton className="h-20 w-full rounded-xl" />
                </div>
              ) : stats?.radar_summary ? (
                <div className="space-y-3 rounded-xl border border-primary/20 bg-surface/90 p-4">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium text-muted-foreground">
                      Corpus Readiness
                    </span>
                    <span className="tabular-nums font-mono text-base font-semibold text-primary">
                      {stats.radar_summary.overall_score}/100
                    </span>
                  </div>
                  <Progress
                    value={stats.radar_summary.overall_score}
                    className="h-2"
                  />
                  <p className="text-xs leading-relaxed text-foreground">
                    {stats.radar_summary.headline}
                  </p>
                  <div className="flex flex-wrap gap-1.5 text-[11px]">
                    <Badge variant="secondary">
                      {stats.radar_summary.signal_count} signals
                    </Badge>
                    <Badge variant="outline">
                      {stats.radar_summary.connection_count} cross-links
                    </Badge>
                    {stats.radar_summary.high_impact_count > 0 && (
                      <Badge variant="destructive">
                        {stats.radar_summary.high_impact_count} high impact
                      </Badge>
                    )}
                  </div>
                </div>
              ) : (
                <div className="rounded-xl border border-dashed border-border bg-surface/60 p-5 text-center">
                  <p className="text-xs font-medium">No Radar scan yet</p>
                  <p className="mt-1 text-[11px] text-muted-foreground">
                    Scan your indexed documents to uncover hidden links and
                    gaps.
                  </p>
                  <Button
                    variant="outline"
                    size="sm"
                    className="mt-3 h-7 text-xs"
                    asChild
                  >
                    <Link to="/radar">Launch Impact Radar</Link>
                  </Button>
                </div>
              )}

              {stats && (
                <CorpusDistributionBar
                  fileTypeBreakdown={stats.file_type_breakdown || {}}
                  statusBreakdown={stats.status_breakdown || {}}
                />
              )}
            </CardContent>
          </Card>
        </motion.div>
      </div>

      {/* Onboarding Checklist */}
      <AnimatePresence>
        {showOnboarding && (
          <motion.div
            initial={{ opacity: 0, y: 8, height: 0 }}
            animate={{ opacity: 1, y: 0, height: "auto" }}
            exit={{ opacity: 0, y: -6, height: 0 }}
            transition={{ duration: 0.25, ease: "easeOut" }}
          >
            <Card className="border-primary/30 bg-surface">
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
                    className="flex items-start gap-2.5 rounded-lg border border-border bg-card p-3 transition-colors hover:border-primary/35"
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
          </motion.div>
        )}
      </AnimatePresence>

      {/* Bottom Bento Workspace: Left Intelligence Rail | Right Velocity & Document Library */}
      <div className="grid gap-5 lg:grid-cols-12">
        {/* Left Intelligence Rail: AI Insights, Recently Accessed, Recent Activity */}
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.34, delay: 0.16, ease: [0.22, 1, 0.36, 1] }}
          className="space-y-5 lg:col-span-4"
        >
          <Card className="hover:border-primary/35">
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Sparkles className="h-4 w-4 text-primary" />
                AI Insights
              </CardTitle>
              <CardDescription>
                Distilled highlights from your processed workspace files.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {stats?.ai_insights && stats.ai_insights.length > 0 ? (
                <ul className="space-y-2 text-xs leading-relaxed text-muted-foreground">
                  {stats.ai_insights.map((insight, idx) => (
                    <motion.li
                      key={idx}
                      initial={{ opacity: 0, x: -6 }}
                      animate={{ opacity: 1, x: 0 }}
                      transition={{ duration: 0.24, delay: 0.05 * idx }}
                      className="flex items-start gap-2 rounded-lg border border-border/70 bg-surface px-3 py-2 text-foreground transition-colors hover:border-cyanaccent/40"
                    >
                      <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-cyanaccent" />
                      <span>{insight}</span>
                    </motion.li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-muted-foreground">
                  Summarize documents to surface cross-workspace takeaways here.
                </p>
              )}
            </CardContent>
          </Card>

          <Card className="hover:border-primary/35">
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Clock className="h-4 w-4 text-cyanaccent" />
                Recently Accessed
              </CardTitle>
              <Button variant="ghost" size="sm" asChild className="h-7 text-xs">
                <Link to="/activity">Activity Log</Link>
              </Button>
            </CardHeader>
            <CardContent className="space-y-2">
              {stats?.recently_accessed_documents &&
              stats.recently_accessed_documents.length > 0 ? (
                stats.recently_accessed_documents.slice(0, 4).map((doc) => (
                  <Link
                    key={doc.id}
                    to={`/documents/${encodeURIComponent(doc.id)}`}
                    className="group flex items-center justify-between rounded-lg border border-border/70 bg-surface px-3 py-2 text-xs transition-all duration-150 hover:translate-x-0.5 hover:border-primary/40"
                  >
                    <span className="truncate font-medium transition-colors group-hover:text-primary">
                      {doc.title}
                    </span>
                    <span className="shrink-0 text-[11px] text-muted-foreground">
                      {formatRelativeDate(
                        doc.last_accessed_at || doc.updated_at
                      )}
                    </span>
                  </Link>
                ))
              ) : (
                <p className="text-xs text-muted-foreground">
                  Open any document to track recent reading sessions.
                </p>
              )}
            </CardContent>
          </Card>

          <Card className="hover:border-primary/35">
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Activity className="h-4 w-4 text-primary" />
                Recent Activity
              </CardTitle>
              <Link
                to="/activity"
                className="text-xs font-medium text-primary hover:underline"
              >
                View all
              </Link>
            </CardHeader>
            <CardContent>
              {stats?.recent_activity && stats.recent_activity.length > 0 ? (
                <div className="space-y-2">
                  {stats.recent_activity.slice(0, 4).map((act) => (
                    <div
                      key={act.id}
                      className="flex items-start justify-between gap-2 text-xs"
                    >
                      <span className="line-clamp-1 text-foreground">
                        {act.title}
                      </span>
                      <span className="shrink-0 text-[11px] text-muted-foreground">
                        {formatRelativeDate(act.created_at)}
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="grid grid-cols-2 gap-2">
                  <Link
                    to="/compare"
                    className="flex items-center gap-2 rounded-lg border border-border bg-surface p-2.5 text-xs font-medium transition-all hover:-translate-y-0.5 hover:border-primary/40"
                  >
                    <GitCompare className="h-3.5 w-3.5 text-primary" />
                    Compare
                  </Link>
                  <Link
                    to="/search"
                    className="flex items-center gap-2 rounded-lg border border-border bg-surface p-2.5 text-xs font-medium transition-all hover:-translate-y-0.5 hover:border-cyanaccent/40"
                  >
                    <Search className="h-3.5 w-3.5 text-cyanaccent" />
                    Search
                  </Link>
                </div>
              )}
            </CardContent>
          </Card>
        </motion.div>

        {/* Right Canvas: 7-Day Velocity + Document Processing & Library */}
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.34, delay: 0.2, ease: [0.22, 1, 0.36, 1] }}
          className="space-y-5 lg:col-span-8"
        >
          {!isLoading && !isError && stats && (
            <Card className="hover:border-primary/35">
              <CardHeader className="pb-2">
                <div className="flex items-center justify-between">
                  <div>
                    <CardTitle className="text-sm">
                      7-Day Workspace Velocity
                    </CardTitle>
                    <CardDescription>
                      Real upload and AI query volume over the last week.
                    </CardDescription>
                  </div>
                  <Badge variant="outline" className="font-mono text-[10px]">
                    LIVE DATA
                  </Badge>
                </div>
              </CardHeader>
              <CardContent>
                <WorkspaceActivityChart data={stats.daily_activity || []} />
              </CardContent>
            </Card>
          )}

          <Card className="hover:border-primary/35">
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle>Document Processing & Library</CardTitle>
                <CardDescription>
                  Latest uploaded files and pipeline progress.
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
                    <Skeleton key={index} className="h-14 w-full rounded-lg" />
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
                  {stats.recent_documents.map((doc, idx) => (
                    <motion.div
                      key={doc.id}
                      initial={{ opacity: 0, y: 6 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ duration: 0.22, delay: 0.04 * idx }}
                    >
                      <Link
                        to={`/documents/${encodeURIComponent(doc.id)}`}
                        className="group flex items-center justify-between gap-4 rounded-lg px-2 py-3 transition-colors hover:bg-surface/70"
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

                          <div className="mt-1 flex items-center gap-3 tabular-nums text-xs text-muted-foreground">
                            <span>{doc.page_count} pages</span>
                            <span>•</span>
                            <span>{formatBytes(doc.file_size)}</span>
                            <span>•</span>
                            <span>{formatRelativeDate(doc.created_at)}</span>
                          </div>

                          {doc.status !== "ready" &&
                            doc.status !== "failed" && (
                              <Progress
                                value={doc.progress}
                                className="mt-2 h-1"
                              />
                            )}
                        </div>

                        <StatusBadge status={doc.status} />
                      </Link>
                    </motion.div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </motion.div>
      </div>
    </motion.div>
  );
}
