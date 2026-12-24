"""FastAPI application entry point."""

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import Settings, get_settings
from app.core.redis_client import create_redis_client
from app.db.database import Database
from app.db.repository import SqlStore


def create_app(
    settings: Settings | None = None,
    database: Database | None = None,
    redis_client: Any | None = None,
) -> FastAPI:
    configured = settings or get_settings()
    logging.basicConfig(
        level=getattr(logging, configured.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logging.getLogger("app").setLevel(getattr(logging, configured.log_level.upper(), logging.INFO))
    app_database = database or Database(configured.database_url)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.database = app_database
        application.state.redis = redis_client or create_redis_client(configured.redis_url)
        application.state.store = SqlStore(app_database.session_factory)
        try:
            yield
        finally:
            redis_connection = application.state.redis
            close = getattr(redis_connection, "aclose", None)
            if close is not None:
                await close()
            app_database.dispose()

    application = FastAPI(
        title="Autonomous RCA API",
        description=(
            "Alert intake and investigation tracking API. Investigated systems are accessed only "
            "through separately controlled read-only connectors."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.settings = configured
    application.add_middleware(
        CORSMiddleware,
        allow_origins=configured.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Authorization"],
    )
    application.include_router(router)

    @application.get("/health/live", tags=["health"])
    def live() -> dict[str, str]:
        return {"status": "live"}

    @application.get("/health/ready", tags=["health"])
    async def ready() -> dict[str, str]:
        database_status = "ok"
        redis_status = "ok"
        try:
            await asyncio.to_thread(application.state.database.check)
        except Exception:
            database_status = "unavailable"
        try:
            await application.state.redis.ping()
        except Exception:
            redis_status = "unavailable"

        if database_status != "ok" or redis_status != "ok":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "status": "not_ready",
                    "database": database_status,
                    "redis": redis_status,
                },
            )
        return {"status": "ready", "database": database_status, "redis": redis_status}

    return application


app = create_app()
