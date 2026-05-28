"""Initial database schema for SSAI Analysis Platform.

Revision ID: 001
Revises:
Create Date: 2026-05-28
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # -- data_sources --
    op.create_table(
        "data_sources",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(128), nullable=False, comment="Data source name"),
        sa.Column(
            "source_type",
            sa.Enum("mysql", "file", name="source_type"),
            nullable=False,
            comment="Source type",
        ),
        sa.Column("config", sa.Text(), nullable=False, comment="JSON connection config"),
        sa.Column(
            "status",
            sa.Enum("active", "inactive", "error", name="source_status"),
            server_default="active",
            nullable=False,
            comment="Current status",
        ),
        sa.Column("last_sync_at", sa.DateTime(), nullable=True, comment="Last successful sync time"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="Creation time"),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False, comment="Last update time"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
        comment="Data source configuration",
    )
    op.create_index("idx_status", "data_sources", ["status"])
    op.create_index("idx_type", "data_sources", ["source_type"])

    # -- log_entries (partitioned by month) --
    op.create_table(
        "log_entries",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False, comment="FK to data_sources.id"),
        sa.Column("log_type", sa.String(64), nullable=False, comment="Log type identifier"),
        sa.Column("raw_data", sa.Text(), nullable=False, comment="Original raw log text"),
        sa.Column("parsed_data", mysql.JSON(), nullable=True, comment="Structured parsed data"),
        sa.Column("log_time", sa.DateTime(), nullable=False, comment="Original log timestamp"),
        sa.Column("ingested_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="Ingestion timestamp"),
        sa.Column("batch_id", sa.String(64), nullable=True, comment="Ingestion batch tracking ID"),
        sa.PrimaryKeyConstraint("id", "log_time"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
        mysql_partition_by="RANGE (TO_DAYS(log_time))",
        mysql_partitions=[
            {"name": "p202601", "values_less_than": "TO_DAYS('2026-02-01')"},
            {"name": "p202602", "values_less_than": "TO_DAYS('2026-03-01')"},
            {"name": "p202603", "values_less_than": "TO_DAYS('2026-04-01')"},
            {"name": "p202604", "values_less_than": "TO_DAYS('2026-05-01')"},
            {"name": "p202605", "values_less_than": "TO_DAYS('2026-06-01')"},
            {"name": "p202606", "values_less_than": "TO_DAYS('2026-07-01')"},
            {"name": "p_future", "values_less_than": "MAXVALUE"},
        ],
        comment="Log entries (partitioned by month)",
    )
    op.create_index("idx_source", "log_entries", ["source_id"])
    op.create_index("idx_type", "log_entries", ["log_type"])
    op.create_index("idx_batch", "log_entries", ["batch_id"])
    op.create_index("idx_log_time", "log_entries", ["log_time"])

    # -- analysis_jobs --
    op.create_table(
        "analysis_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(128), nullable=False, comment="Job name"),
        sa.Column("metrics", mysql.JSON(), nullable=False, comment="Selected metric names"),
        sa.Column("dimensions", mysql.JSON(), nullable=True, comment="Grouping dimension names"),
        sa.Column("filters", mysql.JSON(), nullable=True, comment="Filter conditions"),
        sa.Column(
            "status",
            sa.Enum("pending", "running", "completed", "failed", name="job_status"),
            server_default="pending",
            nullable=False,
            comment="Execution status",
        ),
        sa.Column("result_summary", mysql.JSON(), nullable=True, comment="Aggregated result summary"),
        sa.Column("error_message", sa.Text(), nullable=True, comment="Failure reason"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="Creation time"),
        sa.Column("started_at", sa.DateTime(), nullable=True, comment="Execution start time"),
        sa.Column("completed_at", sa.DateTime(), nullable=True, comment="Completion time"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
        comment="Analysis job definitions and results",
    )
    op.create_index("idx_job_status", "analysis_jobs", ["status"])
    op.create_index("idx_job_created", "analysis_jobs", ["created_at"])

    # -- reports --
    op.create_table(
        "reports",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(128), nullable=False, comment="Report name"),
        sa.Column("config", mysql.JSON(), nullable=False, comment="metrics, dimensions, filters, time_range"),
        sa.Column("template", sa.String(64), nullable=True, comment="Template identifier"),
        sa.Column("schedule", sa.String(64), nullable=True, comment="Cron schedule expression"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="Creation time"),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False, comment="Last update time"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
        comment="Report definitions",
    )
    op.create_index("idx_report_created", "reports", ["created_at"])

    # -- export_records --
    op.create_table(
        "export_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("report_id", sa.Integer(), nullable=False, comment="FK to reports.id"),
        sa.Column(
            "format",
            sa.Enum("pdf", "excel", "csv", name="export_format"),
            nullable=False,
            comment="Export format",
        ),
        sa.Column("file_path", sa.String(256), nullable=True, comment="Exported file path"),
        sa.Column("file_size", sa.BigInteger(), nullable=True, comment="File size in bytes"),
        sa.Column(
            "status",
            sa.Enum("pending", "processing", "completed", "failed", name="export_status"),
            server_default="pending",
            nullable=False,
            comment="Export status",
        ),
        sa.Column("error_message", sa.Text(), nullable=True, comment="Failure reason"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="Creation time"),
        sa.Column("completed_at", sa.DateTime(), nullable=True, comment="Completion time"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
        comment="Export records",
    )
    op.create_index("idx_export_report", "export_records", ["report_id"])
    op.create_index("idx_export_status", "export_records", ["status"])

    # -- ingestion_batches --
    op.create_table(
        "ingestion_batches",
        sa.Column("id", sa.String(64), nullable=False, comment="Batch UUID"),
        sa.Column("source_id", sa.Integer(), nullable=False, comment="FK to data_sources.id"),
        sa.Column(
            "batch_type",
            sa.Enum("mysql_pull", "file_import", "manual_upload", name="batch_type"),
            nullable=False,
            comment="Batch type",
        ),
        sa.Column(
            "status",
            sa.Enum("running", "completed", "failed", "partial", name="batch_status"),
            server_default="running",
            nullable=False,
            comment="Batch status",
        ),
        sa.Column("total_rows", sa.Integer(), server_default="0", nullable=False, comment="Total rows processed"),
        sa.Column("success_rows", sa.Integer(), server_default="0", nullable=False, comment="Successfully ingested rows"),
        sa.Column("error_rows", sa.Integer(), server_default="0", nullable=False, comment="Rows with errors"),
        sa.Column("parse_error_rows", sa.Integer(), server_default="0", nullable=False, comment="Rows with parse errors"),
        sa.Column("file_path", sa.String(512), nullable=True, comment="File path (file sources)"),
        sa.Column("query_summary", sa.String(256), nullable=True, comment="SQL summary (MySQL sources)"),
        sa.Column("incremental_from", sa.String(128), nullable=True, comment="Incremental sync start"),
        sa.Column("incremental_to", sa.String(128), nullable=True, comment="Incremental sync end"),
        sa.Column("duration_sec", sa.Float(), nullable=True, comment="Execution duration (sec)"),
        sa.Column("throughput_rps", sa.Float(), nullable=True, comment="Throughput (rows/sec)"),
        sa.Column("error_rate", sa.Float(), nullable=True, comment="Error rate"),
        sa.Column("error_message", sa.Text(), nullable=True, comment="Failure error message"),
        sa.Column("worker_hostname", sa.String(128), nullable=True, comment="Worker hostname"),
        sa.Column("retry_count", sa.Integer(), server_default="0", nullable=False, comment="Retry count"),
        sa.Column("started_at", sa.DateTime(), nullable=True, comment="Start time"),
        sa.Column("completed_at", sa.DateTime(), nullable=True, comment="Completion time"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="Creation time"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
        comment="Data ingestion batch tracking",
    )
    op.create_index("idx_batch_source", "ingestion_batches", ["source_id"])
    op.create_index("idx_batch_status", "ingestion_batches", ["status"])
    op.create_index("idx_batch_created", "ingestion_batches", ["created_at"])
    op.create_index("idx_batch_type", "ingestion_batches", ["batch_type"])

    # -- parse_errors --
    op.create_table(
        "parse_errors",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False, comment="FK to data_sources.id"),
        sa.Column("batch_id", sa.String(64), nullable=True, comment="Batch UUID"),
        sa.Column("file_name", sa.String(256), nullable=True, comment="Source file name"),
        sa.Column("line_number", sa.Integer(), nullable=True, comment="Line number in source"),
        sa.Column("raw_data", sa.Text(), nullable=False, comment="Failing raw data"),
        sa.Column("error_type", sa.String(64), nullable=False, comment="Error type"),
        sa.Column("error_message", sa.Text(), nullable=False, comment="Error details"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="Creation time"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
        comment="Parse error records",
    )
    op.create_index("idx_parse_source", "parse_errors", ["source_id"])
    op.create_index("idx_parse_batch", "parse_errors", ["batch_id"])

    # -- ingestion_sync_tracker --
    op.create_table(
        "ingestion_sync_tracker",
        sa.Column("source_id", sa.Integer(), nullable=False, comment="FK to data_sources.id"),
        sa.Column("incremental_key", sa.String(64), nullable=False, comment="Incremental key field name"),
        sa.Column("last_sync_value", sa.String(128), nullable=True, comment="Last synced value"),
        sa.Column("last_sync_at", sa.DateTime(), nullable=True, comment="Last sync time"),
        sa.Column("sync_count", sa.Integer(), server_default="0", nullable=False, comment="Cumulative synced row count"),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False, comment="Optimistic lock version"),
        sa.PrimaryKeyConstraint("source_id"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
        comment="Incremental sync tracking",
    )

    # -- file_ingestion_tracker --
    op.create_table(
        "file_ingestion_tracker",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False, comment="FK to data_sources.id"),
        sa.Column("file_path", sa.String(512), nullable=False, comment="File absolute path"),
        sa.Column("file_name", sa.String(256), nullable=False, comment="File name"),
        sa.Column("file_size", sa.Integer(), nullable=False, comment="File size (bytes)"),
        sa.Column("file_hash", sa.String(64), nullable=True, unique=True, comment="SHA256 hash"),
        sa.Column("format", sa.String(32), nullable=False, comment="Detected format"),
        sa.Column(
            "status",
            sa.Enum("pending", "processing", "completed", "failed", name="file_status"),
            server_default="pending",
            nullable=False,
            comment="Ingestion status",
        ),
        sa.Column("total_rows", sa.Integer(), nullable=True, comment="Total rows"),
        sa.Column("success_rows", sa.Integer(), nullable=True, comment="Success rows"),
        sa.Column("error_rows", sa.Integer(), nullable=True, comment="Error rows"),
        sa.Column("error_message", sa.Text(), nullable=True, comment="Error details"),
        sa.Column("started_at", sa.DateTime(), nullable=True, comment="Start time"),
        sa.Column("completed_at", sa.DateTime(), nullable=True, comment="Completion time"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="Creation time"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
        comment="File ingestion tracking",
    )
    op.create_index("idx_file_source_status", "file_ingestion_tracker", ["source_id", "status"])


def downgrade() -> None:
    op.drop_table("file_ingestion_tracker")
    op.drop_table("ingestion_sync_tracker")
    op.drop_table("parse_errors")
    op.drop_table("ingestion_batches")
    op.drop_table("export_records")
    op.drop_table("reports")
    op.drop_table("analysis_jobs")
    op.drop_table("log_entries")
    op.drop_table("data_sources")
