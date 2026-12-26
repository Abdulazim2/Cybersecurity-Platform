from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, get_current_user
from app.core.pagination import Pagination, paginate, pagination_params
from app.models.factory import Factory
from app.models.prediction import Prediction
from app.models.user import User
from app.models.notification import Notification, NotificationRead
from app.schemas.notification import NotificationResponse

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def get_visible_notifications_query(db, current_user):
    query = db.query(Notification)

    # Every user can only see notifications created
    # on or after their account creation date.
    query = query.filter(
        Notification.created_at >= current_user.created_at
    )

    return query


def message_with_factory_name(message, factory_id, factory_name):
    """Older messages were stored with the factory's number, not its name."""
    if factory_name is None:
        return message

    return message.replace(
        f"at factory ID {factory_id}.", f"at {factory_name}.", 1
    )


def read_notification_ids_query(db, current_user):
    """IDs of notifications the current user has marked as read."""
    return db.query(NotificationRead.notification_id).filter(
        NotificationRead.user_id == current_user.id,
        NotificationRead.is_read.is_(True)
    )


@router.get("/", response_model=list[NotificationResponse])
def get_notifications(
    response: Response,
    pagination: Pagination = Depends(pagination_params),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = get_visible_notifications_query(
        db, current_user
    ).outerjoin(
        Prediction, Prediction.id == Notification.prediction_id
    ).outerjoin(
        Factory, Factory.id == Prediction.factory_id
    ).add_columns(
        Factory.id, Factory.name
    ).order_by(
        Notification.created_at.desc(),
        Notification.id.desc()
    )

    results = paginate(query, pagination, response)

    # One query for the read state of the whole page (no N+1).
    page_ids = [notification.id for notification, _, _ in results]
    read_ids = set()

    if page_ids:
        read_ids = {
            row.notification_id
            for row in read_notification_ids_query(db, current_user).filter(
                NotificationRead.notification_id.in_(page_ids)
            )
        }

    items = []

    for notification, factory_id, factory_name in results:
        item = NotificationResponse(
            id=notification.id,
            prediction_id=notification.prediction_id,
            factory_id=factory_id,
            factory_name=factory_name,
            title=notification.title,
            message=message_with_factory_name(
                notification.message, factory_id, factory_name
            ),
            notification_type=notification.notification_type,
            is_read=notification.id in read_ids,
            created_at=notification.created_at
        )

        items.append(item)

    return items


@router.get("/unread-count")
def get_unread_count(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Counted in the database in one query.
    unread_count = get_visible_notifications_query(
        db, current_user
    ).filter(
        ~Notification.id.in_(
            read_notification_ids_query(db, current_user).scalar_subquery()
        )
    ).count()

    return {"unread_count": unread_count}


@router.patch("/{notification_id}/read")
def mark_notification_as_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    notification = get_visible_notifications_query(
        db, current_user
    ).filter(Notification.id == notification_id).first()

    if notification is None:
        raise HTTPException(
            status_code=404,
            detail="Notification not found"
        )

    read_record = db.query(NotificationRead).filter(
        NotificationRead.notification_id == notification.id,
        NotificationRead.user_id == current_user.id
    ).first()

    if read_record is None:
        read_record = NotificationRead(
            notification_id=notification.id,
            user_id=current_user.id,
            is_read=True,
            read_at=datetime.now(timezone.utc)
        )
        db.add(read_record)
    else:
        read_record.is_read = True
        read_record.read_at = datetime.now(timezone.utc)

    db.commit()

    return {
        "message": "Notification marked as read",
        "notification_id": notification.id,
        "is_read": True
    }