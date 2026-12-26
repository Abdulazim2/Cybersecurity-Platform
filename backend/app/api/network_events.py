from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session, joinedload
from sqlalchemy.exc import SQLAlchemyError

from app.core.dependencies import get_db, require_role
from app.core.pagination import Pagination, paginate, pagination_params
from app.models.user import User
from app.models.factory import Factory
from app.models.network_event import NetworkEvent
from app.schemas.network_event import (
    NetworkEventCreate,
    NetworkEventResponse
)

router = APIRouter(
    prefix="/network-events",
    tags=["Network Events"]
)


def get_target_factory(
    factory_id: int,
    db: Session
):
    query = db.query(Factory).filter(
        Factory.id == factory_id,
        Factory.is_active.is_(True)
    )

    factory = query.first()

    if not factory:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Factory not found"
        )

    return factory


@router.post(
    "/",
    response_model=NetworkEventResponse,
    status_code=status.HTTP_201_CREATED
)
def create_network_event(
    event_data: NetworkEventCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("Admin", "Security Analyst")
    )
):
    # Verify that the factory exists and is active.
    factory = get_target_factory(
        factory_id=event_data.factory_id,
        db=db
    )

    new_event = NetworkEvent(**event_data.model_dump())

    try:
        db.add(new_event)
        db.commit()
        db.refresh(new_event)

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save network event"
        )

    return new_event


@router.get(
    "/",
    response_model=list[NetworkEventResponse]
)
def get_network_events(
    response: Response,
    pagination: Pagination = Depends(pagination_params),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("Admin", "Security Analyst")
    )
):
    query = db.query(NetworkEvent).options(
        joinedload(NetworkEvent.factory)
    )

    # Newest first; the id breaks ties so pages never overlap.
    query = query.order_by(
        NetworkEvent.created_at.desc(),
        NetworkEvent.id.desc()
    )

    return paginate(query, pagination, response)
