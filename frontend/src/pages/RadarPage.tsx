import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  ArrowRight,
  Compass,
  FileText,
  GitBranch,
  Layers,
  Loader2,
  Radar,
  ShieldAlert,
  Sparkles,
  Zap,
} from "lucide-react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useClerkSafeAuth } from "@/lib/auth";
import { cn, formatRelativeDate } from "@/lib/utils";
import { useUIStore } from "@/stores/uiStore";
import type { RadarAxisScore, RadarImpactSignal } from "@/types/api";

function RadarPolygonChart({ axes }: { axes: RadarAxisScore[] }) {
  const size = 260;
  const cx = size / 2;
  const cy = size / 2;
  const maxR = 88;
  const count = Math.max(3, axes.length);

  const angleFor = (idx: number) => (Math.PI * 2 * idx) / count - Math.PI / 2;

  const pointAt = (idx: number, ratio: number) => {
    const a = angleFor(idx);
    return {
      x: cx + Math.cos(a) * maxR * ratio,
      y: cy + Math.sin(a) * maxR * ratio,
    };
  };

  const rings = [0.25, 0.5, 0.75, 1];
  const dataPoints = axes.map((axis, idx) =>
    pointAt(idx, Math.max(0.08, axis.score / 100))
  );
  const polygonStr = dataPoints.map((p) => `${p.x},${p.y}`).join(" ");

  return (
    <svg
      viewBox={`0 0 ${size} ${size}`}
      className="mx-auto h-64 w-64 overflow-visible"
      role="img"
      aria-label="Knowledge Impact Radar 5-axis chart"
    >
      {/* Concentric web rings */}
      {rings.map((r) => {
        const ringPts = Array.from({ length: count })
          .map((_, idx) => {
            const p = pointAt(idx, r);
            return `${p.x},${p.y}`;
          })
          .join(" ");
        return (
          <polygon
            key={r}
            points={ringPts}
            fill="none"
            stroke="hsl(var(--border))"
            strokeWidth={1}
          />
        );
      })}

      {/* Spokes & Axis Labels */}
      {axes.map((axis, idx) => {
        const outer = pointAt(idx, 1);
        const labelPos = pointAt(idx, 1.24);
        return (
          <g key={axis.axis}>
            <line
              x1={cx}
              y1={cy}
              x2={outer.x}
              y2={outer.y}
              stroke="hsl(var(--border))"
              strokeWidth={1}
            />
            <text
              x={labelPos.x}
              y={labelPos.y}
              textAnchor="middle"
              dominantBaseline="middle"
              className="fill-muted-foreground text-[10px] font-medium"
            >
              {axis.axis}
            </text>
          </g>
        );
      })}

      {/* Animated Data Polygon */}
      <motion.polygon
        initial={{ opacity: 0, scale: 0.7 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: 0.45, ease: "easeOut" }}
        style={{ transformOrigin: `${cx}px ${cy}px` }}
        points={polygonStr}
        fill="hsl(var(--primary) / 0.22)"
        stroke="hsl(var(--primary))"
        strokeWidth={2}
      />

      {/* Vertex Dots */}
      {dataPoints.map((pt, idx) => (
        <circle
          key={axes[idx]?.axis || idx}
          cx={pt.x}
          cy={pt.y}
          r={3.5}
          fill="hsl(var(--cyan))"
          stroke="hsl(var(--background))"
          strokeWidth={1.5}
        />
      ))}
    </svg>
  );
}

const SEVERITY_BADGE: Record<
  RadarImpactSignal["severity"],
  "destructive" | "warning" | "secondary"
> = {
  high: "destructive",
  medium: "warning",
  low: "secondary",
};

