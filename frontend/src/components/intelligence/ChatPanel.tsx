
import { useCallback, useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BookOpen,
  Bot,
  Loader2,
  Plus,
  Send,
  Sparkles,
  Trash2,
  User,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useClerkSafeAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { useUIStore } from "@/stores/uiStore";
import type { ChatMessage, Citation } from "@/types/api";

interface ChatPanelProps {
  workspaceId: string;
  documentId?: string;
  documentIds?: string[];
  onSelectCitation?: (citation: Citation) => void;
  starterPrompts?: string[];
}

export function ChatPanel({
  workspaceId,
  documentId,
  documentIds,
  onSelectCitation,
  starterPrompts = [
    "Summarize the core findings and key numbers.",
    "What are the main risks or action items mentioned?",
    "List important dates, stakeholders, and commitments.",
  ],
}: ChatPanelProps) {
  const { getToken } = useClerkSafeAuth();
  const queryClient = useQueryClient();
  const { setHighlightedCitation } = useUIStore();

  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [streamingContent, setStreamingContent] = useState("");
  const [streamingCitations, setStreamingCitations] = useState<Citation[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [optimisticUserMsg, setOptimisticUserMsg] = useState<string | null>(null);

  const bottomRef = useRef<HTMLDivElement>(null);
  const requestIdRef = useRef(0);
  const isMountedRef = useRef(true);

  const threadQueryKey = ["threads", workspaceId, documentId || "workspace"];

  const resetStreamingState = useCallback(() => {
    requestIdRef.current += 1;
    setIsStreaming(false);
    setStreamingContent("");
    setStreamingCitations([]);
    setOptimisticUserMsg(null);
  }, []);

  // Reset chat state whenever the workspace or document changes.
  useEffect(() => {
    resetStreamingState();
    setActiveThreadId(null);
    setQuestion("");
    setHighlightedCitation(null);
  }, [
    workspaceId,
    documentId,
    resetStreamingState,
    setHighlightedCitation,
  ]);

  // Ignore callbacks after the component unmounts.
  useEffect(() => {
    isMountedRef.current = true;

    return () => {
      isMountedRef.current = false;
      requestIdRef.current += 1;
    };
  }, []);

  const { data: threads = [], isLoading: threadsLoading } = useQuery({
    queryKey: threadQueryKey,
    queryFn: () => api.listThreads(workspaceId, documentId, getToken),
    enabled: Boolean(workspaceId),
  });

  // Select a valid thread after the thread list loads or changes.
  useEffect(() => {
    if (threads.length === 0) {
      setActiveThreadId(null);
      return;
    }

    if (
      !activeThreadId ||
      !threads.some((thread) => thread.id === activeThreadId)
    ) {
      setActiveThreadId(threads[0].id);
    }
  }, [threads, activeThreadId]);

  const { data: messages = [], isLoading: messagesLoading } = useQuery({
    queryKey: ["messages", activeThreadId],
    queryFn: () => api.listMessages(activeThreadId!, getToken),
    enabled: Boolean(activeThreadId),
  });

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, streamingContent, optimisticUserMsg]);

  const switchThread = (threadId: string) => {
    if (threadId === activeThreadId) return;

    resetStreamingState();
    setActiveThreadId(threadId);
    setHighlightedCitation(null);
  };

  const createThreadMutation = useMutation({
    mutationFn: () =>
      api.createThread(
        {
          workspace_id: workspaceId,
          document_id: documentId || null,
          title: "New conversation",
        },
        getToken
      ),
    onSuccess: (thread) => {
      resetStreamingState();
      setActiveThreadId(thread.id);
      void queryClient.invalidateQueries({ queryKey: threadQueryKey });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Could not create conversation.");
    },
  });

  const deleteThreadMutation = useMutation({
    mutationFn: (threadId: string) => api.deleteThread(threadId, getToken),
    onSuccess: (_, deletedThreadId) => {
      resetStreamingState();

      if (activeThreadId === deletedThreadId) {
        setActiveThreadId(null);
        setHighlightedCitation(null);
      }

      void queryClient.invalidateQueries({ queryKey: threadQueryKey });
      void queryClient.removeQueries({
        queryKey: ["messages", deletedThreadId],
      });

      toast.success("Conversation deleted.");
    },
    onError: (err: Error) => {
      toast.error(err.message || "Could not delete conversation.");
    },
  });

  const handleCitationClick = (citation: Citation) => {
    setHighlightedCitation(citation);
    onSelectCitation?.(citation);
  };

  const sendQuestion = async (rawQuestion: string) => {
    const trimmed = rawQuestion.trim();

    if (!trimmed || isStreaming || !workspaceId) return;

    const requestId = ++requestIdRef.current;

    setQuestion("");
    setOptimisticUserMsg(trimmed);
    setStreamingContent("");
    setStreamingCitations([]);
    setIsStreaming(true);

    let targetThreadId = activeThreadId;

    try {
      if (!targetThreadId) {
        const created = await api.createThread(
          {
            workspace_id: workspaceId,
            document_id: documentId || null,
            title: trimmed.slice(0, 60),
          },
          getToken
        );

        if (!isMountedRef.current || requestId !== requestIdRef.current) {
          return;
        }

        targetThreadId = created.id;
        setActiveThreadId(created.id);

        void queryClient.invalidateQueries({ queryKey: threadQueryKey });
      }

      await api.askQuestionStream(
        targetThreadId,
        {
          question: trimmed,
          document_ids: documentIds,
          top_k: 6,
        },
        {
          onCitations: (citations) => {
            if (
              isMountedRef.current &&
              requestId === requestIdRef.current
            ) {
              setStreamingCitations(citations);
            }
          },
          onToken: (token) => {
            if (
              isMountedRef.current &&
              requestId === requestIdRef.current
            ) {
              setStreamingContent((previous) => previous + token);
            }
          },
          onDone: () => {
            if (
              !isMountedRef.current ||
              requestId !== requestIdRef.current
            ) {
              return;
            }

            setOptimisticUserMsg(null);
            setStreamingContent("");
            setStreamingCitations([]);
            setIsStreaming(false);

            void queryClient.invalidateQueries({
              queryKey: ["messages", targetThreadId],
            });

            void queryClient.invalidateQueries({
              queryKey: threadQueryKey,
            });
          },
          onError: (errorMessage) => {
            if (
              !isMountedRef.current ||
              requestId !== requestIdRef.current
            ) {
              return;
            }

            toast.error(errorMessage || "Chat response failed.");
            setIsStreaming(false);
            setOptimisticUserMsg(null);
            setStreamingContent("");
            setStreamingCitations([]);
          },
        },
        getToken
      );
    } catch (err) {
      if (
        !isMountedRef.current ||
        requestId !== requestIdRef.current
      ) {
        return;
      }

      toast.error(
        err instanceof Error ? err.message : "Streaming request failed."
      );

      setIsStreaming(false);
      setOptimisticUserMsg(null);
      setStreamingContent("");
      setStreamingCitations([]);
    }
  };

  const renderMessageBubble = (
    msg: Pick<ChatMessage, "role" | "content" | "citations">
  ) => {
    const isUser = msg.role === "user";

    return (
      <div
        className={cn(
          "flex gap-3",
          isUser ? "justify-end" : "justify-start"
        )}
      >
        {!isUser && (
          <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-border bg-primary/10 text-primary">
            <Bot className="h-3.5 w-3.5" />
          </div>
        )}

        <div
          className={cn(
            "max-w-[85%] rounded-xl px-3.5 py-2.5 text-sm leading-relaxed",
            isUser
              ? "bg-primary text-primary-foreground shadow-subtle"
              : "border border-border/80 bg-card text-card-foreground shadow-subtle"
          )}
        >
          {isUser ? (
            <p className="whitespace-pre-wrap">{msg.content}</p>
          ) : (
            <div className="space-y-3">
              <div className="prose prose-sm dark:prose-invert max-w-none leading-relaxed">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {msg.content}
                </ReactMarkdown>
              </div>

              {msg.citations && msg.citations.length > 0 && (
                <div className="border-t border-border/70 pt-2">
                  <p className="mb-1.5 flex items-center gap-1 text-[10px] font-medium uppercase tracking-wider text-muted-foreground">
                    <BookOpen className="h-3 w-3" />
                    Sources & Page Citations
                  </p>

                  <div className="flex flex-wrap gap-1.5">
                    {msg.citations.map((citation) => (
                      <button
                        key={`${citation.document_id}-${citation.index}`}
                        type="button"
                        onClick={() => handleCitationClick(citation)}
                        title={citation.snippet}
                        className="inline-flex items-center gap-1 rounded-md border border-border bg-background px-2 py-0.5 text-[11px] font-medium text-foreground transition-colors hover:border-primary/50 hover:bg-primary/5 hover:text-primary"
                      >
                        <span className="font-mono text-primary">
                          [{citation.index}]
                        </span>

                        <span className="max-w-[140px] truncate">
                          {citation.document_title}
                        </span>

                        <span className="font-mono text-[10px] text-muted-foreground">
                          p.{citation.page_number}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {isUser && (
          <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-border bg-muted text-muted-foreground">
            <User className="h-3.5 w-3.5" />
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-xl border border-border bg-card shadow-subtle">
      {/* Thread Header */}
      <div className="flex items-center justify-between gap-2 border-b border-border px-3.5 py-2">
        <div className="flex min-w-0 flex-1 items-center gap-2 overflow-x-auto">
          {threadsLoading ? (
            <Skeleton className="h-6 w-32" />
          ) : (
            threads.map((thread) => (
              <button
                key={thread.id}
                type="button"
                onClick={() => switchThread(thread.id)}
                className={cn(
                  "max-w-[160px] shrink-0 truncate rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                  thread.id === activeThreadId
                    ? "bg-accent text-foreground"
                    : "text-muted-foreground hover:bg-accent/60 hover:text-foreground"
                )}
              >
                {thread.title}
              </button>
            ))
          )}
        </div>

        <div className="flex shrink-0 items-center gap-1">
          {activeThreadId && (
            <Button
              variant="ghost"
              size="icon"
              className="h-7 w-7 text-muted-foreground hover:text-destructive"
              disabled={isStreaming || deleteThreadMutation.isPending}
              onClick={() => {
                if (
                  window.confirm(
                    "Are you sure you want to delete this conversation?"
                  )
                ) {
                  deleteThreadMutation.mutate(activeThreadId);
                }
              }}
              aria-label="Delete thread"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </Button>
          )}

          <Button
            variant="outline"
            size="sm"
            className="h-7 gap-1 px-2 text-xs"
            onClick={() => createThreadMutation.mutate()}
            disabled={
              createThreadMutation.isPending ||
              deleteThreadMutation.isPending ||
              isStreaming
            }
          >
            <Plus className="h-3.5 w-3.5" />
            New
          </Button>
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {messagesLoading ? (
          <div className="space-y-3">
            <Skeleton className="h-14 w-3/4" />
            <Skeleton className="ml-auto h-10 w-1/2" />
          </div>
        ) : messages.length === 0 && !optimisticUserMsg ? (
          <div className="flex h-full flex-col items-center justify-center py-8 text-center">
            <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-xl border border-border bg-primary/10 text-primary">
              <Sparkles className="h-5 w-5" />
            </div>

            <p className="text-sm font-medium">
              Ask anything about your documents
            </p>

            <p className="mt-1 max-w-sm text-xs text-muted-foreground">
              Answers are grounded in retrieved chunks with clickable page citations.
            </p>

            <div className="mt-5 flex flex-wrap justify-center gap-2">
              {starterPrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => void sendQuestion(prompt)}
                  disabled={isStreaming}
                  className="rounded-lg border border-border bg-background px-3 py-1.5 text-left text-xs text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground disabled:opacity-50"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <>
            {messages.map((message) => (
              <div key={message.id}>
                {renderMessageBubble(message)}
              </div>
            ))}

            {optimisticUserMsg &&
              renderMessageBubble({
                role: "user",
                content: optimisticUserMsg,
                citations: [],
              })}

            {isStreaming &&
              renderMessageBubble({
                role: "assistant",
                content:
                  streamingContent ||
                  "Searching documents and synthesizing answer...",
                citations: streamingCitations,
              })}
          </>
        )}

        <div ref={bottomRef} />
      </div>

      {/* Input Composer */}
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void sendQuestion(question);
        }}
        className="border-t border-border bg-background/60 p-3"
      >
        <div className="flex items-end gap-2 rounded-xl border border-input bg-background px-3 py-2 focus-within:ring-2 focus-within:ring-ring">
          <textarea
            rows={1}
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                void sendQuestion(question);
              }
            }}
            placeholder="Ask a question about this document..."
            disabled={isStreaming}
            className="max-h-28 flex-1 resize-none bg-transparent text-sm outline-none placeholder:text-muted-foreground disabled:opacity-60"
          />

          <Button
            type="submit"
            size="sm"
            disabled={!question.trim() || isStreaming}
            className="h-8 px-3"
          >
            {isStreaming ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Send className="h-3.5 w-3.5" />
            )}
          </Button>
        </div>

        <div className="mt-1.5 flex items-center justify-between px-1 text-[10px] text-muted-foreground">
          <span>Enter to send • Shift+Enter for new line</span>

          <Badge variant="outline" className="text-[10px]">
            Gemini RAG
          </Badge>
        </div>
      </form>
    </div>
  );
}
