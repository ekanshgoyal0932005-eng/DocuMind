
import type {
  ActivityLog,
  ChatMessage,
  ChatThread,
  Citation,
  ComparisonResult,
  DashboardStats,
  DocumentDetail,
  DocumentItem,
  DocumentListResponse,
  DocumentSummary,
  EntityExtraction,
  Quiz,
  QuizGradeResult,
  RadarScan,
  RadarSummary,
  SearchResponse,
  Workspace,
} from "@/types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api/v1";

export type TokenGetter = () => Promise<string | null>;

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function encodeId(id: string): string {
  return encodeURIComponent(id);
}

async function authHeaders(
  getToken?: TokenGetter
): Promise<Record<string, string>> {
  const headers: Record<string, string> = {};

  if (getToken) {
    const token = await getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
  }

  return headers;
}

async function requestJson<T>(
  path: string,
  options: RequestInit & { getToken?: TokenGetter } = {}
): Promise<T> {
  const { getToken, headers: customHeaders, ...rest } = options;
  const auth = await authHeaders(getToken);
  const headers = new Headers(auth);

  if (rest.body && !(rest.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  new Headers(customHeaders).forEach((value, key) => {
    headers.set(key, value);
  });

  const res = await fetch(`${API_BASE}${path}`, {
    ...rest,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;

    try {
      const errBody = await res.json();
      if (typeof errBody?.detail === "string") {
        detail = errBody.detail;
      }
    } catch {
      // Ignore non-JSON error responses.
    }

    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return res.json() as Promise<T>;
}

type StreamHandlers = {
  onCitations?: (citations: Citation[]) => void;
  onToken?: (token: string) => void;
  onDone?: (message: ChatMessage) => void;
  onError?: (error: string) => void;
};

function processSseBlock(
  block: string,
  handlers: StreamHandlers
): boolean {
  let eventName = "message";
  const dataLines: string[] = [];

  for (const line of block.split(/\r?\n/)) {
    if (line.startsWith("event:")) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trimStart());
    }
  }

  if (dataLines.length === 0) return false;

  try {
    const parsed = JSON.parse(dataLines.join("\n"));

    switch (eventName) {
      case "citations":
        handlers.onCitations?.(parsed as Citation[]);
        return false;

      case "token":
        if (typeof parsed.token === "string") {
          handlers.onToken?.(parsed.token);
        }
        return false;

      case "done":
        handlers.onDone?.(parsed as ChatMessage);
        return true;

      case "error": {
        const message =
          typeof parsed.detail === "string"
            ? parsed.detail
            : typeof parsed.message === "string"
              ? parsed.message
              : "AI response failed.";
        handlers.onError?.(message);
        return true;
      }

      default:
        return false;
    }
  } catch {
    handlers.onError?.("Received an invalid response from the AI stream.");
    return true;
  }
}

export const api = {
  // Workspaces & Dashboard
  listWorkspaces: (getToken?: TokenGetter) =>
    requestJson<Workspace[]>("/workspaces", { getToken }),

  createWorkspace: (
    payload: { name: string; description?: string },
    getToken?: TokenGetter
  ) =>
    requestJson<Workspace>("/workspaces", {
      method: "POST",
      body: JSON.stringify(payload),
      getToken,
    }),

  getDashboardStats: (workspaceId: string, getToken?: TokenGetter) =>
    requestJson<DashboardStats>(
      `/workspaces/${encodeId(workspaceId)}/stats`,
      { getToken }
    ),

  // Documents
  listDocuments: (
    params: {
      workspaceId: string;
      q?: string;
      fileType?: string;
      status?: string;
      tag?: string;
    },
    getToken?: TokenGetter
  ) => {
    const search = new URLSearchParams({
      workspace_id: params.workspaceId,
    });

    if (params.q) search.set("q", params.q);
    if (params.fileType && params.fileType !== "all") {
      search.set("file_type", params.fileType);
    }
    if (params.status && params.status !== "all") {
      search.set("status", params.status);
    }
    if (params.tag) search.set("tag", params.tag);

    return requestJson<DocumentListResponse>(
      `/documents?${search.toString()}`,
      { getToken }
    );
  },

  getDocument: (documentId: string, getToken?: TokenGetter) =>
    requestJson<DocumentDetail>(
      `/documents/${encodeId(documentId)}`,
      { getToken }
    ),

  uploadDocument: (
    workspaceId: string,
    file: File,
    getToken?: TokenGetter
  ) => {
    const form = new FormData();
    form.append("workspace_id", workspaceId);
    form.append("file", file);

    return requestJson<DocumentItem>("/documents/upload", {
      method: "POST",
      body: form,
      getToken,
    });
  },

  updateDocument: (
    documentId: string,
    payload: { title?: string; tags?: string[] },
    getToken?: TokenGetter
  ) =>
    requestJson<DocumentItem>(`/documents/${encodeId(documentId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
      getToken,
    }),

  deleteDocument: (documentId: string, getToken?: TokenGetter) =>
    requestJson<void>(`/documents/${encodeId(documentId)}`, {
      method: "DELETE",
      getToken,
    }),

  reprocessDocument: (documentId: string, getToken?: TokenGetter) =>
    requestJson<DocumentItem>(
      `/documents/${encodeId(documentId)}/reprocess`,
      {
        method: "POST",
        getToken,
      }
    ),

  fetchDocumentFileBlob: async (
    documentId: string,
    getToken?: TokenGetter
  ): Promise<string> => {
    const auth = await authHeaders(getToken);

    const res = await fetch(
      `${API_BASE}/documents/${encodeId(documentId)}/file`,
      { headers: auth }
    );

    if (!res.ok) {
      throw new ApiError(res.status, "Unable to load document file.");
    }

    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },

  searchDocuments: (
    payload: {
      workspace_id: string;
      query: string;
      document_ids?: string[];
      file_type?: "pdf" | "docx";
      limit?: number;
    },
    getToken?: TokenGetter
  ) =>
    requestJson<SearchResponse>("/documents/search", {
      method: "POST",
      body: JSON.stringify(payload),
      getToken,
    }),

  // Chat & Streaming RAG
  listThreads: (
    workspaceId: string,
    documentId?: string,
    getToken?: TokenGetter
  ) => {
    const search = new URLSearchParams({
      workspace_id: workspaceId,
    });

    if (documentId) search.set("document_id", documentId);

    return requestJson<ChatThread[]>(
      `/chat/threads?${search.toString()}`,
      { getToken }
    );
  },

  createThread: (
    payload: {
      workspace_id: string;
      document_id?: string | null;
      title?: string;
    },
    getToken?: TokenGetter
  ) =>
    requestJson<ChatThread>("/chat/threads", {
      method: "POST",
      body: JSON.stringify(payload),
      getToken,
    }),

  listMessages: (threadId: string, getToken?: TokenGetter) =>
    requestJson<ChatMessage[]>(
      `/chat/threads/${encodeId(threadId)}/messages`,
      { getToken }
    ),

  deleteThread: (threadId: string, getToken?: TokenGetter) =>
    requestJson<void>(`/chat/threads/${encodeId(threadId)}`, {
      method: "DELETE",
      getToken,
    }),

  askQuestionStream: async (
    threadId: string,
    payload: {
      question: string;
      document_ids?: string[];
      model?: string;
      top_k?: number;
    },
    handlers: StreamHandlers,
    getToken?: TokenGetter
  ): Promise<void> => {
    const auth = await authHeaders(getToken);
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 90000);

    let reader: ReadableStreamDefaultReader<Uint8Array> | undefined;
    let receivedDone = false;

    try {
      const res = await fetch(
        `${API_BASE}/chat/threads/${encodeId(threadId)}/ask`,
        {
          method: "POST",
          headers: {
            ...auth,
            "Content-Type": "application/json",
            Accept: "text/event-stream",
          },
          body: JSON.stringify(payload),
          signal: controller.signal,
        }
      );

      if (!res.ok) {
        let detail = "Failed to stream AI response.";

        try {
          const body = await res.json();
          if (typeof body?.detail === "string") detail = body.detail;
        } catch {
          // Ignore non-JSON error responses.
        }

        throw new ApiError(res.status, detail);
      }

      if (!res.body) {
        throw new ApiError(res.status, "AI stream is unavailable.");
      }

      reader = res.body.getReader();

      const decoder = new TextDecoder();
      let buffer = "";

      const processBuffer = (flush: boolean): void => {
        const normalized = buffer.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
        const blocks = normalized.split("\n\n");

        buffer = flush ? "" : blocks.pop() || "";

        for (const block of blocks) {
          if (!block.trim()) continue;

          if (processSseBlock(block, handlers)) {
            receivedDone = true;
            return;
          }
        }

        if (flush && buffer.trim()) {
          if (processSseBlock(buffer, handlers)) {
            receivedDone = true;
          }
        }
      };

      while (!receivedDone) {
        const { value, done } = await reader.read();

        if (done) {
          buffer += decoder.decode();
          processBuffer(true);
          break;
        }

        buffer += decoder.decode(value, { stream: true });
        processBuffer(false);
      }

      if (!receivedDone) {
        handlers.onError?.(
          "AI stream ended unexpectedly. Please try again."
        );
      }
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") {
        handlers.onError?.("AI response timed out after 90 seconds.");
        return;
      }

      if (err instanceof ApiError) {
        handlers.onError?.(err.message);
        return;
      }

      throw err;
    } finally {
      clearTimeout(timeoutId);

      if (reader) {
        try {
          await reader.cancel();
        } catch {
          // The stream may already be closed.
        }

        reader.releaseLock();
      }
    }
  },

  // Intelligence: Summary, Entities, Comparison, Quizzes
  summarizeDocument: (documentId: string, getToken?: TokenGetter) =>
    requestJson<DocumentSummary>(
      `/intelligence/documents/${encodeId(documentId)}/summarize`,
      {
        method: "POST",
        getToken,
      }
    ),

  extractEntities: (documentId: string, getToken?: TokenGetter) =>
    requestJson<EntityExtraction>(
      `/intelligence/documents/${encodeId(documentId)}/entities`,
      {
        method: "POST",
        getToken,
      }
    ),

  compareDocuments: (
    payload: {
      workspace_id: string;
      document_ids: string[];
      focus_prompt?: string;
    },
    getToken?: TokenGetter
  ) =>
    requestJson<ComparisonResult>("/intelligence/compare", {
      method: "POST",
      body: JSON.stringify(payload),
      getToken,
    }),

  listComparisons: (workspaceId: string, getToken?: TokenGetter) => {
    const search = new URLSearchParams({
      workspace_id: workspaceId,
    });

    return requestJson<ComparisonResult[]>(
      `/intelligence/comparisons?${search.toString()}`,
      { getToken }
    );
  },

  generateQuiz: (
    payload: {
      workspace_id: string;
      document_id: string;
      num_questions?: number;
      difficulty?: "easy" | "medium" | "hard";
    },
    getToken?: TokenGetter
  ) =>
    requestJson<Quiz>("/intelligence/quizzes", {
      method: "POST",
      body: JSON.stringify(payload),
      getToken,
    }),

  listQuizzes: (
    workspaceId: string,
    documentId?: string,
    getToken?: TokenGetter
  ) => {
    const search = new URLSearchParams({
      workspace_id: workspaceId,
    });

    if (documentId) search.set("document_id", documentId);

    return requestJson<Quiz[]>(
      `/intelligence/quizzes?${search.toString()}`,
      { getToken }
    );
  },

  gradeQuiz: (
    quizId: string,
    answers: Record<string, string>,
    getToken?: TokenGetter
  ) =>
    requestJson<QuizGradeResult>(
      `/intelligence/quizzes/${encodeId(quizId)}/grade`,
      {
        method: "POST",
        body: JSON.stringify({ answers }),
        getToken,
      }
    ),

  // Activity Feed
  listWorkspaceActivity: (
    workspaceId: string,
    category?: string,
    getToken?: TokenGetter
  ) => {
    const search = new URLSearchParams();
    if (category && category !== "all") search.set("category", category);
    const qs = search.toString();
    return requestJson<ActivityLog[]>(
      `/workspaces/${encodeId(workspaceId)}/activity${qs ? `?${qs}` : ""}`,
      { getToken }
    );
  },

  // Knowledge Impact Radar
  scanRadar: (
    payload: { workspace_id: string; focus?: string },
    getToken?: TokenGetter
  ) =>
    requestJson<RadarScan>("/radar/scan", {
      method: "POST",
      body: JSON.stringify(payload),
      getToken,
    }),

  getLatestRadar: (workspaceId: string, getToken?: TokenGetter) =>
    requestJson<RadarScan | null>(
      `/radar/latest?workspace_id=${encodeURIComponent(workspaceId)}`,
      { getToken }
    ),

  listRadarHistory: (workspaceId: string, getToken?: TokenGetter) =>
    requestJson<RadarSummary[]>(
      `/radar/history?workspace_id=${encodeURIComponent(workspaceId)}`,
      { getToken }
    ),
};
