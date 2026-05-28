"""Log entry model -- unified storage for ingested logs."""
from datetime import datetime
from sqlalchemy import String, Integer, DateTime, Text, BigInteger, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class LogEntry(Base):
    __tablename__ = "log_entries"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True, comment="FK to data_sources.id")
    log_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True, comment="Log type identifier")
    raw_data: Mapped[str] = mapped_column(Text, nullable=False, comment="Original raw log text")
    parsed_data: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="Structured parsed data")
    log_time: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True, comment="Original log timestamp")
    ingested_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, comment="Ingestion timestamp")
    batch_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True, comment="Ingestion batch tracking ID")
