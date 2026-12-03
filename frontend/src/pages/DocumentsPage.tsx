
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Edit3,
  ExternalLink,
  FileText,
  RefreshCw,
  Search,
  Tag,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/documents/StatusBadge";
import { api } from "@/lib/api";
import { useClerkSafeAuth } from "@/lib/auth";
import { formatBytes, formatRelativeDate } from "@/lib/utils";
import { useUIStore } from "@/stores/uiStore";
import type { DocumentItem } from "@/types/api";

export function DocumentsPage() {
  const { getToken } = useClerkSafeAuth();
  const queryClient = useQueryClient();
  const { activeWorkspaceId, setUploadDialogOpen } = useUIStore();

  const [searchQuery, setSearchQuery] = useState("");
  const [fileType, setFileType] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");

  const [editingDoc, setEditingDoc] = useState<DocumentItem | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editTags, setEditTags] = useState("");

  // Close the edit dialog when switching workspaces.
  useEffect(() => {
    setEditingDoc(null);
    setEditTitle("");
    setEditTags("");
  }, [activeWorkspaceId]);

  const documentsQueryKey = [
    "documents",
    activeWorkspaceId,
    searchQuery,
    fileType,
    statusFilter,
  ];

  const { data, isLoading, isError, error } = useQuery({
    queryKey: documentsQueryKey,
    queryFn: () =>
      api.listDocuments(
        {
          workspaceId: activeWorkspaceId!,
          q: searchQuery.trim() || undefined,
          fileType,
          status: statusFilter,
        },
        getToken
      ),
    enabled: Boolean(activeWorkspaceId),
    refetchInterval: (query) => {
      const items = query.state.data?.items || [];
      const hasActive = items.some(
        (doc) => doc.status !== "ready" && doc.status !== "failed"
      );

      return hasActive ? 2000 : false;
    },
  });

  const deleteMutation = useMutation({
    mutationFn: async (variables: {
      id: string;
      workspaceId: string;
    }) => {
      await api.deleteDocument(variables.id, getToken);
      return variables;
    },
    onSuccess: async ({ workspaceId }) => {
      toast.success("Document deleted from workspace and vector index.");

      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ["documents", workspaceId],
        }),
        queryClient.invalidateQueries({
          queryKey: ["dashboard-stats", workspaceId],
        }),
        queryClient.invalidateQueries({
          queryKey: ["document", workspaceId],
        }),
      ]);
    },
    onError: (err: Error) => {
      toast.error(err.message || "Could not delete document.");
    },
  });

  const updateMutation = useMutation({
    mutationFn: async (variables: {
      id: string;
      title: string;
      tags: string[];
      workspaceId: string;
    }) => {
      const result = await api.updateDocument(
        variables.id,
        {
          title: variables.title,
          tags: variables.tags,
        },
        getToken
      );

      return {
        result,
        workspaceId: variables.workspaceId,
      };
    },
    onSuccess: async ({ workspaceId }) => {
      toast.success("Document updated.");
      setEditingDoc(null);
      setEditTitle("");
      setEditTags("");

      await queryClient.invalidateQueries({
        queryKey: ["documents", workspaceId],
      });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Could not update document.");
    },
  });

  const reprocessMutation = useMutation({
    mutationFn: async (variables: {
      id: string;
      workspaceId: string;
    }) => {
      await api.reprocessDocument(variables.id, getToken);
      return variables;
    },
    onSuccess: async ({ workspaceId }) => {
      toast.success("Reprocessing started.");

      await queryClient.invalidateQueries({
        queryKey: ["documents", workspaceId],
      });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Could not reprocess document.");
    },
  });

  const docs = data?.items || [];

  const handleDelete = (doc: DocumentItem) => {
    if (!activeWorkspaceId) return;

    const confirmed = window.confirm(
      `Are you sure you want to delete "${doc.title}"? This action cannot be undone.`
    );

    if (!confirmed) return;

    deleteMutation.mutate({
      id: doc.id,
      workspaceId: activeWorkspaceId,
    });
  };

  const handleReprocess = (doc: DocumentItem) => {
    if (!activeWorkspaceId) return;

    reprocessMutation.mutate({
      id: doc.id,
      workspaceId: activeWorkspaceId,
    });
  };

  const handleEditSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!editingDoc || !activeWorkspaceId) return;

    const title = editTitle.trim();

    if (!title) {
      toast.error("Document title cannot be empty.");
      return;
    }

    const tags = [
      ...new Set(
        editTags
          .split(",")
          .map((tag) => tag.trim())
          .filter(Boolean)
      ),
    ];

    updateMutation.mutate({
      id: editingDoc.id,
      title,
      tags,
      workspaceId: activeWorkspaceId,
    });
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-4 md:p-8">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Documents
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Manage uploaded PDFs and Word documents, inspect processing status,
            and organize tags.
          </p>
        </div>

        <Button
          size="sm"
          onClick={() => setUploadDialogOpen(true)}
          className="gap-1.5"
        >
          <UploadCloud className="h-4 w-4" />
          Upload Documents
        </Button>
      </div>

      {/* Filters */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />

          <Input
            placeholder="Filter by title, filename, or tag..."
            value={searchQuery}
            onChange={(event) => setSearchQuery(event.target.value)}
            className="pl-9"
          />
        </div>

        <div className="flex items-center gap-2">
          <Select value={fileType} onValueChange={setFileType}>
            <SelectTrigger className="w-32">
              <SelectValue placeholder="Type" />
            </SelectTrigger>

            <SelectContent>
              <SelectItem value="all">All types</SelectItem>
              <SelectItem value="pdf">PDF</SelectItem>
              <SelectItem value="docx">DOCX</SelectItem>
            </SelectContent>
          </Select>

          <Select value={statusFilter} onValueChange={setStatusFilter}>
            <SelectTrigger className="w-36">
              <SelectValue placeholder="Status" />
            </SelectTrigger>

            <SelectContent>
              <SelectItem value="all">All statuses</SelectItem>
              <SelectItem value="ready">Ready</SelectItem>
              <SelectItem value="parsing">Processing</SelectItem>
              <SelectItem value="failed">Failed</SelectItem>
            </SelectContent>
          </Select>
        </div>
      </div>

      {/* Documents */}
      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, index) => (
            <Skeleton
              key={index}
              className="h-40 rounded-xl"
            />
          ))}
        </div>
      ) : isError ? (
        <Card className="border-destructive/30">
          <CardContent className="flex flex-col items-center justify-center py-12 text-center">
            <FileText className="mb-3 h-8 w-8 text-destructive" />
            <p className="text-sm font-medium">
              Could not load documents
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              {error instanceof Error
                ? error.message
                : "An unexpected error occurred."}
            </p>
            <Button
              size="sm"
              variant="outline"
              className="mt-4"
              onClick={() =>
                queryClient.invalidateQueries({
                  queryKey: ["documents", activeWorkspaceId],
                })
              }
            >
              Try again
            </Button>
          </CardContent>
        </Card>
      ) : docs.length === 0 ? (
        <Card className="border-dashed">
          <CardContent className="flex flex-col items-center justify-center py-16 text-center">
            <FileText className="mb-3 h-9 w-9 text-muted-foreground/50" />

            <p className="text-sm font-medium">
              No documents found
            </p>

            <p className="mt-1 max-w-sm text-xs text-muted-foreground">
              {searchQuery || fileType !== "all" || statusFilter !== "all"
                ? "Try clearing your search or status filters."
                : "Upload a PDF or DOCX file to get started."}
            </p>

            <Button
              size="sm"
              className="mt-4"
              onClick={() => setUploadDialogOpen(true)}
            >
              Upload Document
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {docs.map((doc) => {
            const isDeleting =
              deleteMutation.isPending &&
              deleteMutation.variables?.id === doc.id;

            const isReprocessing =
              reprocessMutation.isPending &&
              reprocessMutation.variables?.id === doc.id;

            return (
              <Card
                key={doc.id}
                className="group flex flex-col justify-between transition-all hover:border-primary/40 hover:shadow-elevated"
              >
                <CardContent className="space-y-3 p-5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <Link
                        to={`/documents/${encodeURIComponent(doc.id)}`}
                        className="line-clamp-1 text-sm font-semibold transition-colors hover:text-primary"
                      >
                        {doc.title}
                      </Link>

                      <p className="mt-0.5 truncate font-mono text-[11px] text-muted-foreground">
                        {doc.original_filename}
                      </p>
                    </div>

                    <StatusBadge status={doc.status} />
                  </div>

                  {doc.status !== "ready" && doc.status !== "failed" ? (
                    <div className="space-y-1">
                      <Progress value={doc.progress} className="h-1.5" />
                      <p className="text-[11px] text-muted-foreground">
                        {doc.status_message}
                      </p>
                    </div>
                  ) : doc.status === "failed" ? (
                    <p className="line-clamp-2 text-xs text-destructive">
                      {doc.error_message || "Failed to process file."}
                    </p>
                  ) : (
                    <p className="line-clamp-2 text-xs leading-relaxed text-muted-foreground">
                      {doc.summary?.overview ||
                        "Indexed and ready for AI Q&A, extraction, and quizzes."}
                    </p>
                  )}

                  {doc.tags.length > 0 && (
                    <div className="flex flex-wrap gap-1">
                      {doc.tags.slice(0, 3).map((tag) => (
                        <Badge
                          key={tag}
                          variant="outline"
                          className="text-[10px]"
                        >
                          <Tag className="mr-0.5 h-2.5 w-2.5" />
                          {tag}
                        </Badge>
                      ))}
                    </div>
                  )}
                </CardContent>

                <div className="flex items-center justify-between border-t border-border/70 px-4 py-2.5 text-xs text-muted-foreground">
                  <div className="flex min-w-0 items-center gap-2">
                    <span className="font-mono text-[10px] uppercase">
                      {doc.file_type}
                    </span>
                    <span>•</span>
                    <span>{doc.page_count}p</span>
                    <span>•</span>
                    <span>{formatBytes(doc.file_size)}</span>
                    <span className="hidden xl:inline">
                      • {formatRelativeDate(doc.created_at)}
                    </span>
                  </div>

                  <div className="flex shrink-0 items-center gap-0.5">
                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-7 w-7"
                      title="Rename & edit tags"
                      disabled={deleteMutation.isPending}
                      onClick={() => {
                        setEditingDoc(doc);
                        setEditTitle(doc.title);
                        setEditTags(doc.tags.join(", "));
                      }}
                    >
                      <Edit3 className="h-3.5 w-3.5" />
                    </Button>

                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-7 w-7"
                      title="Reprocess"
                      disabled={
                        reprocessMutation.isPending ||
                        deleteMutation.isPending ||
                        doc.status !== "ready" && doc.status !== "failed"
                      }
                      onClick={() => handleReprocess(doc)}
                    >
                      {isReprocessing ? (
                        <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <RefreshCw className="h-3.5 w-3.5" />
                      )}
                    </Button>

                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-7 w-7 text-muted-foreground hover:text-destructive"
                      title="Delete"
                      disabled={deleteMutation.isPending}
                      onClick={() => handleDelete(doc)}
                    >
                      {isDeleting ? (
                        <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Trash2 className="h-3.5 w-3.5" />
                      )}
                    </Button>

                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-7 w-7 text-primary"
                      asChild
                    >
                      <Link
                        to={`/documents/${encodeURIComponent(doc.id)}`}
                        title="Open workbench"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                      </Link>
                    </Button>
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      {/* Edit Metadata Dialog */}
      <Dialog
        open={Boolean(editingDoc)}
        onOpenChange={(open) => {
          if (!open && !updateMutation.isPending) {
            setEditingDoc(null);
            setEditTitle("");
            setEditTags("");
          }
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Edit Document</DialogTitle>
            <DialogDescription>
              Update the display title and comma-separated tags.
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={handleEditSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-xs font-medium" htmlFor="document-title">
                Title
              </label>

              <Input
                id="document-title"
                value={editTitle}
                onChange={(event) => setEditTitle(event.target.value)}
                maxLength={200}
                required
                disabled={updateMutation.isPending}
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium" htmlFor="document-tags">
                Tags (comma separated)
              </label>

              <Input
                id="document-tags"
                placeholder="finance, q3, legal"
                value={editTags}
                onChange={(event) => setEditTags(event.target.value)}
                disabled={updateMutation.isPending}
              />
            </div>

            <div className="flex justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={updateMutation.isPending}
                onClick={() => {
                  setEditingDoc(null);
                  setEditTitle("");
                  setEditTags("");
                }}
              >
                Cancel
              </Button>

              <Button
                type="submit"
                disabled={
                  updateMutation.isPending ||
                  !editTitle.trim() ||
                  !editingDoc
                }
              >
                {updateMutation.isPending ? "Saving..." : "Save changes"}
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
