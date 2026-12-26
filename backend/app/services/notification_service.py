from sqlalchemy.orm import Session

from app.models.notification import Notification


def create_notification(
    db: Session,
    title: str,
    message: str,
    notification_type: str = "info",
    prediction_id: int | None = None
) -> Notification:
    """
    Create one notification shared with all eligible users.
    """

    notification = Notification(
        title=title,
        message=message,
        notification_type=notification_type,
        prediction_id=prediction_id
    )

    db.add(notification)
    db.flush()

    return notification
