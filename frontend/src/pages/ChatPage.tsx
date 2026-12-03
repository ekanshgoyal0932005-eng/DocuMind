
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Check, FileText, Filter } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ChatPanel } from "@/components/intelligence/ChatPanel";
import { api } from "@/lib/api";
import { useClerkSafeAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { useUIStore } from "@/stores/uiStore";
import type { Citation } from "@/types/api";

export function ChatPage() {
  const { getToken } = useClerkSafeAuth();
  const { activeWorkspaceId } = useUIStore();

  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null);

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["documents", activeWorkspaceId, "ready"],
    queryFn: () =>
      api.listDocuments(
        { workspaceId: activeWorkspaceId!, status: "ready" },
        getToken
      ),
    enabled: Boolean(activeWorkspaceId),
  });

  useEffect(() => {
    setSelectedDocIds([]);
    setActiveCitation(null);
  }, [activeWorkspaceId]);

  const readyDocs = data?.items ?? [];
  const readyDocIds = new Set(readyDocs.map((doc) => doc.id));

  useEffect(() => {
    setSelectedDocIds((previous) =>
      previous.filter((id) => readyDocIds.has(id))
    );
  }, [data]);

  const toggleDoc = (id: string) => {
    setSelectedDocIds((previous) =>
      previous.includes(id)
        ? previous.filter((item) => item !== id)
        : [...previous, id]
    );
  };

  if (!activeWorkspaceId) {
    return (
      <div className="p-8 text-sm text-muted-foreground">
        Loading workspace...
      </div>
    );
  }

  return (
    <div className="grid h-[calc(100vh-3.25rem)] gap-3 p-3 lg:grid-cols-12">
      <Card className="flex flex-col overflow-hidden lg:col-span-3">
        <CardHeader className="border-b border-border pb-3">
          <CardTitle className="flex items-center justify-between text-xs uppercase tracking-wider text-muted-foreground">
            <span className="flex items-center gap-1.5">
              <Filter className="h-3.5 w-3.5" />
              Document Scope
            </span>
            <Badge variant="secondary" className="text-[10px]">
              {selectedDocIds.length === 0
                ? "All ready"
                : `${selectedDocIds.length} selected`}
            </Badge>
          </CardTitle>
        </CardHeader>

        <CardContent className="flex-1 space-y-1.5 overflow-y-auto p-3">
          {isLoading ? (
            <p className="p-2 text-xs text-muted-foreground">
              Loading documents...
            </p>
          ) : isError ? (
            <div className="space-y-2 p-2 text-xs text-muted-foreground">
              <p>Could not load documents.</p>
              <button
                type="button"
                onClick={() => void refetch()}
                className="font-medium text-primary underline"
              >
                Try again
              </button>
            </div>
          ) : readyDocs.length === 0 ? (
            <p className="p-2 text-xs text-muted-foreground">
              No processed documents in this workspace yet.
            </p>
          ) : (
            readyDocs.map((doc) => {
              const selected = selectedDocIds.includes(doc.id);

              return (
                <button
                  key={doc.id}
                  type="button"
                  aria-pressed={selected}
                  onClick={() => toggleDoc(doc.id)}
                  className={cn(
                    "flex w-full items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-left text-xs transition-colors",
                    selected
                      ? "border-primary bg-primary/5 font-medium"
                      : "border-transparent hover:bg-accent/60"
                  )}
                >
                  <div className="flex min-w-0 items-center gap-2">
                    <FileText className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                    <span className="truncate">{doc.title}</span>
                  </div>

                  {selected && (
                    <Check className="h-3.5 w-3.5 shrink-0 text-primary" />
                  )}
                </button>
              );
            })
          )}

          {activeCitation && (
            <div className="mt-4 rounded-lg border border-primary/30 bg-primary/5 p-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-primary">
                  Citation [{activeCitation.index}] • p.
                  {activeCitation.page_number}
                </span>

                <Link
                  to={`/documents/${encodeURIComponent(activeCitation.document_id)}`}
                  className="text-[11px] font-medium text-primary underline"
                >
                  Open doc
                </Link>
              </div>

              <p className="mt-1 font-medium">
                {activeCitation.document_title}
              </p>

              <p className="mt-1 line-clamp-5 text-[11px] text-muted-foreground">
                “{activeCitation.snippet}”
              </p>
            </div>
          )}
        </CardContent>
      </Card>

      <div className="min-h-0 lg:col-span-9">
        <ChatPanel
          workspaceId={activeWorkspaceId}
          documentIds={
            selectedDocIds.length > 0 ? selectedDocIds : undefined
          }
          onSelectCitation={setActiveCitation}
          starterPrompts={[
            "Synthesize the main themes across all selected documents.",
            "Are there any conflicting figures or timelines across these files?",
            "List top action items and responsible owners.",
          ]}
        />
      </div>
    </div>
  );
}
