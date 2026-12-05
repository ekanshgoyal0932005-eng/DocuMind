from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DocumentStatus = Literal[
    "uploaded",
    "parsing",
    "ocr",
    "chunking",
    "embedding",
    "summarizing",
    "ready",
    "failed",
]
FileType = Literal["pdf", "docx"]
ActivityCategory = Literal[
    "upload",
    "processing",
    "chat",
    "intelligence",
    "radar",
    "workspace",
]


class StrictInputModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


def validate_nonempty_ids(values: list[str]) -> list[str]:
    if any(not value.strip() for value in values):
        raise ValueError("IDs cannot contain empty values.")
    return values


# ---------------------------------------------------------------------------
# Workspaces, Activity & Dashboard
# ---------------------------------------------------------------------------
class WorkspaceCreate(StrictInputModel):
    name: str = Field(..., min_length=1, max_length=80)
    description: str = Field(default="", max_length=300)


class WorkspaceUpdate(StrictInputModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=300)


class WorkspaceOut(BaseModel):
    id: str
    user_id: str
    name: str
    slug: str
    description: str = ""
    is_default: bool = False
    document_count: int = 0
    created_at: datetime
    updated_at: datetime


class ActivityLogOut(BaseModel):
    id: str
    workspace_id: str
    category: ActivityCategory
    action: str
    title: str
    description: str = ""
    document_id: str | None = None
    document_title: str | None = None
    created_at: datetime


class DailyActivityPoint(BaseModel):
    date: str
    label: str
    uploads: int = 0
    ai_interactions: int = 0


class RadarSummaryOut(BaseModel):
    scan_id: str
    overall_score: int = Field(..., ge=0, le=100)
    signal_count: int = 0
    high_impact_count: int = 0
    connection_count: int = 0
    scanned_documents: int = 0
    headline: str = ""
    created_at: datetime


class DashboardStatsOut(BaseModel):
    total_documents: int
    ready_documents: int
    processing_documents: int
    failed_documents: int
    total_pages: int
    total_storage_bytes: int
    total_chat_messages: int
    total_summaries: int
    recent_documents: list[DocumentOut]
    recently_accessed_documents: list[DocumentOut] = Field(default_factory=list)
    recent_activity: list[ActivityLogOut] = Field(default_factory=list)
    file_type_breakdown: dict[str, int] = Field(default_factory=dict)
    status_breakdown: dict[str, int] = Field(default_factory=dict)
    daily_activity: list[DailyActivityPoint] = Field(default_factory=list)
    radar_summary: RadarSummaryOut | None = None
    ai_insights: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Documents & Processing
# ---------------------------------------------------------------------------
class DocumentSummary(StrictInputModel):
    overview: str = Field(default="", max_length=12000)
    key_points: list[str] = Field(default_factory=list, max_length=100)
    topics: list[str] = Field(default_factory=list, max_length=100)
    generated_at: datetime | None = None


class EntityExtraction(StrictInputModel):
    people: list[str] = Field(default_factory=list, max_length=200)
    organizations: list[str] = Field(default_factory=list, max_length=200)
    dates: list[str] = Field(default_factory=list, max_length=200)
    amounts: list[str] = Field(default_factory=list, max_length=200)
    locations: list[str] = Field(default_factory=list, max_length=200)
    key_terms: list[str] = Field(default_factory=list, max_length=200)
    action_items: list[str] = Field(default_factory=list, max_length=200)
    generated_at: datetime | None = None


class PagePreview(StrictInputModel):
    page_number: int = Field(..., ge=1)
    text: str = Field(..., max_length=20000)
    ocr_used: bool = False


class OutlineItem(BaseModel):
    title: str
    page_number: int = Field(..., ge=1)
    level: int = Field(default=1, ge=1, le=3)


class RelatedDocumentOut(BaseModel):
    id: str
    title: str
    file_type: FileType
    shared_topics: list[str] = Field(default_factory=list)
    similarity_score: float = Field(default=0.0, ge=0.0, le=1.0)


class DocumentOut(BaseModel):
    id: str
    user_id: str
    workspace_id: str
    title: str
    original_filename: str
    file_type: FileType
    mime_type: str
    file_size: int = Field(..., ge=0)
    sha256: str
    page_count: int = Field(default=0, ge=0)
    word_count: int = Field(default=0, ge=0)
    chunk_count: int = Field(default=0, ge=0)
    status: DocumentStatus
    progress: int = Field(default=0, ge=0, le=100)
    status_message: str = Field(default="", max_length=500)
    error_message: str | None = Field(default=None, max_length=1000)
    tags: list[str] = Field(default_factory=list, max_length=50)
    ocr_applied: bool = False
    summary: DocumentSummary | None = None
    entities: EntityExtraction | None = None
    last_accessed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class DocumentDetailOut(DocumentOut):
    pages_preview: list[PagePreview] = Field(default_factory=list, max_length=1000)
    outline: list[OutlineItem] = Field(default_factory=list)
    related_documents: list[RelatedDocumentOut] = Field(default_factory=list)


