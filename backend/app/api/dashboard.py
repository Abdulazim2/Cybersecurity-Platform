from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import (
    get_db,
    require_role
)

from app.models.user import User
from app.services.dashboard_service import get_dashboard_statistics
from app.schemas.dashboard import DashboardResponse


router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"]
)


@router.get(
    "/statistics",
    response_model=DashboardResponse
)
def get_dashboard(
    hours: int | None = Query(
        default=None,
        ge=0,
        le=8760,
        description="Time range in hours. 0 or omitted means all time."
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("Admin", "Security Analyst")
    )
):
    statistics = get_dashboard_statistics(
        db=db,
        hours=hours
    )

    return statistics
