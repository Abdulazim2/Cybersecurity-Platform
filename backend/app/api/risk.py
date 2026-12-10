from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, is_super_admin, require_role
from app.models.user import User
from app.schemas.risk import RiskOverviewResponse
from app.services.risk_service import (
    DEFAULT_WINDOW_HOURS,
    MAX_WINDOW_HOURS,
    get_risk_overview,
)


router = APIRouter(prefix="/risk", tags=["Risk"])


@router.get("/overview", response_model=RiskOverviewResponse)
def read_risk_overview(
    window_hours: int = Query(
        default=DEFAULT_WINDOW_HOURS,
        ge=1,
        le=MAX_WINDOW_HOURS,
        description="Only detections from the last N hours count.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("Admin", "Security Analyst")),
):
    """Risk score for every active factory and for the company.

    Super Admin sees every company; other users see their own.
    """

    company_id = (
        None if is_super_admin(current_user, db) else current_user.company_id
    )

    return get_risk_overview(
        db=db, company_id=company_id, window_hours=window_hours
    )