export function RadarPage() {
  const { getToken } = useClerkSafeAuth();
  const queryClient = useQueryClient();
  const { activeWorkspaceId, setActiveViewerPage } = useUIStore();

  const [focus, setFocus] = useState("");
  const [severityFilter, setSeverityFilter] = useState<string>("all");

  const { data: latestScan, isLoading } = useQuery({
    queryKey: ["radar-latest", activeWorkspaceId],
    queryFn: () => api.getLatestRadar(activeWorkspaceId!, getToken),
    enabled: Boolean(activeWorkspaceId),
  });

  const scanMutation = useMutation({
    mutationFn: () =>
      api.scanRadar(
        { workspace_id: activeWorkspaceId!, focus: focus.trim() },
        getToken
      ),
    onSuccess: (scan) => {
      queryClient.setQueryData(["radar-latest", activeWorkspaceId], scan);
      void queryClient.invalidateQueries({
        queryKey: ["dashboard-stats", activeWorkspaceId],
      });
      void queryClient.invalidateQueries({
        queryKey: ["workspace-activity", activeWorkspaceId],
      });
      toast.success(
        `Knowledge Impact Radar scan complete (${scan.overall_score}/100).`
      );
    },
    onError: (err: Error) => {
      toast.error(err.message || "Radar scan failed.");
    },
  });

  if (!activeWorkspaceId) {
    return (
      <div className="p-8 text-sm text-muted-foreground">
        Loading workspace...
      </div>
    );
  }

  const filteredSignals = (latestScan?.signals || []).filter((sig) =>
    severityFilter === "all" ? true : sig.severity === severityFilter
  );

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-4 md:p-8">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-semibold tracking-tight">
              Knowledge Impact Radar
            </h1>
            <Badge variant="default" className="font-mono text-[10px]">
              CORPUS TELEMETRY
            </Badge>
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            Detect cross-document dependencies, contradictions, compliance gaps,
            and strategic impact signals across your entire workspace.
          </p>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            scanMutation.mutate();
          }}
          className="flex w-full flex-col gap-2 sm:flex-row lg:w-auto"
        >
          <Input
            placeholder="Optional focus (e.g., SLA risks, Q4 deadlines)"
            value={focus}
            onChange={(e) => setFocus(e.target.value)}
            className="sm:w-72"
            disabled={scanMutation.isPending}
          />
          <Button
            type="submit"
            disabled={scanMutation.isPending}
            className="gap-1.5"
          >
            {scanMutation.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Radar className="h-4 w-4" />
            )}
            {scanMutation.isPending ? "Scanning Corpus..." : "Run Impact Scan"}
          </Button>
        </form>
      </div>

      {isLoading ? (
        <div className="grid gap-4 lg:grid-cols-12">
          <Skeleton className="h-80 rounded-xl lg:col-span-5" />
          <Skeleton className="h-80 rounded-xl lg:col-span-7" />
        </div>
      ) : !latestScan ? (
        <Card className="border-dashed">
          <CardContent className="flex flex-col items-center justify-center py-16 text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-xl border border-primary/30 bg-primary/10 text-primary">
              <Radar className="h-6 w-6" />
            </div>
            <p className="text-base font-semibold">
              Activate Knowledge Impact Radar
            </p>
            <p className="mt-1 max-w-md text-xs text-muted-foreground">
              Run your first scan to map cross-document concept connections,
              score corpus coverage, and surface hidden risks or knowledge gaps.
            </p>
            <Button
              className="mt-5 gap-1.5"
              onClick={() => scanMutation.mutate()}
              disabled={scanMutation.isPending}
            >
              <Zap className="h-4 w-4" />
              Run First Radar Scan
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-6">
          {/* Top Radar Visualization + Executive Brief */}
          <div className="grid gap-4 lg:grid-cols-12">
            <Card className="lg:col-span-5">
              <CardHeader className="pb-2">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-sm">5-Axis Corpus Radar</CardTitle>
                  <Badge
                    variant={latestScan.ai_enriched ? "success" : "secondary"}
                    className="text-[10px]"
                  >
                    {latestScan.ai_enriched ? "Gemini Enriched" : "Corpus Telemetry"}
                  </Badge>
                </div>
                <CardDescription>
                  Overall Readiness Score:{" "}
                  <span className="font-mono font-semibold text-foreground">
                    {latestScan.overall_score}/100
                  </span>
                </CardDescription>
              </CardHeader>
              <CardContent className="pt-2">
                <RadarPolygonChart axes={latestScan.axes} />
                <div className="mt-3 space-y-2">
                  {latestScan.axes.map((axis) => (
                    <div key={axis.axis} className="space-y-1 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-medium">{axis.axis}</span>
                        <span className="tabular-nums text-muted-foreground">
                          {axis.score}% • {axis.detail}
                        </span>
                      </div>
                      <Progress value={axis.score} className="h-1" />
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>

            <div className="flex flex-col gap-4 lg:col-span-7">
              <Card>
                <CardHeader className="pb-2">
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle className="flex items-center gap-2 text-sm">
                      <Sparkles className="h-4 w-4 text-primary" />
                      {latestScan.headline}
                    </CardTitle>
                    <span className="shrink-0 text-[11px] text-muted-foreground">
                      {formatRelativeDate(latestScan.created_at)}
                    </span>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  <p className="text-sm leading-relaxed text-muted-foreground">
                    {latestScan.executive_brief}
                  </p>
                  <div className="grid grid-cols-3 gap-3">
                    <div className="rounded-lg border border-border bg-surface p-3">
                      <p className="text-[11px] text-muted-foreground">
                        Docs Scanned
                      </p>
                      <p className="mt-1 tabular-nums text-lg font-semibold">
                        {latestScan.scanned_documents}
                      </p>
                    </div>
                    <div className="rounded-lg border border-border bg-surface p-3">
                      <p className="text-[11px] text-muted-foreground">
                        Active Signals
                      </p>
                      <p className="mt-1 tabular-nums text-lg font-semibold">
                        {latestScan.signals.length}
                      </p>
                    </div>
                    <div className="rounded-lg border border-border bg-surface p-3">
                      <p className="text-[11px] text-muted-foreground">
                        Cross-Doc Links
                      </p>
                      <p className="mt-1 tabular-nums text-lg font-semibold">
                        {latestScan.connections.length}
                      </p>
                    </div>
                  </div>
                </CardContent>
              </Card>

              {/* Topic Clusters */}
              <Card className="flex-1">
                <CardHeader className="pb-2">
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <Layers className="h-4 w-4 text-cyanaccent" />
                    Topic Clusters & Centrality
                  </CardTitle>
                  <CardDescription>
                    Recurring themes binding documents together in this
                    workspace.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  {latestScan.clusters.length === 0 ? (
                    <p className="text-xs text-muted-foreground">
                      No shared topic clusters detected yet.
                    </p>
                  ) : (
                    <div className="flex flex-wrap gap-2">
                      {latestScan.clusters.map((cluster) => (
                        <div
                          key={cluster.topic}
                          className="inline-flex items-center gap-2 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs"
                        >
                          <span className="font-medium">{cluster.topic}</span>
                          <Badge variant="secondary" className="tabular-nums text-[10px]">
                            {cluster.document_count} doc
                            {cluster.document_count !== 1 ? "s" : ""}
                          </Badge>
                        </div>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>
          </div>

          {/* Impact Signals */}
          <Card>
            <CardHeader className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
              <div>
                <CardTitle className="flex items-center gap-2 text-base">
                  <ShieldAlert className="h-4 w-4 text-primary" />
                  Impact Signals
                </CardTitle>
                <CardDescription>
                  Actionable risks, contradictions, dependencies, and coverage
                  gaps ranked by impact score.
                </CardDescription>
              </div>
              <div className="flex items-center gap-1.5">
                {(["all", "high", "medium", "low"] as const).map((sev) => (
                  <Button
                    key={sev}
                    variant={severityFilter === sev ? "default" : "outline"}
                    size="sm"
                    onClick={() => setSeverityFilter(sev)}
                    className="h-7 px-2.5 text-xs capitalize"
                  >
                    {sev}
                  </Button>
                ))}
              </div>
            </CardHeader>

            <CardContent className="space-y-3">
              {filteredSignals.length === 0 ? (
                <p className="py-6 text-center text-xs text-muted-foreground">
                  No signals match the selected severity filter.
                </p>
              ) : (
                filteredSignals.map((sig) => (
                  <div
                    key={sig.id}
                    className="rounded-xl border border-border bg-surface/70 p-4 transition-colors hover:border-primary/40"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <AlertTriangle
                          className={cn(
                            "h-4 w-4 shrink-0",
                            sig.severity === "high"
                              ? "text-destructive"
                              : sig.severity === "medium"
                                ? "text-amber-400"
                                : "text-cyanaccent"
                          )}
                        />
                        <h3 className="text-sm font-semibold">{sig.title}</h3>
                      </div>

                      <div className="flex items-center gap-1.5">
                        <Badge variant={SEVERITY_BADGE[sig.severity]} className="capitalize">
                          {sig.severity}
                        </Badge>
                        <Badge variant="outline" className="capitalize">
                          {sig.category}
                        </Badge>
                        <Badge variant="secondary" className="font-mono text-[10px]">
                          Impact {sig.impact_score}
                        </Badge>
                      </div>
                    </div>

                    <p className="mt-2 text-xs leading-relaxed text-muted-foreground">
                      {sig.description}
                    </p>

                    {sig.recommendation && (
                      <p className="mt-2 rounded-md border border-border/80 bg-background/60 px-3 py-2 text-xs text-foreground">
                        <span className="font-medium text-primary">
                          Recommended action:
                        </span>{" "}
                        {sig.recommendation}
                      </p>
                    )}

                    {sig.affected_documents.length > 0 && (
                      <div className="mt-3 flex flex-wrap gap-1.5">
                        {sig.affected_documents.map((ref) => (
                          <Link
                            key={`${sig.id}-${ref.document_id}`}
                            to={`/documents/${encodeURIComponent(ref.document_id)}`}
                            onClick={() => setActiveViewerPage(ref.page_number)}
                            className="inline-flex items-center gap-1 rounded-md border border-border bg-card px-2 py-1 text-[11px] font-medium transition-colors hover:border-primary/50 hover:text-primary"
                          >
                            <FileText className="h-3 w-3 text-muted-foreground" />
                            <span className="max-w-[180px] truncate">{ref.title}</span>
                            <ArrowRight className="h-3 w-3" />
                          </Link>
                        ))}
                      </div>
                    )}
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          {/* Cross-Document Connections & Document Impact Ranking */}
          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-sm">
                  <GitBranch className="h-4 w-4 text-primary" />
                  Cross-Document Connections
                </CardTitle>
                <CardDescription>
                  Pairs of documents linked by shared topics, entities, or
                  terminology.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2.5">
                {latestScan.connections.length === 0 ? (
                  <p className="text-xs text-muted-foreground">
                    Upload or tag at least 2 related documents to reveal cross-document links.
                  </p>
                ) : (
                  latestScan.connections.slice(0, 6).map((conn, idx) => (
                    <div
                      key={`${conn.source_id}-${conn.target_id}-${idx}`}
                      className="rounded-lg border border-border bg-surface/70 p-3 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-medium">
                          {conn.source_title} ↔ {conn.target_title}
                        </span>
                        <Badge variant="secondary" className="font-mono text-[10px]">
                          {Math.round(conn.strength * 100)}% link
                        </Badge>
                      </div>
                      <div className="mt-2 flex flex-wrap gap-1">
                        {conn.shared_concepts.map((concept) => (
                          <Badge key={concept} variant="outline" className="text-[10px]">
                            {concept}
                          </Badge>
                        ))}
                      </div>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-sm">
                  <Compass className="h-4 w-4 text-cyanaccent" />
                  Document Centrality & Impact
                </CardTitle>
                <CardDescription>
                  Files ranked by cross-document connectivity, depth, and
                  extracted intelligence.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2.5">
                {latestScan.document_impacts.map((doc) => (
                  <Link
                    key={doc.document_id}
                    to={`/documents/${encodeURIComponent(doc.document_id)}`}
                    className="block rounded-lg border border-border bg-surface/70 p-3 transition-colors hover:border-primary/40"
                  >
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <span className="truncate font-medium">{doc.title}</span>
                      <span className="shrink-0 font-mono text-primary">
                        {doc.impact_score}/100
                      </span>
                    </div>
                    <Progress value={doc.impact_score} className="mt-2 h-1" />
                    <div className="mt-1.5 flex items-center justify-between text-[11px] text-muted-foreground">
                      <span>
                        {doc.connection_count} link
                        {doc.connection_count !== 1 ? "s" : ""} • {doc.page_count}p
                      </span>
                      <span className="truncate">
                        {doc.topics.slice(0, 3).join(", ")}
                      </span>
                    </div>
                  </Link>
                ))}
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
