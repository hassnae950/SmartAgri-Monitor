"""Table alerts (creee par database/init/04-alert-schema.sql)."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Float, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plot_id: Mapped[int] = mapped_column(Integer)
    sensor_id: Mapped[int] = mapped_column(Integer)
    threshold_id: Mapped[int] = mapped_column(Integer)
    measurement_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    measurement_value: Mapped[float] = mapped_column(Float)
    severity: Mapped[str] = mapped_column(String(10))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="OPEN")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )