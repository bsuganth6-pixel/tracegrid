"""Shared FastAPI dependencies."""

from fastapi import Depends

from app.database import get_db  # re-exported for route modules
from app.schemas.common import PaginationParams

__all__ = ["get_db", "pagination_params"]


def pagination_params(
    page: int = 1,
    page_size: int = 20,
    sort: str = "-created_at",
) -> PaginationParams:
    return PaginationParams(page=page, page_size=page_size, sort=sort)


PaginationDep = Depends(pagination_params)
