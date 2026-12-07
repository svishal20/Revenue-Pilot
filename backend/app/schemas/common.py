"""
Shared pagination primitives used by every list endpoint in the API.

Every list endpoint returns the same envelope shape:
    {"items": [...], "meta": {"page", "page_size", "total_items", "total_pages"}}
so frontend list views can share one pagination component regardless
of resource type.
"""
import math
from typing import Generic, TypeVar

from fastapi import Query
from pydantic import BaseModel, ConfigDict

T = TypeVar("T")

MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 20


class PaginationParams(BaseModel):
    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def pagination_params(
    page: int = Query(1, ge=1, description="1-indexed page number"),
    page_size: int = Query(
        DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE, description=f"Items per page (max {MAX_PAGE_SIZE})"
    ),
) -> PaginationParams:
    return PaginationParams(page=page, page_size=page_size)


class PageMeta(BaseModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int


class Page(BaseModel, Generic[T]):
    model_config = ConfigDict(from_attributes=True)

    items: list[T]
    meta: PageMeta


def build_page_meta(total_items: int, pagination: PaginationParams) -> PageMeta:
    total_pages = math.ceil(total_items / pagination.page_size) if total_items > 0 else 0
    return PageMeta(
        page=pagination.page,
        page_size=pagination.page_size,
        total_items=total_items,
        total_pages=total_pages,
    )
