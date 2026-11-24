"""Schemas Pydantic de l'Analysis Service."""

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SensorType(str, Enum):
    TEMPERATURE = "TEMPERATURE"
    AIR_HUMIDITY = "AIR_HUMIDITY"
    SOIL_MOISTURE = "SOIL_MOISTURE"


class Severity(str, Enum):
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class ThresholdCreate(BaseModel):
    sensor_type: SensorType
    # allow_inf_nan=False : un seuil NaN rendrait TOUTES les mesures anormales
    # (les comparaisons avec NaN sont toujours fausses)
    min_value: float = Field(allow_inf_nan=False)
    max_value: float = Field(allow_inf_nan=False)
    severity: Severity
    plot_id: int | None = None  # None = seuil global (toutes les parcelles)

    @model_validator(mode="after")
    def check_range(self):
        if self.min_value >= self.max_value:
            raise ValueError("min_value doit etre inferieur a max_value")
        return self


class ThresholdUpdate(BaseModel):
    min_value: float | None = Field(default=None, allow_inf_nan=False)
    max_value: float | None = Field(default=None, allow_inf_nan=False)
    severity: Severity | None = None


class ThresholdOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sensor_type: SensorType
    min_value: float
    max_value: float
    severity: Severity
    plot_id: int | None