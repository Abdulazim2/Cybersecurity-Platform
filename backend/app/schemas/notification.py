from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NotificationResponse(BaseModel):
    id: int
    prediction_id: int | None

    # The factory of the prediction; None for general notifications.
    factory_id: int | None
    factory_name: str | None

    title: str
    message: str
    notification_type: str
    is_read: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
