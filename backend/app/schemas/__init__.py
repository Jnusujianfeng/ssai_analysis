"""Pydantic schemas for API request/response validation."""

from datetime import datetime
from typing import Any, Generic, Optional, TypeVar

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Generic response wrappers
# ---------------------------------------------------------------------------

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """Unified success response: { code: 0, message: "success", data: T }."""
    code: int = 0
    message: str = "success"
    data: T


class ApiErrorResponse(BaseModel):
    """Unified error response."""
    code: int
    message: str
    detail: Optional[dict] = None


class PaginatedData(BaseModel, Generic[T]):
    """Paginated list response data."""
    items: list[T]
    total: int
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=1000)
    total_pages: int = 0


class PaginatedResponse(BaseModel, Generic[T]):
    """Unified paginated response."""
    code: int = 0
    message: str = "success"
    data: PaginatedData[T]


# ---------------------------------------------------------------------------
# Data Source schemas
# ---------------------------------------------------------------------------

class DataSourceOut(BaseModel):
    id: int
    name: str
    source_type: str
    config: dict
    status: str
    last_sync_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class MySQLConfig(BaseModel):
    host: str
    port: int = 3306
    user: str
    password: str
    database: str
    query: str = "SELECT * FROM bid_requests WHERE $__CONDITIONS__"
    incremental_key: Optional[str] = "create_time"
    incremental_type: Optional[str] = "timestamp"
    initial_value: Optional[str] = "2026-01-01 00:00:00"
    batch_size: Optional[int] = 5000
    poll_interval_sec: Optional[int] = 300


class CreateMySQLSource(BaseModel):
    name: str
    config: MySQLConfig


class FileConfig(BaseModel):
    path: str
    file_pattern: str = "*.log"
    format: str = "csv"
    delimiter: Optional[str] = ","
    encoding: Optional[str] = "utf-8"
    auto_ingest: bool = False
    watch_subdirectories: bool = False


class CreateFileSource(BaseModel):
    name: str
    config: FileConfig


class SyncResult(BaseModel):
    job_id: str
    status: str = "running"


# ---------------------------------------------------------------------------
# Log Entry schemas
# ---------------------------------------------------------------------------

class LogEntryOut(BaseModel):
    id: int
    source_id: int
    log_type: str
    raw_data: str
    parsed_data: Optional[dict] = None
    log_time: datetime
    ingested_at: datetime
    batch_id: Optional[str] = None

    class Config:
        from_attributes = True


class LogStatsOut(BaseModel):
    total_logs: int
    by_source: list[dict] = []
    by_type: dict[str, int] = {}


# ---------------------------------------------------------------------------
# Analysis schemas
# ---------------------------------------------------------------------------

class AnalysisJobOut(BaseModel):
    id: int
    name: str
    metrics: dict
    dimensions: Optional[dict] = None
    filters: Optional[dict] = None
    status: str
    result_summary: Optional[dict] = None
    error_message: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class CreateAnalysisJob(BaseModel):
    name: str
    metrics: list[str]
    dimensions: Optional[list[str]] = None
    filters: Optional[dict] = None


class MetricOut(BaseModel):
    name: str
    label: str
    type: str = "count"


class DimensionOut(BaseModel):
    name: str
    label: str
    levels: Optional[list[str]] = None


class MetricsListOut(BaseModel):
    metrics: list[MetricOut]


class DimensionsListOut(BaseModel):
    dimensions: list[DimensionOut]


# ---------------------------------------------------------------------------
# Report schemas
# ---------------------------------------------------------------------------

class ReportOut(BaseModel):
    id: int
    name: str
    config: dict
    template: Optional[str] = None
    schedule: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class CreateReport(BaseModel):
    name: str
    config: dict
    template: Optional[str] = None
    schedule: Optional[str] = None


class UpdateReport(BaseModel):
    name: Optional[str] = None
    config: Optional[dict] = None
    template: Optional[str] = None
    schedule: Optional[str] = None


class TemplateOut(BaseModel):
    id: str
    name: str
    description: str = ""


class TemplatesListOut(BaseModel):
    templates: list[TemplateOut]


# ---------------------------------------------------------------------------
# Export schemas
# ---------------------------------------------------------------------------

class ExportOut(BaseModel):
    export_id: int
    status: str = "processing"


class ExportRecordOut(BaseModel):
    id: int
    report_id: int
    format: str
    file_path: Optional[str] = None
    file_size: Optional[int] = None
    status: str
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Dashboard schemas
# ---------------------------------------------------------------------------

class DashboardStatsOut(BaseModel):
    data_source_count: int = 0
    log_count: int = 0
    job_count: int = 0
    report_count: int = 0


class TrendPoint(BaseModel):
    date: str
    count: int


class DashboardOut(BaseModel):
    stats: DashboardStatsOut
    trend: list[TrendPoint] = []
