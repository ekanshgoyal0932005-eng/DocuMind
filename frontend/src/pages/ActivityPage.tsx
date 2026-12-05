import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  FolderKanban,
  MessageSquareText,
  Radar,
  Sparkles,
  UploadCloud,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useClerkSafeAuth } from "@/lib/auth";
import { formatRelativeDate } from "@/lib/utils";
import { useUIStore } from "@/stores/uiStore";
import type { ActivityCategory } from "@/types/api";

const CATEGORY_OPTIONS: { value: string; label: string }[] = [
  { value: "all", label: "All Events" },
  { value: "upload", label: "Uploads" },
  { value: "processing", label: "Processing" },
  { value: "chat", label: "AI Chat" },
  { value: "intelligence", label: "Intelligence" },
  { value: "radar", label: "Impact Radar" },
  { value: "workspace", label: "Workspace" },
];

const CATEGORY_ICON: Record<ActivityCategory, typeof Activity> = {
  upload: UploadCloud,
  processing: CheckCircle2,
  chat: MessageSquareText,
  intelligence: Sparkles,
  radar: Radar,
  workspace: FolderKanban,
};

export function ActivityPage() {
  const { getToken } = useClerkSafeAuth();
  const { activeWorkspaceId } = useUIStore();
  const [category, setCategory] = useState("all");

  const { data: logs = [], isLoading } = useQuery({
    queryKey: ["workspace-activity", activeWorkspaceId, category],
    queryFn: () =>
      api.listWorkspaceActivity(activeWorkspaceId!, category, getToken),
    enabled: Boolean(activeWorkspaceId),
  });

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-4 md:p-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Activity</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Real-time audit timeline of document uploads, indexing runs, AI chat
          turns, extractions, and Radar scans.
        </p>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {CATEGORY_OPTIONS.map((opt) => (
          <Button
            key={opt.value}
            variant={category === opt.value ? "default" : "outline"}
            size="sm"
            onClick={() => setCategory(opt.value)}
            className="h-8 text-xs"
          >
            {opt.label}
          </Button>
        ))}
      </div>

      {isLoading ? (
        <div className="space-y-3">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-16 rounded-xl" />
          ))}
        </div>
      ) : logs.length === 0 ? (
        <Card className="border-dashed">
          <CardContent className="flex flex-col items-center justify-center py-14 text-center">
            <Activity className="mb-2 h-8 w-8 text-muted-foreground/50" />
            <p className="text-sm font-medium">No activity recorded yet</p>
            <p className="mt-1 max-w-sm text-xs text-muted-foreground">
              Upload documents, chat with AI, or run a Knowledge Impact Radar
              scan to see workspace events here.
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-2.5">
          {logs.map((item) => {
            const Icon = CATEGORY_ICON[item.category] || Activity;
            return (
              <Card key={item.id} className="transition-colors hover:border-primary/40">
                <CardContent className="flex items-start justify-between gap-4 p-4">
                  <div className="flex min-w-0 items-start gap-3">
                    <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border bg-surface text-primary">
                      <Icon className="h-4 w-4" />
                    </div>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm font-medium">{item.title}</p>
                        <Badge variant="outline" className="text-[10px] capitalize">
                          {item.category}
                        </Badge>
                      </div>
                      {item.description && (
                        <p className="mt-0.5 text-xs text-muted-foreground">
                          {item.description}
                        </p>
                      )}
                      {item.document_id && (
                        <Link
                          to={`/documents/${encodeURIComponent(item.document_id)}`}
                          className="mt-1.5 inline-flex items-center gap-1 text-[11px] font-medium text-primary hover:underline"
                        >
                          Open document <ArrowRight className="h-3 w-3" />
                        </Link>
                      )}
                    </div>
                  </div>
                  <span className="shrink-0 text-[11px] text-muted-foreground">
                    {formatRelativeDate(item.created_at)}
                  </span>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
