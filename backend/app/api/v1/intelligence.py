
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.deps import get_intelligence_service
from app.core.rate_limit import require_rate_limit
from app.core.security import CurrentUser, get_current_user
from app.models.schemas import (
    CompareRequest,
    ComparisonOut,
    DocumentSummary,
    EntityExtraction,
    QuizGenerateRequest,
    QuizGradeOut,
    QuizGradeRequest,
    QuizOut,
)
from app.services.intelligence_service import IntelligenceService

router = APIRouter()

DocumentId = Annotated[
    str,
    Path(min_length=1, max_length=64),
]

QuizId = Annotated[
    str,
    Path(min_length=1, max_length=64),
]


@router.post(
    "/documents/{document_id}/summarize",
    response_model=DocumentSummary,
    dependencies=[Depends(require_rate_limit("intelligence_summarize", ai_endpoint=True))],
)
async def summarize_document(
    document_id: DocumentId,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[IntelligenceService, Depends(get_intelligence_service)],
) -> DocumentSummary:
    return await service.generate_summary(
        user.user_id,
        document_id,
    )


@router.post(
    "/documents/{document_id}/entities",
    response_model=EntityExtraction,
    dependencies=[Depends(require_rate_limit("intelligence_entities", ai_endpoint=True))],
)
async def extract_entities(
    document_id: DocumentId,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[IntelligenceService, Depends(get_intelligence_service)],
) -> EntityExtraction:
    return await service.extract_entities(
        user.user_id,
        document_id,
    )


@router.post(
    "/compare",
    response_model=ComparisonOut,
    dependencies=[Depends(require_rate_limit("intelligence_compare", ai_endpoint=True))],
)
async def compare_documents(
    payload: CompareRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[IntelligenceService, Depends(get_intelligence_service)],
) -> ComparisonOut:
    return await service.compare_documents(
        user.user_id,
        payload,
    )


@router.get(
    "/comparisons",
    response_model=list[ComparisonOut],
)
async def list_comparisons(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[IntelligenceService, Depends(get_intelligence_service)],
    workspace_id: str = Query(
        ...,
        min_length=1,
        max_length=64,
    ),
) -> list[ComparisonOut]:
    return await service.list_comparisons(
        user.user_id,
        workspace_id,
    )


@router.post(
    "/quizzes",
    response_model=QuizOut,
    dependencies=[Depends(require_rate_limit("intelligence_quiz", ai_endpoint=True))],
)
async def generate_quiz(
    payload: QuizGenerateRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[IntelligenceService, Depends(get_intelligence_service)],
) -> QuizOut:
    return await service.generate_quiz(
        user.user_id,
        payload,
    )


@router.get(
    "/quizzes",
    response_model=list[QuizOut],
)
async def list_quizzes(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[IntelligenceService, Depends(get_intelligence_service)],
    workspace_id: str = Query(
        ...,
        min_length=1,
        max_length=64,
    ),
    document_id: str | None = Query(
        default=None,
        min_length=1,
        max_length=64,
    ),
) -> list[QuizOut]:
    return await service.list_quizzes(
        user_id=user.user_id,
        workspace_id=workspace_id,
        document_id=document_id,
    )


@router.post(
    "/quizzes/{quiz_id}/grade",
    response_model=QuizGradeOut,
)
async def grade_quiz(
    quiz_id: QuizId,
    payload: QuizGradeRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[IntelligenceService, Depends(get_intelligence_service)],
) -> QuizGradeOut:
    return await service.grade_quiz(
        user.user_id,
        quiz_id,
        payload.answers,
    )
