"""Bounded pagination for list endpoints.

Every list that can grow without limit (sensor events, predictions,
notifications, datasets) is paged, so one request can never load an
entire table. The total number of matching rows is returned in the
``X-Total-Count`` response header.
"""

from dataclasses import dataclass

from fastapi import Query, Response
from sqlalchemy.orm import Query as SAQuery

DEFAULT_PAGE_SIZE = 500
MAX_PAGE_SIZE = 1000
TOTAL_COUNT_HEADER = "X-Total-Count"


@dataclass(frozen=True)
class Pagination:
    limit: int
    offset: int


def pagination_params(
    limit: int = Query(
        default=DEFAULT_PAGE_SIZE,
        ge=1,
        le=MAX_PAGE_SIZE,
        description="Maximum number of items to return.",
    ),
    offset: int = Query(
        default=0,
        ge=0,
        description="Number of items to skip.",
    ),
) -> Pagination:
    return Pagination(limit=limit, offset=offset)


def paginate(query: SAQuery, pagination: Pagination, response: Response):
    """Return one page of an ordered query and set X-Total-Count."""

    # Counting does not need the ORDER BY of the page query.
    total = query.order_by(None).count()
    response.headers[TOTAL_COUNT_HEADER] = str(total)

    return query.offset(pagination.offset).limit(pagination.limit).all()
