from typing import Literal
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


DatasetType = Literal[
    "traffic_logs", "iot_logs", "system_logs", "authorization_logs"
]


class SensorCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        min_length=2,
        max_length=150
    )

    factory_id: int = Field(
        gt=0
    )

    # What the connection sends; network traffic by default.
    data_type: DatasetType = "traffic_logs"


class SensorRegistrationResponse(BaseModel):
    id: int
    name: str
    factory_id: int
    is_active: bool
    created_at: datetime | None = None
    data_type: str = "traffic_logs"
    token_hint: str | None = None

    # Original token is returned only during registration.
    sensor_token: str

    model_config = ConfigDict(from_attributes=True)

import math
from datetime import datetime
from ipaddress import ip_address

from pydantic import BaseModel, Field, field_validator


class SensorNetworkEventCreate(BaseModel):
    source_ip: str
    destination_ip: str

    protocol: str = Field(min_length=1, max_length=20)

    source_port: int | None = Field(default=None, ge=0, le=65535)
    destination_port: int | None = Field(default=None, ge=0, le=65535)

    packet_count: int | None = Field(default=None, ge=0)
    bytes_transferred: int | None = Field(default=None, ge=0)
    duration: float | None = Field(default=None, ge=0)

    event_time: datetime | None = None

    @field_validator("source_ip", "destination_ip")
    @classmethod
    def validate_ip(cls, value):
        try:
            ip_address(value)
        except ValueError:
            raise ValueError("Invalid IP address")
        return value

    @field_validator("protocol")
    @classmethod
    def normalize_protocol(cls, value):
        value = value.strip().upper()

        if not value:
            raise ValueError("Protocol cannot be empty")

        return value

    @field_validator("duration")
    @classmethod
    def validate_duration(cls, value):
        if value is not None and not math.isfinite(value):
            raise ValueError("Duration must be a finite number")

        return value

class SensorListResponse(BaseModel):
    id: int
    name: str
    factory_id: int
    is_active: bool
    last_seen: datetime | None = None
    created_at: datetime | None = None
    status: Literal["Online", "Offline", "Inactive"]
    data_type: str = "traffic_logs"
    token_hint: str | None = None
    records_received: int = 0

class SensorStatusUpdate(BaseModel):
    is_active: bool


class SensorDashboardSummaryResponse(BaseModel):
    total_sensors: int
    online_sensors: int
    offline_sensors: int
    inactive_sensors: int


class FactorySensorDashboardResponse(BaseModel):
    factory_id: int
    factory_name: str
    factory_location: str | None = None
    company_id: int
    factory_is_active: bool

    total_sensors: int
    online_sensors: int
    offline_sensors: int
    inactive_sensors: int

class FactorySensorDetailItem(BaseModel):
    id: int
    name: str
    factory_id: int
    is_active: bool
    last_seen: datetime | None = None
    created_at: datetime | None = None
    status: Literal["Online", "Offline", "Inactive"]


class FactoryNetworkEventItem(BaseModel):
    id: int
    source_ip: str
    destination_ip: str
    protocol: str
    source_port: int | None = None
    destination_port: int | None = None
    packet_count: int | None = None
    bytes_transferred: int | None = None
    duration: float | None = None
    event_time: datetime | None = None
    created_at: datetime | None = None


class FactorySensorDashboardDetailResponse(BaseModel):
    factory_id: int
    factory_name: str
    factory_location: str | None = None
    company_id: int
    factory_is_active: bool

    total_sensors: int
    online_sensors: int
    offline_sensors: int
    inactive_sensors: int

    sensors: list[FactorySensorDetailItem]
    recent_events: list[FactoryNetworkEventItem]