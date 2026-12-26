from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, require_role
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
    model_config = ConfigDict(extra="forbid")

    kind: Literal["ip", "user"]
    value: str = Field(min_length=1, max_length=255)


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

    pseudonymizer = get_pseudonymizer(db)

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
