export type DocumentStatus =
  | "uploaded"
  | "parsing"
  | "ocr"
  | "chunking"
  | "embedding"
  | "summarizing"
  | "ready"
  | "failed";

export type FileType = "pdf" | "docx";

export interface Workspace {
  id: string;
  user_id: string;
  name: string;
  slug: string;
  description: string;
  is_default: boolean;
  document_count: number;
  created_at: string;
  updated_at: string;
}

export interface DocumentSummary {
  overview: string;
  key_points: string[];
  topics: string[];
  generated_at?: string | null;
}

export interface EntityExtraction {
  people: string[];
  organizations: string[];
  dates: string[];
  amounts: string[];
  locations: string[];
  key_terms: string[];
  action_items: string[];
  generated_at?: string | null;
}

export interface PagePreview {
  page_number: number;
  text: string;
  ocr_used: boolean;
}

export interface DocumentItem {
  id: string;
  user_id: string;
  workspace_id: string;
  title: string;
  original_filename: string;
  file_type: FileType;
  mime_type: string;
  file_size: number;
  sha256: string;
  page_count: number;
  word_count: number;
  chunk_count: number;
  status: DocumentStatus;
  progress: number;
  status_message: string;
  error_message?: string | null;
  tags: string[];
  ocr_applied: boolean;
  summary?: DocumentSummary | null;
  entities?: EntityExtraction | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentDetail extends DocumentItem {
  pages_preview: PagePreview[];
}

export interface DocumentListResponse {
  items: DocumentItem[];
  total: number;
}

export interface DashboardStats {
  total_documents: number;
  ready_documents: number;
  processing_documents: number;
  failed_documents: number;
  total_pages: number;
  total_storage_bytes: number;
  total_chat_messages: number;
  total_summaries: number;
  recent_documents: DocumentItem[];
}

export interface SearchHit {
  document_id: string;
  document_title: string;
  file_type: string;
  page_number: number;
  chunk_index: number;
  score: number;
  snippet: string;
}

export interface SearchResponse {
  query: string;
  hits: SearchHit[];
}

export interface Citation {
  index: number;
  document_id: string;
  document_title: string;
  page_number: number;
  snippet: string;
  score: number;
}

export interface ChatThread {
  id: string;
  user_id: string;
  workspace_id: string;
  document_id?: string | null;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  thread_id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  model?: string | null;
  created_at: string;
}

export interface ComparisonMetricRow {
  dimension: string;
  values: Record<string, string>;
}

export interface ComparisonResult {
  id: string;
  workspace_id: string;
  document_ids: string[];
  document_titles: string[];
  focus_prompt: string;
  executive_summary: string;
  similarities: string[];
  differences: string[];
  matrix: ComparisonMetricRow[];
  recommendation: string;
  created_at: string;
}

export interface QuizQuestion {
  id: string;
  type: "multiple_choice" | "short_answer";
  question: string;
  options: string[];
  correct_answer: string;
  explanation: string;
  page_number: number;
}

export interface Quiz {
  id: string;
  workspace_id: string;
  document_id: string;
  document_title: string;
  difficulty: "easy" | "medium" | "hard";
  questions: QuizQuestion[];
  created_at: string;
}

export interface QuizGradeItem {
  question_id: string;
  user_answer: string;
  correct_answer: string;
  is_correct: boolean;
  explanation: string;
  page_number: number;
}

export interface QuizGradeResult {
  quiz_id: string;
  score: number;
  total: number;
  percentage: number;
  results: QuizGradeItem[];
}
