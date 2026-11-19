"""Schemas Pydantic : le "contrat" de l'API (ce qu'on recoit et ce qu'on renvoie)."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class SensorType(str, Enum):
    TEMPERATURE = "TEMPERATURE"
    AIR_HUMIDITY = "AIR_HUMIDITY"
    SOIL_MOISTURE = "SOIL_MOISTURE"


# ---------------------------- Parcelles ----------------------------
class PlotCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    location: str | None = Field(default=None, max_length=200)
    crop_type: str | None = Field(default=None, max_length=100)


class PlotUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    location: str | None = Field(default=None, max_length=200)
    crop_type: str | None = Field(default=None, max_length=100)


class PlotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    location: str | None
    crop_type: str | None
    created_at: datetime


# ----------------------------- Capteurs -----------------------------
class SensorCreate(BaseModel):
    plot_id: int
    type: SensorType
    is_simulated: bool = True


class SensorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plot_id: int
    type: SensorType
    is_simulated: bool


# ----------------------------- Mesures ------------------------------
class MeasurementIn(BaseModel):
    sensor_id: int
    value: float = Field(allow_inf_nan=False)
    unit: str = Field(min_length=1, max_length=10)
    timestamp: datetime


class MeasurementOut(BaseModel):
    id: int
    sensor_id: int
    plot_id: int
    sensor_type: SensorType
    value: float
    unit: str
    timestamp: datetime


class SensorStats(BaseModel):
    sensor_id: int
    plot_id: int
    sensor_type: SensorType
    count: int
    min: float
    max: float
    avg: float