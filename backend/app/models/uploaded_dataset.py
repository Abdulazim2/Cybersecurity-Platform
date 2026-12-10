from sqlalchemy import Boolean, Column, Integer, String, ForeignKey, DateTime, JSON
from sqlalchemy.sql import false, func

from app.database.connection import Base


class UploadedDataset(Base):
    __tablename__ = "uploaded_datasets"

    id = Column(Integer, primary_key=True, index=True)

    company_id = Column(
        Integer,
        ForeignKey("companies.id"),
        nullable=False,
        index=True
    )

    factory_id = Column(
        Integer,
        ForeignKey("factories.id"),
        nullable=False,
        index=True
    )

    # The uploading user; empty for live data sent by a connection.
    uploaded_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True
    )

    dataset_type = Column(String(50), nullable=False, index=True)

    filename = Column(String(255), nullable=False)

    records_count = Column(Integer, nullable=False)

    columns = Column(JSON, nullable=False)

    records = Column(JSON, nullable=False)

    # "upload" for files, "live" for batches sent by a factory connection.
    source = Column(
        String(10), nullable=False, default="upload", server_default="upload"
    )

    # Live datasets: the connection that sent them, and the UTC hour they
    # collect (batches of one connection are grouped per hour).
    sensor_id = Column(
        Integer, ForeignKey("factory_sensors.id"), nullable=True, index=True
    )
    live_window_start = Column(DateTime(timezone=True), nullable=True)

    # True when identifiers were replaced by keyed tokens at upload.
    pseudonymized = Column(
        Boolean, nullable=False, default=False, server_default=false()
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )