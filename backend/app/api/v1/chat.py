
from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from starlette.requests import Request

from app.api.deps import get_rag_service
from app.core.rate_limit import require_rate_limit
from app.core.security import CurrentUser, get_current_user
from app.models.schemas import (
    AskRequest,
    ChatMessageOut,
    ChatThreadCreate,
    ChatThreadOut,
)
from app.services.rag_service import RagService

logger = logging.getLogger(__name__)

router = APIRouter()

HEARTBEAT_INTERVAL_SECONDS = 15


@router.post(
    "/threads",
    response_model=ChatThreadOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_thread(
    payload: ChatThreadCreate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[RagService, Depends(get_rag_service)],
) -> ChatThreadOut:
    return await service.create_thread(
        user.user_id,
        payload,
    )


@router.get(
    "/threads",
    response_model=list[ChatThreadOut],
)
async def list_threads(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[RagService, Depends(get_rag_service)],
    workspace_id: str = Query(..., min_length=1, max_length=64),
    document_id: str | None = Query(
        default=None,
        min_length=1,
        max_length=64,
    ),
) -> list[ChatThreadOut]:
    return await service.list_threads(
        user_id=user.user_id,
        workspace_id=workspace_id,
        document_id=document_id,
    )


@router.get(
    "/threads/{thread_id}/messages",
    response_model=list[ChatMessageOut],
)
async def list_messages(
    thread_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[RagService, Depends(get_rag_service)],
) -> list[ChatMessageOut]:
    return await service.list_messages(
        user.user_id,
        thread_id,
    )


@router.delete(
    "/threads/{thread_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_thread(
    thread_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[RagService, Depends(get_rag_service)],
) -> None:
    await service.delete_thread(
        user.user_id,
        thread_id,
    )


@router.post(
    "/threads/{thread_id}/ask",
    dependencies=[Depends(require_rate_limit("chat_ask", ai_endpoint=True))],
)
async def ask_question_stream(
    thread_id: str,
    payload: AskRequest,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[RagService, Depends(get_rag_service)],
) -> StreamingResponse:
    async def event_generator() -> AsyncIterator[str]:
        stream = service.stream_answer(
            user_id=user.user_id,
            thread_id=thread_id,
            req=payload,
        )

        iterator = stream.__aiter__()

        try:
            while True:
                if await request.is_disconnected():
                    logger.debug("Chat client disconnected")
                    break

                try:
                    item = await asyncio.wait_for(
                        iterator.__anext__(),
                        timeout=HEARTBEAT_INTERVAL_SECONDS,
                    )
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                except StopAsyncIteration:
                    break

                event_name = item["event"]
                encoded = json.dumps(
                    item["data"],
                    default=str,
                    ensure_ascii=False,
                )

                yield (
                    f"event: {event_name}\n"
                    f"data: {encoded}\n\n"
                )

        except asyncio.CancelledError:
            logger.debug("Chat stream cancelled")
            raise

        except Exception:
            logger.exception("Unexpected chat streaming error")
            error_data = json.dumps(
                {"message": "The chat stream encountered an unexpected error."}
            )
            yield f"event: error\ndata: {error_data}\n\n"

        finally:
            close = getattr(iterator, "aclose", None)
            if close is not None:
                await close()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-store",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "Content-Encoding": "identity",
        },
    )
