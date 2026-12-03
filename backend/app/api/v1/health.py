
from __future__ import annotations

import asyncio
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.db.mongodb import mongo_manager
from app.db.qdrant import qdrant_manager
from app.models.schemas import HealthOut

router = APIRouter()

HEALTH_CHECK_TIMEOUT = 3.0


async def _check_dependency(
    check: Any,
) -> dict[str, Any]:
    """Run an infrastructure health check with a bounded timeout."""

    try:
        result = await asyncio.wait_for(
            check(),
            timeout=HEALTH_CHECK_TIMEOUT,
        )

        if not isinstance(result, dict):
            return {"connected": False, "error": "Invalid health response"}

        return result

    except TimeoutError:
        return {
            "connected": False,
            "error": "Health check timed out",
        }

    except Exception:
        return {
            "connected": False,
            "error": "Health check failed",
        }


@router.get("/health", response_model=HealthOut)
async def health_check(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthOut:
    mongo_status, qdrant_status = await asyncio.gather(
        _check_dependency(mongo_manager.ping),
        _check_dependency(qdrant_manager.ping),
    )

    is_ok = bool(
        mongo_status.get("connected")
        and qdrant_status.get("connected")
    )

    return HealthOut(
        status="ok" if is_ok else "degraded",
        app_name=settings.app_name,
        environment=settings.app_env,
        mongodb=mongo_status,
        qdrant=qdrant_status,
    )