class DocumentUpdate(StrictInputModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    tags: list[str] | None = Field(default=None, max_length=50)

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str] | None) -> list[str] | None:
        if value is not None:
            if any(not tag.strip() for tag in value):
                raise ValueError("Tags cannot be empty.")
            if any(len(tag) > 50 for tag in value):
                raise ValueError("Each tag must be at most 50 characters.")
        return value


class DocumentListOut(BaseModel):
    items: list[DocumentOut]
    total: int = Field(..., ge=0)


class SearchRequest(StrictInputModel):
    workspace_id: str = Field(..., min_length=1, max_length=128)
    query: str = Field(..., min_length=1, max_length=500)
    document_ids: list[str] | None = Field(default=None, max_length=100)
    file_type: FileType | None = None
    limit: int = Field(default=10, ge=1, le=50)

    @field_validator("document_ids")
    @classmethod
    def validate_document_ids(
        cls, value: list[str] | None
    ) -> list[str] | None:
        if value is not None:
            validate_nonempty_ids(value)
        return value


class SearchHit(BaseModel):
    document_id: str
    document_title: str
    file_type: FileType
    page_number: int = Field(..., ge=1)
    chunk_index: int = Field(..., ge=0)
    score: float
    snippet: str


class SearchResponse(BaseModel):
    query: str
    hits: list[SearchHit]


# ---------------------------------------------------------------------------
# Chat & Citations
# ---------------------------------------------------------------------------
class CitationOut(BaseModel):
    index: int = Field(..., ge=1)
    document_id: str
    document_title: str
    page_number: int = Field(..., ge=1)
    snippet: str = Field(..., max_length=5000)
    score: float = 0.0


class ChatThreadCreate(StrictInputModel):
    workspace_id: str = Field(..., min_length=1, max_length=128)
    document_id: str | None = Field(default=None, min_length=1, max_length=128)
    title: str = Field(default="New conversation", min_length=1, max_length=140)


class ChatThreadOut(BaseModel):
    id: str
    user_id: str
    workspace_id: str
    document_id: str | None = None
    title: str
    created_at: datetime
    updated_at: datetime


class ChatMessageOut(BaseModel):
    id: str
    thread_id: str
    role: Literal["user", "assistant"]
    content: str
    citations: list[CitationOut] = Field(default_factory=list, max_length=100)
    model: str | None = None
    created_at: datetime


class AskRequest(StrictInputModel):
    question: str = Field(..., min_length=1, max_length=4000)
    document_ids: list[str] | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, min_length=1, max_length=150)
    top_k: int = Field(default=6, ge=1, le=20)

    @field_validator("document_ids")
    @classmethod
    def validate_document_ids(
        cls, value: list[str] | None
    ) -> list[str] | None:
        if value is not None:
            validate_nonempty_ids(value)
        return value


# ---------------------------------------------------------------------------
# Advanced Intelligence: Comparison & Quizzes
# ---------------------------------------------------------------------------
class CompareRequest(StrictInputModel):
    workspace_id: str = Field(..., min_length=1, max_length=128)
    document_ids: list[str] = Field(..., min_length=2, max_length=5)
    focus_prompt: str = Field(default="", max_length=1000)

    @field_validator("document_ids")
    @classmethod
    def validate_document_ids(cls, value: list[str]) -> list[str]:
        validate_nonempty_ids(value)
        if len(set(value)) != len(value):
            raise ValueError("Duplicate document IDs are not allowed.")
        return value


class ComparisonMetricRow(StrictInputModel):
    dimension: str = Field(..., min_length=1, max_length=200)
    values: dict[str, str] = Field(..., max_length=20)


class ComparisonOut(BaseModel):
    id: str
    workspace_id: str
    document_ids: list[str]
    document_titles: list[str]
    focus_prompt: str
    executive_summary: str
    similarities: list[str] = Field(default_factory=list, max_length=100)
    differences: list[str] = Field(default_factory=list, max_length=100)
    matrix: list[ComparisonMetricRow] = Field(default_factory=list, max_length=100)
    recommendation: str = ""
    created_at: datetime


class QuizGenerateRequest(StrictInputModel):
    workspace_id: str = Field(..., min_length=1, max_length=128)
    document_id: str = Field(..., min_length=1, max_length=128)
    num_questions: int = Field(default=5, ge=3, le=15)
    difficulty: Literal["easy", "medium", "hard"] = "medium"


