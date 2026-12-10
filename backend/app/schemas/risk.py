from datetime import date, datetime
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


class DailyDetections(BaseModel):
    date: date
    attacks: int
    suspicious: int


class FactoryComparison(BaseModel):
    factory_id: int
    factory_name: str
    company_id: int
    risk_score: float
    risk_level: RiskLevel
    # Analysed predictions in the period, and the share flagged.
    predictions: int
    detection_rate: float | None
    attacks: int
    suspicious: int
    # Same counts for the period of equal length just before.
    previous_attacks: int
    previous_suspicious: int
    open_alerts: int
    closed_alerts: int
    false_positives: int
    false_positive_rate: float | None
    mean_hours_to_close: float | None
    trend: list[DailyDetections]


class FactoryComparisonResponse(BaseModel):
    generated_at: datetime
    days: int
    period_start: datetime
    previous_period_start: datetime
    factories: list[FactoryComparison]
