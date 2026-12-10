from datetime import datetime
from typing import Literal

from pydantic import BaseModel


RiskLevel = Literal["low", "medium", "high", "critical"]


class FactoryRisk(BaseModel):
    factory_id: int
    factory_name: str
    company_id: int
    score: float
    level: RiskLevel
    attacks: int
    suspicious: int
    last_detection_at: datetime | None
    # Highest faded event risk per data type (traffic_logs, iot_logs, ...).
    by_data_type: dict[str, float]


class CompanyRisk(BaseModel):
    score: float
    level: RiskLevel
    factories: int
    factories_at_risk: int
    attacks: int
    suspicious: int


class RiskOverviewResponse(BaseModel):
    generated_at: datetime
    window_hours: int
    half_life_hours: float
    company: CompanyRisk
    factories: list[FactoryRisk]
