"""Data source models."""
from datetime import datetime
from sqlalchemy import String, Integer, DateTime, Text, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class DataSource(Base):
    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, comment="Data source name")
    source_type: Mapped[str] = mapped_column(
        SAEnum("mysql", "file", name="source_type"), nullable=False, comment="Source type"
    )
    config: Mapped[str] = mapped_column(Text, nullable=False, comment="JSON connection config")
    status: Mapped[str] = mapped_column(
        SAEnum("active", "inactive", "error", name="source_status"),
        default="active",
        comment="Current status",
    )
    last_sync_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, comment="Last successful sync time"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, comment="Creation time"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment="Last update time"
    )
