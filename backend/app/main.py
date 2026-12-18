
from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import api_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, request_id_ctx
from app.core.security import validate_auth_settings
from app.db.mongodb import mongo_manager
from app.db.qdrant import qdrant_manager
from app.services.ingestion_service import recover_stale_documents

logger = logging.getLogger(__name__)


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    settings = custom_settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        validate_auth_settings(settings)

        try:
            await mongo_manager.connect(settings)
            if mongo_manager.db is not None and settings.app_env != "test":
                await recover_stale_documents(mongo_manager.db)
            try:
                await qdrant_manager.connect(settings)
            except Exception:
                logger.warning(
                    "Qdrant unavailable at startup; continuing in degraded mode until Qdrant recovers.",
                    exc_info=True,
                )
            yield
        finally:
            await qdrant_manager.disconnect()
            await mongo_manager.disconnect()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="DocuMind AI-Powered Document Intelligence API",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-Id") or uuid.uuid4().hex[:12]
        token = request_id_ctx.set(req_id)

        try:
            logger.info(
                "Incoming request: %s %s [request_id=%s]",
                request.method,
                request.url.path,
                req_id,
            )

            response = await call_next(request)

            response.headers["X-Request-Id"] = req_id
            response.headers["X-Content-Type-Options"] = "nosniff"

            return response

        except Exception:
            logger.exception(
                "Unhandled exception for %s %s [request_id=%s]",
                request.method,
                request.url.path,
                req_id,
            )

            return JSONResponse(
                status_code=500,
                content={"detail": "Internal server error."},
            )

        finally:
            request_id_ctx.reset(token)

    app.include_router(api_router, prefix=settings.api_v1_prefix)

    return app


app = create_app()
