
from sqlalchemy import (
    BigInteger,
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    Boolean
)
from sqlalchemy.sql import func

from app.database.connection import Base
from app.models.factory import FactoryNameMixin


class FactorySensor(FactoryNameMixin, Base):
    __tablename__ = "factory_sensors"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    factory_id = Column(
        Integer,
        ForeignKey("factories.id"),
        nullable=False,
        index=True
    )

    name = Column(
        String(150),
        nullable=False
    )

    # The kind of data this connection sends (one of the dataset types).
    data_type = Column(
        String(50),
        nullable=False,
        default="traffic_logs",
        server_default="traffic_logs"
    )

    # Last characters of the token, so admins can tell tokens apart.
    token_hint = Column(
        String(8),
        nullable=True
    )

    # Records accepted from live batches, in total.
    records_received = Column(
        BigInteger,
        nullable=False,
        default=0,
        server_default="0"
    )

    token_hash = Column(
        String(64),
        nullable=False,
        unique=True
    )

    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true"
    )

    last_seen = Column(
        DateTime(timezone=True),
        nullable=True
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