class QuizQuestion(StrictInputModel):
    id: str = Field(..., min_length=1, max_length=128)
    type: Literal["multiple_choice", "short_answer"] = "multiple_choice"
    question: str = Field(..., min_length=1, max_length=2000)
    options: list[str] = Field(default_factory=list, max_length=10)
    correct_answer: str = Field(..., min_length=1, max_length=1000)
    explanation: str = Field(default="", max_length=3000)
    page_number: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def validate_question(self) -> QuizQuestion:
        if self.type == "multiple_choice":
            if len(self.options) < 2:
                raise ValueError(
                    "Multiple-choice questions need at least two options."
                )

            normalized = [option.strip().casefold() for option in self.options]

            if any(not option for option in normalized):
                raise ValueError("Quiz options cannot be empty.")

            if len(set(normalized)) != len(normalized):
                raise ValueError("Quiz options must be unique.")

            if self.correct_answer.strip().casefold() not in normalized:
                raise ValueError(
                    "Correct answer must match one of the options."
                )

        elif self.options:
            raise ValueError("Short-answer questions cannot contain options.")

        return self


class QuizOut(BaseModel):
    id: str
    workspace_id: str
    document_id: str
    document_title: str
    difficulty: Literal["easy", "medium", "hard"]
    questions: list[QuizQuestion] = Field(..., min_length=1, max_length=15)
    created_at: datetime


class QuizGradeRequest(StrictInputModel):
    answers: dict[str, str] = Field(..., min_length=1, max_length=15)

    @field_validator("answers")
    @classmethod
    def validate_answers(cls, value: dict[str, str]) -> dict[str, str]:
        if any(not key.strip() for key in value):
            raise ValueError("Answer question IDs cannot be empty.")

        if any(len(answer) > 4000 for answer in value.values()):
            raise ValueError("Each answer must be at most 4000 characters.")

        return value


class QuizGradeItem(BaseModel):
    question_id: str
    user_answer: str
    correct_answer: str
    is_correct: bool
    explanation: str
    page_number: int = Field(..., ge=1)


class QuizGradeOut(BaseModel):
    quiz_id: str
    score: int = Field(..., ge=0)
    total: int = Field(..., ge=0)
    percentage: float = Field(..., ge=0, le=100)
    results: list[QuizGradeItem]


# ---------------------------------------------------------------------------
# Knowledge Impact Radar
# ---------------------------------------------------------------------------
class RadarScanRequest(StrictInputModel):
    workspace_id: str = Field(..., min_length=1, max_length=128)
    focus: str = Field(default="", max_length=600)


class RadarAxisScore(BaseModel):
    axis: str
    score: int = Field(..., ge=0, le=100)
    detail: str = ""


class RadarDocRef(BaseModel):
    document_id: str
    title: str
    page_number: int = 1


class RadarImpactSignal(BaseModel):
    id: str
    severity: Literal["high", "medium", "low"]
    category: Literal["contradiction", "risk", "opportunity", "dependency", "gap"]
    title: str
    description: str
    recommendation: str = ""
    impact_score: int = Field(..., ge=0, le=100)
    affected_documents: list[RadarDocRef] = Field(default_factory=list)


class RadarTopicCluster(BaseModel):
    topic: str
    document_count: int = Field(..., ge=1)
    document_ids: list[str] = Field(default_factory=list)
    centrality: float = Field(..., ge=0.0, le=1.0)


class RadarConnection(BaseModel):
    source_id: str
    source_title: str
    target_id: str
    target_title: str
    shared_concepts: list[str] = Field(default_factory=list)
    strength: float = Field(..., ge=0.0, le=1.0)


class RadarDocumentImpact(BaseModel):
    document_id: str
    title: str
    file_type: FileType
    page_count: int = 0
    impact_score: int = Field(..., ge=0, le=100)
    connection_count: int = 0
    topics: list[str] = Field(default_factory=list)


class RadarScanOut(BaseModel):
    id: str
    workspace_id: str
    focus: str = ""
    overall_score: int = Field(..., ge=0, le=100)
    headline: str
    executive_brief: str
    ai_enriched: bool = False
    scanned_documents: int = 0
    axes: list[RadarAxisScore] = Field(default_factory=list)
    signals: list[RadarImpactSignal] = Field(default_factory=list)
    clusters: list[RadarTopicCluster] = Field(default_factory=list)
    connections: list[RadarConnection] = Field(default_factory=list)
    document_impacts: list[RadarDocumentImpact] = Field(default_factory=list)
    created_at: datetime


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    app_name: str
    environment: str
    mongodb: dict[str, Any]
    qdrant: dict[str, Any]
