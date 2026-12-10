from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, is_super_admin, require_role
from app.models.user import User
from app.schemas.risk import (
    FactoryComparisonResponse,
    RiskOverviewResponse,
)
from app.services.comparison_service import (
    DEFAULT_DAYS,
    MAX_DAYS,
    get_factory_comparison,
)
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


@router.get("/comparison", response_model=FactoryComparisonResponse)
def read_factory_comparison(
    days: int = Query(
        default=DEFAULT_DAYS,
        ge=1,
        le=MAX_DAYS,
        description="Length of the period; compared with the one before.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("Admin", "Security Analyst")),
):
    """Compare factories: risk, detections, trend and alert handling."""

    company_id = (
        None if is_super_admin(current_user, db) else current_user.company_id
    )

    return get_factory_comparison(db=db, company_id=company_id, days=days)
