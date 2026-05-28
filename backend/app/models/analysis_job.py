"""Analysis job model."""
from datetime import datetime
from sqlalchemy import String, Integer, DateTime, Text, Enum as SAEnum, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AnalysisJob(Base):
    __tablename__ = "analysis_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, comment="Job name")
    metrics: Mapped[dict] = mapped_column(JSON, nullable=False, comment="Selected metric names")
    dimensions: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="Grouping dimension names")
    filters: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="Filter conditions")
    status: Mapped[str] = mapped_column(
        SAEnum("pending", "running", "completed", "failed", name="job_status"),
        default="pending",
        comment="Execution status",
    )
    result_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="Aggregated result summary")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True, comment="Failure reason")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, comment="Creation time")
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="Execution start time")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="Completion time")
