
import { useCallback, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  FileText,
  Loader2,
  UploadCloud,
  X,
  RefreshCw,
} from "lucide-react";
import { toast } from "sonner";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { api } from "@/lib/api";
import { useClerkSafeAuth } from "@/lib/auth";
import { cn, formatBytes } from "@/lib/utils";
import { useUIStore } from "@/stores/uiStore";

const MAX_MB = 25;
const MAX_BYTES = MAX_MB * 1024 * 1024;
const ACCEPTED_EXT = [".pdf", ".docx"];

interface QueuedFile {
  id: string;
  file: File;
  workspaceId: string;
  status: "pending" | "uploading" | "done" | "error";
  error?: string;
}

interface UploadVariables {
  item: QueuedFile;
}

function createFileId(file: File): string {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }

  return `${file.name}-${file.size}-${file.lastModified}-${Math.random()
    .toString(36)
    .slice(2, 9)}`;
}

export function UploadDialog() {
  const {
    uploadDialogOpen,
    setUploadDialogOpen,
    activeWorkspaceId,
  } = useUIStore();

  const { getToken } = useClerkSafeAuth();
  const queryClient = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);

  const [isDragging, setIsDragging] = useState(false);
  const [queue, setQueue] = useState<QueuedFile[]>([]);

  const updateQueueItem = useCallback(
    (id: string, updates: Partial<QueuedFile>) => {
      setQueue((previous) =>
        previous.map((item) =>
          item.id === id ? { ...item, ...updates } : item
        )
      );
    },
    []
  );

  const uploadMutation = useMutation({
    mutationFn: async ({ item }: UploadVariables) => {
      updateQueueItem(item.id, {
        status: "uploading",
        error: undefined,
      });

      return api.uploadDocument(
        item.workspaceId,
        item.file,
        getToken
      );
    },

    onSuccess: async (doc, { item }) => {
      updateQueueItem(item.id, { status: "done" });

      toast.success(`Uploaded "${doc.title}" — processing started.`);

      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ["documents", item.workspaceId],
        }),
        queryClient.invalidateQueries({
          queryKey: ["dashboard-stats", item.workspaceId],
        }),
        queryClient.invalidateQueries({
          queryKey: ["workspaces"],
        }),
      ]);
    },

    onError: (error: Error, { item }) => {
      updateQueueItem(item.id, {
        status: "error",
        error: error.message || "Upload failed.",
      });

      toast.error(
        `Failed to upload ${item.file.name}: ${
          error.message || "Unknown error"
        }`
      );
    },
  });

  const validateAndQueue = useCallback(
    (files: FileList | File[]) => {
      const incoming = Array.from(files);
      const validEntries: QueuedFile[] = [];

      if (!activeWorkspaceId) {
        toast.error("Please select a workspace first.");
        return;
      }

      for (const file of incoming) {
        const lowerName = file.name.toLowerCase();

        const hasValidExtension = ACCEPTED_EXT.some((extension) =>
          lowerName.endsWith(extension)
        );

        if (!hasValidExtension) {
          toast.error(
            `Unsupported file "${file.name}". Only PDF and DOCX are allowed.`
          );
          continue;
        }

        if (file.size === 0) {
          toast.error(`"${file.name}" is empty.`);
          continue;
        }

        if (file.size > MAX_BYTES) {
          toast.error(`"${file.name}" exceeds the ${MAX_MB} MB limit.`);
          continue;
        }

        validEntries.push({
          id: createFileId(file),
          file,
          workspaceId: activeWorkspaceId,
          status: "pending",
        });
      }

      if (validEntries.length === 0) return;

      setQueue((previous) => [...previous, ...validEntries]);

      validEntries.forEach((item) => {
        uploadMutation.mutate({ item });
      });
    },
    [activeWorkspaceId, uploadMutation]
  );

  const retryUpload = (item: QueuedFile) => {
    if (item.status !== "error") return;

    updateQueueItem(item.id, {
      status: "pending",
      error: undefined,
    });

    uploadMutation.mutate({ item });
  };

  const removeQueueItem = (id: string) => {
    setQueue((previous) =>
      previous.filter(
        (item) => item.id !== id || item.status === "uploading"
      )
    );
  };

  const handleClose = (open: boolean) => {
    setUploadDialogOpen(open);
    setIsDragging(false);

    // Keep upload history when the dialog closes.
    // Uploads continue in the background.
  };

  const clearCompleted = () => {
    setQueue((previous) =>
      previous.filter(
        (item) =>
          item.status === "uploading" ||
          item.status === "pending"
      )
    );
  };

  const hasCompletedOrFailed = queue.some(
    (item) => item.status === "done" || item.status === "error"
  );

  const hasUploading = queue.some(
    (item) => item.status === "uploading"
  );

  return (
    <Dialog open={uploadDialogOpen} onOpenChange={handleClose}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Upload Documents</DialogTitle>
          <DialogDescription>
            Drag and drop PDF or DOCX files (up to {MAX_MB} MB each).
            Scanned PDFs are automatically OCR-processed.
          </DialogDescription>
        </DialogHeader>

        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          className="hidden"
          onChange={(event) => {
            if (event.target.files?.length) {
              validateAndQueue(event.target.files);
            }

            event.target.value = "";
          }}
        />

        <div
          onDragOver={(event) => {
            event.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={(event) => {
            event.preventDefault();

            if (!event.currentTarget.contains(event.relatedTarget as Node)) {
              setIsDragging(false);
            }
          }}
          onDrop={(event) => {
            event.preventDefault();
            setIsDragging(false);

            if (event.dataTransfer.files?.length) {
              validateAndQueue(event.dataTransfer.files);
            }
          }}
          onClick={() => inputRef.current?.click()}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              inputRef.current?.click();
            }
          }}
          role="button"
          tabIndex={0}
          aria-label="Choose documents to upload"
          className={cn(
            "flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition-all",
            isDragging
              ? "border-primary bg-primary/5"
              : "border-border/80 bg-muted/30 hover:border-primary/50 hover:bg-muted/50"
          )}
        >
          <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-full border border-border bg-background shadow-subtle">
            <UploadCloud className="h-5 w-5 text-primary" />
          </div>

          <p className="text-sm font-medium">
            Drop files here or{" "}
            <span className="text-primary">browse computer</span>
          </p>

          <p className="mt-1 text-xs text-muted-foreground">
            Supports native and scanned PDFs (.pdf) and Word documents (.docx)
          </p>

          <p className="mt-1 text-[11px] text-muted-foreground">
            Maximum {MAX_MB} MB per file
          </p>
        </div>

        {queue.length > 0 && (
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <p className="text-xs font-medium">
                Upload queue ({queue.length})
              </p>

              {hasCompletedOrFailed && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="h-7 text-xs"
                  onClick={clearCompleted}
                  disabled={hasUploading}
                >
                  Clear completed
                </Button>
              )}
            </div>

            <div className="max-h-52 space-y-2 overflow-y-auto pr-1">
              {queue.map((item) => (
                <div
                  key={item.id}
                  className="flex items-center justify-between gap-3 rounded-lg border border-border bg-card px-3 py-2.5"
                >
                  <div className="flex min-w-0 flex-1 items-center gap-2.5">
                    <FileText className="h-4 w-4 shrink-0 text-muted-foreground" />

                    <div className="min-w-0 flex-1">
                      <p className="truncate text-xs font-medium">
                        {item.file.name}
                      </p>

                      <p className="text-[11px] text-muted-foreground">
                        {formatBytes(item.file.size)}
                        {item.status === "pending" && " · Waiting"}
                        {item.status === "uploading" && " · Uploading"}
                        {item.status === "done" && " · Uploaded"}
                        {item.status === "error" && (
                          <span className="ml-2 text-destructive">
                            {item.error}
                          </span>
                        )}
                      </p>

                      {item.status === "uploading" && (
                        <Progress value={60} className="mt-1.5 h-1" />
                      )}
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-1">
                    {item.status === "uploading" && (
                      <Loader2 className="h-4 w-4 animate-spin text-primary" />
                    )}

                    {item.status === "done" && (
                      <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                    )}

                    {item.status === "error" && (
                      <>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-7 w-7"
                          aria-label={`Retry upload of ${item.file.name}`}
                          onClick={() => retryUpload(item)}
                        >
                          <RefreshCw className="h-3.5 w-3.5" />
                        </Button>

                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-7 w-7 text-destructive"
                          aria-label={`Remove ${item.file.name}`}
                          onClick={() => removeQueueItem(item.id)}
                        >
                          <X className="h-3.5 w-3.5" />
                        </Button>
                      </>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
