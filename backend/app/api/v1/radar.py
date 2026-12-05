from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_radar_service
from app.core.rate_limit import require_rate_limit
from app.core.security import CurrentUser, get_current_user
from app.models.schemas import RadarScanOut, RadarScanRequest, RadarSummaryOut
from app.services.radar_service import RadarService

router = APIRouter()


@router.post(
    "/scan",
    response_model=RadarScanOut,
    dependencies=[Depends(require_rate_limit("radar_scan", ai_endpoint=True))],
)
async def scan_knowledge_impact_radar(
    payload: RadarScanRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[RadarService, Depends(get_radar_service)],
) -> RadarScanOut:
    """Run a Knowledge Impact Radar scan across all indexed workspace documents."""
    return await service.scan_workspace(user.user_id, payload)


@router.get("/latest", response_model=RadarScanOut | None)
async def get_latest_radar_scan(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[RadarService, Depends(get_radar_service)],
    workspace_id: str = Query(..., min_length=1, max_length=64),
) -> RadarScanOut | None:
    """Return the most recent Knowledge Impact Radar scan for the workspace."""
    return await service.get_latest_scan(user.user_id, workspace_id)


@router.get("/history", response_model=list[RadarSummaryOut])
async def list_radar_history(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[RadarService, Depends(get_radar_service)],
    workspace_id: str = Query(..., min_length=1, max_length=64),
) -> list[RadarSummaryOut]:
    """List historical Knowledge Impact Radar scan summaries."""
    return await service.list_history(user.user_id, workspace_id)
