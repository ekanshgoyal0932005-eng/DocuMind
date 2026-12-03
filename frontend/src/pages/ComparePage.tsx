import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, FileText, GitCompare, Loader2, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useClerkSafeAuth } from "@/lib/auth";
import { cn, formatRelativeDate } from "@/lib/utils";
import { useUIStore } from "@/stores/uiStore";
import type { ComparisonResult } from "@/types/api";

export function ComparePage() {
  const { getToken } = useClerkSafeAuth();
  const queryClient = useQueryClient();
  const { activeWorkspaceId } = useUIStore();

  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [focusPrompt, setFocusPrompt] = useState("");
  const [activeResult, setActiveResult] = useState<ComparisonResult | null>(null);

  const { data: docsData } = useQuery({
    queryKey: ["documents", activeWorkspaceId, "ready"],
    queryFn: () =>
      api.listDocuments({ workspaceId: activeWorkspaceId!, status: "ready" }, getToken),
    enabled: Boolean(activeWorkspaceId),
  });

  const { data: history = [] } = useQuery({
    queryKey: ["comparisons", activeWorkspaceId],
    queryFn: () => api.listComparisons(activeWorkspaceId!, getToken),
    enabled: Boolean(activeWorkspaceId),
  });

  const compareMutation = useMutation({
    mutationFn: () =>
      api.compareDocuments(
        {
          workspace_id: activeWorkspaceId!,
          document_ids: selectedIds,
          focus_prompt: focusPrompt,
        },
        getToken
      ),
    onSuccess: (res) => {
      setActiveResult(res);
      queryClient.invalidateQueries({ queryKey: ["comparisons", activeWorkspaceId] });
      toast.success("Document comparison complete.");
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const docs = docsData?.items || [];
  const displayed = activeResult || history[0] || null;

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id);
      if (prev.length >= 5) {
        toast.info("Select up to 5 documents to compare.");
        return prev;
      }
      return [...prev, id];
    });
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-4 md:p-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Compare Documents</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Select 2 to 5 documents to generate a structured side-by-side analysis of similarities, differences, and key metrics.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm">1. Choose Documents ({selectedIds.length}/5 selected)</CardTitle>
          <CardDescription>Only processed documents with status “Ready” are eligible.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {docs.length < 2 ? (
            <p className="text-xs text-muted-foreground">
              Upload and process at least two documents to run a comparison.
            </p>
          ) : (
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {docs.map((doc) => {
                const checked = selectedIds.includes(doc.id);
                return (
                  <button
                    key={doc.id}
                    type="button"
                    onClick={() => toggleSelect(doc.id)}
                    className={cn(
                      "flex items-center justify-between gap-2 rounded-lg border px-3 py-2.5 text-left text-xs transition-all",
                      checked
                        ? "border-primary bg-primary/5 font-medium"
                        : "border-border hover:bg-accent/50"
                    )}
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <FileText className="h-4 w-4 shrink-0 text-primary" />
                      <span className="truncate">{doc.title}</span>
                    </div>
                    {checked && <Check className="h-4 w-4 shrink-0 text-primary" />}
                  </button>
                );
              })}
            </div>
          )}

          <div className="flex flex-col gap-3 sm:flex-row">
            <Input
              placeholder="Optional focus (e.g., Pricing terms, SLAs, termination clauses, revenue metrics)"
              value={focusPrompt}
              onChange={(e) => setFocusPrompt(e.target.value)}
            />
            <Button
              disabled={selectedIds.length < 2 || compareMutation.isPending}
              onClick={() => compareMutation.mutate()}
              className="shrink-0 gap-1.5"
            >
              {compareMutation.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <GitCompare className="h-4 w-4" />
              )}
              Run Comparison
            </Button>
          </div>
        </CardContent>
      </Card>

      {displayed && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              {displayed.document_titles.map((t) => (
                <Badge key={t} variant="secondary">
                  {t}
                </Badge>
              ))}
            </div>
            <span className="text-xs text-muted-foreground">
              {formatRelativeDate(displayed.created_at)}
            </span>
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-sm">
                <Sparkles className="h-4 w-4 text-primary" /> Executive Summary
              </CardTitle>
            </CardHeader>
            <CardContent className="text-sm leading-relaxed">
              {displayed.executive_summary}
            </CardContent>
          </Card>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-sm">Key Similarities</CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="space-y-2 text-sm">
                  {displayed.similarities.map((s, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-500" />
                      <span>{s}</span>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-sm">Key Differences</CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="space-y-2 text-sm">
                  {displayed.differences.map((d, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-500" />
                      <span>{d}</span>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          </div>

          {displayed.matrix.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle className="text-sm">Comparison Matrix</CardTitle>
              </CardHeader>
              <CardContent className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-border text-muted-foreground">
                      <th className="py-2 pr-4 font-medium">Dimension</th>
                      {displayed.document_titles.map((title) => (
                        <th key={title} className="py-2 px-3 font-medium">
                          {title}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/70">
                    {displayed.matrix.map((row, idx) => (
                      <tr key={idx}>
                        <td className="py-2.5 pr-4 font-medium">{row.dimension}</td>
                        {displayed.document_titles.map((title) => (
                          <td key={title} className="py-2.5 px-3 text-muted-foreground">
                            {row.values[title] || Object.values(row.values)[0] || "—"}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
