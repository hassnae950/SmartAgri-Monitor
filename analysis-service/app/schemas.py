"""Schemas Pydantic de l'Analysis Service."""

from enum import Enum

from pydantic import BaseModel, ConfigDict, model_validator


class SensorType(str, Enum):
    TEMPERATURE = "TEMPERATURE"
    AIR_HUMIDITY = "AIR_HUMIDITY"
    SOIL_MOISTURE = "SOIL_MOISTURE"


class Severity(str, Enum):
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class ThresholdCreate(BaseModel):
    sensor_type: SensorType
    min_value: float
    max_value: float
    severity: Severity
    plot_id: int | None = None  # None = seuil global (toutes les parcelles)

    @model_validator(mode="after")
    def check_range(self):
        if self.min_value >= self.max_value:
            raise ValueError("min_value doit etre inferieur a max_value")
        return self


class ThresholdUpdate(BaseModel):
    min_value: float | None = None
    max_value: float | None = None
    severity: Severity | None = None


class ThresholdOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sensor_type: SensorType
    min_value: float
    max_value: float
    severity: Severity
    plot_id: int | None