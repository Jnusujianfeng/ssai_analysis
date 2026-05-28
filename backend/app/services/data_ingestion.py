"""Data ingestion service -- pull logs from MySQL and file sources.

Coordinates the data pipeline: source connector -> parser -> transformer -> storage.
"""

import json
import logging
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.data_source import DataSource
from app.models.log_entry import LogEntry
from app.models.ingestion import IngestionBatch, ParseError, IngestionSyncTracker, FileIngestionTracker
from app.core.config import settings

from data.etl.transformer import LogEntryData, default_transformer_chain
from data.schemas.log_schemas import ParserRegistry
from data.pipelines.mysql_pipeline import MySQLPipeline
from data.pipelines.file_pipeline import FilePipeline

logger = logging.getLogger(__name__)


class MySQLIngestionService:
    """Pull log data from external MySQL databases into the platform."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.pipeline = MySQLPipeline()
        self.transformer_chain = default_transformer_chain()

    async def pull_logs(
        self,
        source: DataSource,
        sync_mode: str = "incremental",
    ) -> dict:
        """Execute sync against a MySQL source and store results as log entries."""
        config = json.loads(source.config) if isinstance(source.config, str) else source.config

        # Create batch tracking entry
        batch_id = str(uuid.uuid4())
        batch = IngestionBatch(
            id=batch_id,
            source_id=source.id,
            batch_type="mysql_pull",
            status="running",
            started_at=datetime.utcnow(),
        )
        self.db.add(batch)
        await self.db.commit()

        try:
            # Get last sync value for incremental
            last_value = None
            if sync_mode == "incremental" and config.get("incremental_key"):
                stmt = select(IngestionSyncTracker).where(
                    IngestionSyncTracker.source_id == source.id
                )
                result = await self.db.execute(stmt)
                tracker = result.scalar_one_or_none()
                if tracker:
                    last_value = tracker.last_sync_value

            # Pull data using the MySQL pipeline
            incremental_type = config.get("incremental_type", "timestamp")
            if sync_mode == "full_refresh":
                raw_batches = self.pipeline.pull_full_refresh(source.id, config)
            elif incremental_type == "id":
                raw_batches = self.pipeline.pull_incremental_id(source.id, config, last_value)
            else:
                raw_batches = self.pipeline.pull_incremental_timestamp(
                    source.id, config, last_value
                )

            total_rows = 0
            success_rows = 0
            error_rows = 0
            last_row_value = last_value

            for batch_rows in raw_batches:
                for row in batch_rows:
                    try:
                        raw_text = json.dumps(row, ensure_ascii=False)
                        log_type = config.get("log_type", "ssai_request")

                        # Parse using parser registry
                        parser = ParserRegistry.get(log_type)
                        parse_result = parser.parse(raw_text)

                        if not parse_result.success:
                            error_rows += 1
                            self.db.add(ParseError(
                                source_id=source.id,
                                batch_id=batch_id,
                                raw_data=raw_text,
                                error_type="parse_error",
                                error_message=parse_result.error_message or "",
                            ))
                            continue

                        # Transform
                        entry_data = LogEntryData(
                            source_id=source.id,
                            log_type=log_type,
                            raw_data=raw_text,
                            parsed_data=parse_result.parsed_data,
                            log_time=parse_result.log_time,
                            batch_id=batch_id,
                        )
                        entry_data = self.transformer_chain.execute(entry_data)

                        # Store
                        self.db.add(LogEntry(
                            source_id=entry_data.source_id,
                            log_type=entry_data.log_type,
                            raw_data=entry_data.raw_data,
                            parsed_data=entry_data.parsed_data,
                            log_time=entry_data.log_time or datetime.utcnow(),
                            batch_id=entry_data.batch_id,
                        ))
                        success_rows += 1
                    except Exception as e:
                        error_rows += 1
                        logger.error("Row processing error: %s", e)

                total_rows += len(batch_rows)
                # Commit every batch
                await self.db.commit()

                # Track last value
                if batch_rows and config.get("incremental_key"):
                    key = config["incremental_key"]
                    last_row_value = batch_rows[-1].get(key, last_row_value)

            # Update sync tracker
            if config.get("incremental_key") and last_row_value:
                stmt = select(IngestionSyncTracker).where(
                    IngestionSyncTracker.source_id == source.id
                )
                result = await self.db.execute(stmt)
                tracker = result.scalar_one_or_none()
                if tracker:
                    tracker.last_sync_value = str(last_row_value)
                    tracker.last_sync_at = datetime.utcnow()
                    tracker.sync_count += success_rows
                    tracker.version += 1
                else:
                    self.db.add(IngestionSyncTracker(
                        source_id=source.id,
                        incremental_key=config["incremental_key"],
                        last_sync_value=str(last_row_value),
                        last_sync_at=datetime.utcnow(),
                        sync_count=success_rows,
                    ))

            # Update batch
            duration = None
            if batch.started_at:
                duration = (datetime.utcnow() - batch.started_at).total_seconds()

            batch.status = "completed"
            batch.total_rows = total_rows
            batch.success_rows = success_rows
            batch.error_rows = error_rows
            batch.duration_sec = round(duration, 2) if duration else None
            batch.throughput_rps = round(success_rows / duration, 2) if duration and duration > 0 else None
            batch.error_rate = round(error_rows / max(total_rows, 1), 4)
            batch.completed_at = datetime.utcnow()

            # Update source last_sync
            source.last_sync_at = datetime.utcnow()

            await self.db.commit()

            return {
                "batch_id": batch_id,
                "total_rows": total_rows,
                "success_rows": success_rows,
                "error_rows": error_rows,
                "duration_sec": round(duration, 2) if duration else None,
            }

        except Exception as e:
            logger.error("MySQL ingestion failed for source %d: %s", source.id, e)
            batch.status = "failed"
            batch.error_message = str(e)
            batch.completed_at = datetime.utcnow()
            source.status = "error"
            await self.db.commit()
            raise


class FileIngestionService:
    """Parse and import log files (CSV, JSON, plain text)."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.pipeline = FilePipeline()
        self.transformer_chain = default_transformer_chain()

    async def import_file(self, source: DataSource, file_path: str) -> dict:
        """Parse a log file and store entries."""
        config = json.loads(source.config) if isinstance(source.config, str) else source.config

        batch_id = str(uuid.uuid4())
        file_name = Path(file_path).name

        tracker = FileIngestionTracker(
            source_id=source.id,
            file_path=file_path,
            file_name=file_name,
            file_size=Path(file_path).stat().st_size,
            format=config.get("format", "csv"),
            status="processing",
            started_at=datetime.utcnow(),
        )
        self.db.add(tracker)
        await self.db.commit()

        batch = IngestionBatch(
            id=batch_id,
            source_id=source.id,
            batch_type="file_import",
            status="running",
            file_path=file_path,
            started_at=datetime.utcnow(),
        )
        self.db.add(batch)

        try:
            total_rows = 0
            success_rows = 0
            error_rows = 0
            log_type = config.get("log_type", "ssai_request")
            fmt = config.get("format", "auto")
            delimiter = config.get("delimiter", ",")
            encoding = config.get("encoding", "utf-8")

            for batch_rows in self.pipeline.parse_file(
                file_path,
                fmt=fmt if fmt != "auto" else None,
                delimiter=delimiter,
                encoding=encoding,
            ):
                for row in batch_rows:
                    try:
                        raw_text = json.dumps(row, ensure_ascii=False) if isinstance(row, dict) else str(row)

                        parser = ParserRegistry.get(log_type)
                        parse_result = parser.parse(raw_text)

                        if not parse_result.success:
                            error_rows += 1
                            self.db.add(ParseError(
                                source_id=source.id,
                                batch_id=batch_id,
                                file_name=file_name,
                                raw_data=raw_text,
                                error_type="parse_error",
                                error_message=parse_result.error_message or "",
                            ))
                            continue

                        entry_data = LogEntryData(
                            source_id=source.id,
                            log_type=log_type,
                            raw_data=raw_text,
                            parsed_data=parse_result.parsed_data,
                            log_time=parse_result.log_time,
                            batch_id=batch_id,
                        )
                        entry_data = self.transformer_chain.execute(entry_data)

                        self.db.add(LogEntry(
                            source_id=entry_data.source_id,
                            log_type=entry_data.log_type,
                            raw_data=entry_data.raw_data,
                            parsed_data=entry_data.parsed_data,
                            log_time=entry_data.log_time or datetime.utcnow(),
                            batch_id=entry_data.batch_id,
                        ))
                        success_rows += 1
                    except Exception as e:
                        error_rows += 1
                        logger.error("File row error: %s", e)

                total_rows += len(batch_rows)
                await self.db.commit()

            duration = None
            if batch.started_at:
                duration = (datetime.utcnow() - batch.started_at).total_seconds()

            batch.status = "completed"
            batch.total_rows = total_rows
            batch.success_rows = success_rows
            batch.error_rows = error_rows
            batch.duration_sec = round(duration, 2) if duration else None
            batch.completed_at = datetime.utcnow()

            tracker.status = "completed"
            tracker.total_rows = total_rows
            tracker.success_rows = success_rows
            tracker.error_rows = error_rows
            tracker.completed_at = datetime.utcnow()

            source.last_sync_at = datetime.utcnow()
            await self.db.commit()

            return {
                "batch_id": batch_id,
                "total_rows": total_rows,
                "success_rows": success_rows,
                "error_rows": error_rows,
                "duration_sec": round(duration, 2) if duration else None,
            }

        except Exception as e:
            logger.error("File ingestion failed for source %d: %s", source.id, e)
            batch.status = "failed"
            batch.error_message = str(e)
            batch.completed_at = datetime.utcnow()
            tracker.status = "failed"
            tracker.error_message = str(e)
            tracker.completed_at = datetime.utcnow()
            source.status = "error"
            await self.db.commit()
            raise

    async def watch_directory(self, source: DataSource, directory: str) -> int:
        """Watch a directory for new log files and auto-import."""
        config = json.loads(source.config) if isinstance(source.config, str) else source.config
        files = self.pipeline.discover_and_classify(
            directory=directory,
            pattern=config.get("file_pattern", "*"),
            recursive=config.get("watch_subdirectories", False),
        )
        imported = 0
        for f in files:
            await self.import_file(source, f["path"])
            imported += 1
        return imported
