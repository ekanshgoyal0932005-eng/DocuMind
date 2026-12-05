from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.api.deps import get_activity_service, get_workspace_service
from app.core.security import CurrentUser, get_current_user
from app.models.schemas import (
    ActivityLogOut,
    DashboardStatsOut,
    WorkspaceCreate,
    WorkspaceOut,
    WorkspaceUpdate,
)
from app.services.activity_service import ActivityService
from app.services.workspace_service import WorkspaceService

router = APIRouter()


WorkspaceId = Annotated[
    str,
    Path(
        min_length=1,
        max_length=64,
        pattern=r"^[a-zA-Z0-9-]+$",
    ),
]


@router.get("", response_model=list[WorkspaceOut])
async def list_workspaces(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> list[WorkspaceOut]:
    """List all workspaces belonging to the authenticated user."""
    return await service.list_workspaces(user.user_id)


@router.post(
    "",
    response_model=WorkspaceOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_workspace(
    payload: WorkspaceCreate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> WorkspaceOut:
    """Create a workspace for the authenticated user."""
    return await service.create_workspace(user.user_id, payload)


@router.patch("/{workspace_id}", response_model=WorkspaceOut)
async def update_workspace(
    workspace_id: WorkspaceId,
    payload: WorkspaceUpdate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> WorkspaceOut:
    """Update a workspace owned by the authenticated user."""
    return await service.update_workspace(
        user.user_id,
        workspace_id,
        payload,
    )


@router.get(
    "/{workspace_id}/stats",
    response_model=DashboardStatsOut,
)
async def get_dashboard_stats(
    workspace_id: WorkspaceId,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> DashboardStatsOut:
    """Get dashboard statistics for an owned workspace."""
    return await service.get_dashboard_stats(
        user.user_id,
        workspace_id,
    )


@router.get(
    "/{workspace_id}/activity",
    response_model=list[ActivityLogOut],
)
async def list_workspace_activity(
    workspace_id: WorkspaceId,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    workspaces: Annotated[WorkspaceService, Depends(get_workspace_service)],
    activity: Annotated[ActivityService, Depends(get_activity_service)],
    category: str | None = Query(default=None, max_length=32),
    limit: int = Query(default=40, ge=1, le=100),
) -> list[ActivityLogOut]:
    """List chronological workspace activity logs."""
    await workspaces.require_workspace(user.user_id, workspace_id)
    return await activity.list_activity(
        user_id=user.user_id,
        workspace_id=workspace_id,
        category=category,
        limit=limit,
    )
