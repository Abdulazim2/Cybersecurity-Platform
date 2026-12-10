from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, is_super_admin, require_role
from app.models.company import Company
from app.models.user import User
from app.services.pseudonymization import (
    IDENTIFIER_FIELDS,
    get_pseudonymizer,
)
from app.core import config


router = APIRouter(prefix="/privacy", tags=["Privacy"])


class PrivacyStatus(BaseModel):
    pseudonymization_enabled: bool
    # dataset type -> fields replaced by tokens
    pseudonymized_fields: dict[str, list[str]]


class PseudonymLookup(BaseModel):
    kind: Literal["ip", "user"]
    value: str = Field(min_length=1, max_length=255)
    # Super Admin only: the company whose tokens to compute.
    company_id: int | None = Field(default=None, gt=0)


class PseudonymLookupResult(BaseModel):
    token: str


@router.get("/status", response_model=PrivacyStatus)
def privacy_status(
    current_user: User = Depends(require_role("Admin", "Security Analyst")),
):
    return {
        "pseudonymization_enabled": config.PSEUDONYMIZATION_KEY is not None,
        "pseudonymized_fields": {
            dataset_type: sorted(fields)
            for dataset_type, fields in IDENTIFIER_FIELDS.items()
        },
    }


@router.post("/pseudonym", response_model=PseudonymLookupResult)
def lookup_pseudonym(
    lookup: PseudonymLookup,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("Admin")),
):
    """Token of a known real value, to search the stored data for it.

    One-way: it never turns a token back into the real value. Admins only.
    """

    company_id = current_user.company_id

    if is_super_admin(current_user, db):
        if lookup.company_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="company_id is required for Super Admin",
            )

        if db.get(Company, lookup.company_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Company not found",
            )

        company_id = lookup.company_id

    pseudonymizer = get_pseudonymizer(company_id)

    if pseudonymizer is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Pseudonymization is not enabled",
        )

    try:
        token = pseudonymizer.token(lookup.kind, lookup.value)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Value is not a valid IP address",
        )

    return {"token": token}
