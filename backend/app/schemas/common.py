"""Shared API schemas: pagination and RFC 7807 problem details."""

from typing import Generic, List, Optional, TypeVar

from pydantic import BaseModel, Field

from app.config import settings

T = TypeVar("T")


class PaginationParams(BaseModel):
    """page/page_size query params (defaults from settings)."""

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=settings.DEFAULT_PAGE_SIZE, ge=1, le=settings.MAX_PAGE_SIZE)
    sort: Optional[str] = Field(default="-created_at", description="Prefix '-' for descending")

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    def limit_offset(self) -> tuple[int, int]:
        return self.page_size, self.offset


class PaginationMeta(BaseModel):
    page: int
    page_size: int
    total_pages: int
    total_items: int
    has_next: bool
    has_prev: bool


class PaginatedResponse(BaseModel, Generic[T]):
    data: List[T]
    meta: PaginationMeta

    @classmethod
    def create(cls, items: List[T], total: int, params: PaginationParams) -> "PaginatedResponse[T]":
        total_pages = (total + params.page_size - 1) // params.page_size if total else 0
        return cls(
            data=items,
            meta=PaginationMeta(
                page=params.page,
                page_size=params.page_size,
                total_pages=total_pages,
                total_items=total,
                has_next=params.page < total_pages,
                has_prev=params.page > 1,
            ),
        )


class FieldError(BaseModel):
    field: str
    code: str
    message: str


class ProblemDetail(BaseModel):
    """RFC 7807 problem response."""

    type: str
    title: str
    status: int
    detail: str
    instance: str
    errors: Optional[List[FieldError]] = None
    request_id: Optional[str] = None
