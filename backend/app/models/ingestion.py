"""Ingestion tracking models -- batches, sync tracker, parse errors."""
from datetime import datetime
from sqlalchemy import String, Integer, DateTime, Text, BigInteger, Enum as SAEnum, Float
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class IngestionBatch(Base):
    """Track a single ingestion run (batch)."""
    __tablename__ = "ingestion_batches"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, comment="Batch UUID")
    source_id: Mapped[int] = mapped_column(Integer, nullable=False, comment="FK to data_sources.id")
    batch_type: Mapped[str] = mapped_column(
        SAEnum("mysql_pull", "file_import", "manual_upload", name="batch_type"),
        nullable=False,
        comment="Batch type",
    )
    status: Mapped[str] = mapped_column(
        SAEnum("running", "completed", "failed", "partial", name="batch_status"),
        default="running",
        comment="Batch status",
    )
    total_rows: Mapped[int] = mapped_column(Integer, default=0, comment="Total rows processed")
    success_rows: Mapped[int] = mapped_column(Integer, default=0, comment="Successfully ingested rows")
    error_rows: Mapped[int] = mapped_column(Integer, default=0, comment="Rows with errors")
    parse_error_rows: Mapped[int] = mapped_column(Integer, default=0, comment="Rows with parse errors")
    file_path: Mapped[str | None] = mapped_column(String(512), nullable=True, comment="File path (file sources)")
    query_summary: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="SQL summary (MySQL sources)")
    incremental_from: Mapped[str | None] = mapped_column(String(128), nullable=True, comment="Incremental sync start")
    incremental_to: Mapped[str | None] = mapped_column(String(128), nullable=True, comment="Incremental sync end")
    duration_sec: Mapped[float | None] = mapped_column(Float, nullable=True, comment="Execution duration (sec)")
    throughput_rps: Mapped[float | None] = mapped_column(Float, nullable=True, comment="Throughput (rows/sec)")
    error_rate: Mapped[float | None] = mapped_column(Float, nullable=True, comment="Error rate")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True, comment="Failure error message")
    worker_hostname: Mapped[str | None] = mapped_column(String(128), nullable=True, comment="Worker hostname")
    retry_count: Mapped[int] = mapped_column(Integer, default=0, comment="Retry count")
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="Start time")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="Completion time")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, comment="Creation time")


class ParseError(Base):
    """Record of individual parse failures."""
    __tablename__ = "parse_errors"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_id: Mapped[int] = mapped_column(Integer, nullable=False, comment="FK to data_sources.id")
    batch_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True, comment="Batch UUID")
    file_name: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="Source file name")
    line_number: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="Line number in source")
    raw_data: Mapped[str] = mapped_column(Text, nullable=False, comment="Failing raw data")
    error_type: Mapped[str] = mapped_column(
        String(64), nullable=False, comment="Error type: parse_error/validation_error/type_error"
    )
    error_message: Mapped[str] = mapped_column(Text, nullable=False, comment="Error details")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, comment="Creation time")


class IngestionSyncTracker(Base):
    """Track incremental sync progress per data source."""
    __tablename__ = "ingestion_sync_tracker"

    source_id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="FK to data_sources.id")
    incremental_key: Mapped[str] = mapped_column(String(64), nullable=False, comment="Incremental key field name")
    last_sync_value: Mapped[str | None] = mapped_column(String(128), nullable=True, comment="Last synced value")
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="Last sync time")
    sync_count: Mapped[int] = mapped_column(Integer, default=0, comment="Cumulative synced row count")
    version: Mapped[int] = mapped_column(Integer, default=1, comment="Optimistic lock version")


class FileIngestionTracker(Base):
    """Track file ingestion status."""
    __tablename__ = "file_ingestion_tracker"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_id: Mapped[int] = mapped_column(Integer, nullable=False, comment="FK to data_sources.id")
    file_path: Mapped[str] = mapped_column(String(512), nullable=False, comment="File absolute path")
    file_name: Mapped[str] = mapped_column(String(256), nullable=False, comment="File name")
    file_size: Mapped[int] = mapped_column(Integer, nullable=False, comment="File size (bytes)")
    file_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True, comment="SHA256 hash")
    format: Mapped[str] = mapped_column(String(32), nullable=False, comment="Detected format")
    status: Mapped[str] = mapped_column(
        SAEnum("pending", "processing", "completed", "failed", name="file_status"),
        default="pending",
        comment="Ingestion status",
    )
    total_rows: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="Total rows")
    success_rows: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="Success rows")
    error_rows: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="Error rows")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True, comment="Error details")
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="Start time")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="Completion time")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, comment="Creation time")
