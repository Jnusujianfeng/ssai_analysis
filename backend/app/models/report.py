"""Report definition and export record models."""
from datetime import datetime
from sqlalchemy import String, Integer, DateTime, Text, BigInteger, Enum as SAEnum, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, comment="Report name")
    config: Mapped[dict] = mapped_column(JSON, nullable=False, comment="metrics, dimensions, filters, time_range")
    template: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="Template identifier")
    schedule: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="Cron schedule expression")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, comment="Creation time")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment="Last update time"
    )


class ExportRecord(Base):
    __tablename__ = "export_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    report_id: Mapped[int] = mapped_column(Integer, nullable=False, comment="FK to reports.id")
    format: Mapped[str] = mapped_column(
        SAEnum("pdf", "excel", "csv", name="export_format"), nullable=False, comment="Export format"
    )
    file_path: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="Exported file path")
    file_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True, comment="File size in bytes")
    status: Mapped[str] = mapped_column(
        SAEnum("pending", "processing", "completed", "failed", name="export_status"),
        default="pending",
        comment="Export status",
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True, comment="Failure reason")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, comment="Creation time")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="Completion time")
