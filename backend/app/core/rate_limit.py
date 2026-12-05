from __future__ import annotations

import asyncio
import math
import time
from collections import defaultdict, deque
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from app.core.config import Settings, get_settings
from app.core.security import CurrentUser, get_current_user


class SlidingWindowRateLimiter:
    """In-memory per-user sliding-window rate limiter."""

    def __init__(self, window_seconds: int = 60) -> None:
        self.window_seconds = window_seconds
        self._events: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def check(self, *, bucket: str, subject: str, limit: int) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds

        async with self._lock:
            queue = self._events[(bucket, subject)]
            while queue and queue[0] <= cutoff:
                queue.popleft()

            if len(queue) >= limit:
                retry_after = max(1, math.ceil(queue[0] + self.window_seconds - now))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please wait before sending another request.",
                    headers={"Retry-After": str(retry_after)},
                )

            queue.append(now)

    def reset(self) -> None:
        self._events.clear()


rate_limiter = SlidingWindowRateLimiter(window_seconds=60)


def require_rate_limit(bucket: str, *, ai_endpoint: bool = False):
    """Return a FastAPI dependency enforcing per-user request limits."""

    async def _dependency(
        request: Request,
        user: Annotated[CurrentUser, Depends(get_current_user)],
        settings: Annotated[Settings, Depends(get_settings)],
    ) -> None:
        if not settings.rate_limit_enabled:
            return
        if settings.app_env == "test" and request.headers.get("X-Enforce-Rate-Limit") != "true":
            return

        limit = (
            settings.rate_limit_ai_per_minute
            if ai_endpoint
            else settings.rate_limit_requests_per_minute
        )
        await rate_limiter.check(bucket=bucket, subject=user.user_id, limit=limit)

    return _dependency
