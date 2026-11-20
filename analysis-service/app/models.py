"""Tables de analysis_db (creees par database/init/03-analysis-schema.sql)."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Float, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class Threshold(Base):
    __tablename__ = "thresholds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sensor_type: Mapped[str] = mapped_column(String(20))
    min_value: Mapped[float] = mapped_column(Float)
    max_value: Mapped[float] = mapped_column(Float)
    severity: Mapped[str] = mapped_column(String(10))
    plot_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class AnalysisState(Base):
    """Une seule ligne (id=1) : le 'signet' de l'analyse."""

    __tablename__ = "analysis_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_measurement_id: Mapped[int] = mapped_column(BigInteger, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )