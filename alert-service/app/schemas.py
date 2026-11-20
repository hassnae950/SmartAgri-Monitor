"""Schemas Pydantic de l'Alert Service."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict


class Severity(str, Enum):
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class AlertStatus(str, Enum):
    OPEN = "OPEN"
    RESOLVED = "RESOLVED"


class AlertCreate(BaseModel):
    plot_id: int
    sensor_id: int
    threshold_id: int
    measurement_id: int
    measurement_value: float
    severity: Severity
    message: str


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plot_id: int
    sensor_id: int
    threshold_id: int
    measurement_id: int
    measurement_value: float
    severity: Severity
    message: str
    status: AlertStatus
    created_at: datetime
    resolved_at: datetime | None