"""Health and readiness endpoints (real dependency checks, no fake success)."""

import asyncio

import structlog
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import __version__
from app.config import settings
from app.database import engine

log = structlog.get_logger(__name__)

router = APIRouter(tags=["health"])

CHECK_TIMEOUT_SECONDS = 2.0


async def _check_database() -> str:
    try:
        async def _ping() -> None:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))

        await asyncio.wait_for(_ping(), timeout=CHECK_TIMEOUT_SECONDS)
        return "healthy"
    except Exception as exc:  # noqa: BLE001 - reported, not hidden
        log.warning("database_health_check_failed", error=str(exc))
        return "unhealthy"


async def _payload() -> dict:
    db_status = await _check_database()
    return {
        "status": "healthy" if db_status == "healthy" else "degraded",
        "version": __version__,
        "environment": settings.ENVIRONMENT,
        "checks": {"database": db_status},
    }


@router.get("/health")
async def health() -> dict:
    """Liveness + dependency status. 200 even when degraded (detail in body)."""
    return await _payload()


@router.get("/ready")
async def ready() -> JSONResponse:
    """Readiness: 200 only when required dependencies are healthy."""
    payload = await _payload()
    status_code = 200 if payload["status"] == "healthy" else 503
    return JSONResponse(status_code=status_code, content=payload)
