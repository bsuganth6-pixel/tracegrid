"""API v1 router aggregation.

Resource routers (users, investigations, complaints, indicators, ...)
are added here as each vertical slice lands — see
docs/DEVELOPMENT_ROADMAP.md Phases 1-2. No placeholder/stub routes.
"""

from fastapi import APIRouter

from app.api.v1 import health

api_router = APIRouter()
api_router.include_router(health.router)
