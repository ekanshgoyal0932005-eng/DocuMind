
import { useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import {
  ArrowRight,
  FileText,
  Loader2,
  Search,
} from "lucide-react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useClerkSafeAuth } from "@/lib/auth";
import { useUIStore } from "@/stores/uiStore";
import type { SearchHit } from "@/types/api";

export function SearchPage() {
  const { getToken } = useClerkSafeAuth();
  const { activeWorkspaceId, setActiveViewerPage } = useUIStore();

  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const [submittedQuery, setSubmittedQuery] = useState("");

  const searchMutation = useMutation({
    mutationFn: ({
      workspaceId,
      searchQuery,
    }: {
      workspaceId: string;
      searchQuery: string;
    }) =>
      api.searchDocuments(
        {
          workspace_id: workspaceId,
          query: searchQuery,
          limit: 15,
        },
        getToken,
      ),
    onSuccess: (res) => {
      setHits(res.hits);
    },
    onError: (err: Error) => {
      toast.error(err.message || "Search failed. Please try again.");
    },
  });

  useEffect(() => {
    setHits(null);
    setSubmittedQuery("");
    setQuery("");
    searchMutation.reset();
    // Reset search state when the active workspace changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeWorkspaceId]);

  const handleSearch = (searchQuery: string) => {
    const trimmedQuery = searchQuery.trim();

    if (!trimmedQuery || !activeWorkspaceId) {
      return;
    }

    setHits(null);
    setSubmittedQuery(trimmedQuery);

    searchMutation.mutate({
      workspaceId: activeWorkspaceId,
      searchQuery: trimmedQuery,
    });
  };

  const handleRetry = () => {
    if (submittedQuery) {
      handleSearch(submittedQuery);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-4 md:p-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">
          Semantic Search
        </h1>

        <p className="mt-1 text-sm text-muted-foreground">
          Search across all workspace documents by meaning and jump directly
          to matching pages.
        </p>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          handleSearch(query);
        }}
        className="flex gap-2"
      >
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />

          <Input
            placeholder="Search concepts, clauses, figures, or exact terms..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="pl-9"
            disabled={!activeWorkspaceId || searchMutation.isPending}
            aria-label="Search workspace documents"
          />
        </div>

        <Button
          type="submit"
          disabled={
            !query.trim() ||
            !activeWorkspaceId ||
            searchMutation.isPending
          }
        >
          {searchMutation.isPending ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            "Search"
          )}
        </Button>
      </form>

      {!activeWorkspaceId ? (
        <Card className="border-dashed">
          <CardContent className="py-12 text-center text-sm text-muted-foreground">
            Select a workspace to search its documents.
          </CardContent>
        </Card>
      ) : searchMutation.isPending ? (
        <Card className="border-dashed">
          <CardContent className="flex flex-col items-center justify-center py-14 text-center">
            <Loader2 className="mb-3 h-8 w-8 animate-spin text-primary" />
            <p className="text-sm font-medium">Searching documents...</p>
            <p className="mt-1 text-xs text-muted-foreground">
              Finding relevant passages in your workspace.
            </p>
          </CardContent>
        </Card>
      ) : searchMutation.isError ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center gap-3 py-12 text-center">
            <Search className="h-8 w-8 text-muted-foreground/50" />
            <div>
              <p className="text-sm font-medium">Search failed</p>
              <p className="mt-1 text-xs text-muted-foreground">
                {searchMutation.error instanceof Error
                  ? searchMutation.error.message
                  : "Something went wrong. Please try again."}
              </p>
            </div>

            <Button
              variant="outline"
              size="sm"
              onClick={handleRetry}
              disabled={!submittedQuery}
            >
              Retry Search
            </Button>
          </CardContent>
        </Card>
      ) : hits === null ? (
        <Card className="border-dashed">
          <CardContent className="flex flex-col items-center justify-center py-14 text-center">
            <Search className="mb-2 h-8 w-8 text-muted-foreground/50" />
            <p className="text-sm font-medium">
              Search your workspace knowledge
            </p>
            <p className="mt-1 max-w-sm text-xs text-muted-foreground">
              Uses Qdrant vector similarity with automatic keyword fallback.
            </p>
          </CardContent>
        </Card>
      ) : hits.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center">
            <p className="text-sm font-medium">
              No matching passages found
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              Try different keywords or a broader search for
              {" "}“{submittedQuery}”.
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          <p className="text-xs text-muted-foreground">
            Found {hits.length} matching passage
            {hits.length === 1 ? "" : "s"} for “{submittedQuery}”
          </p>

          {hits.map((hit, idx) => (
            <Card
              key={`${hit.document_id}-${hit.chunk_index}-${idx}`}
              className="transition-colors hover:border-primary/40"
            >
              <CardContent className="space-y-2 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex min-w-0 flex-1 items-center gap-2">
                    <FileText className="h-4 w-4 shrink-0 text-primary" />

                    <span className="truncate text-sm font-semibold">
                      {hit.document_title}
                    </span>

                    <Badge
                      variant="outline"
                      className="shrink-0 font-mono text-[10px]"
                    >
                      p.{hit.page_number}
                    </Badge>

                    <Badge
                      variant="secondary"
                      className="shrink-0 font-mono text-[10px]"
                    >
                      {(hit.score * 100).toFixed(0)}% match
                    </Badge>
                  </div>

                  <Button
                    variant="ghost"
                    size="sm"
                    className="h-7 gap-1 text-xs"
                    asChild
                  >
                    <Link
                      to={`/documents/${encodeURIComponent(hit.document_id)}`}
                      onClick={() => setActiveViewerPage(hit.page_number)}
                    >
                      Open page
                      <ArrowRight className="h-3 w-3" />
                    </Link>
                  </Button>
                </div>

                <p className="text-xs leading-relaxed text-muted-foreground">
                  {hit.snippet}
                </p>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
