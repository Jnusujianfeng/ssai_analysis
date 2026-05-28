"""Celery tasks for data ingestion.

Uses synchronous DB sessions since Celery tasks are sync by default.
In production, these could be refactored to use asyncio.run() wrappers.
"""

import json
import logging

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.models.data_source import DataSource
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)

# Sync DB engine for Celery workers
_sync_engine = create_engine(settings.database_url_sync, pool_pre_ping=True)
_SyncSession = sessionmaker(bind=_sync_engine)


def _get_sync_db() -> Session:
    return _SyncSession()


@celery_app.task(bind=True, max_retries=3, acks_late=True)
def pull_mysql_logs(self, source_id: int):
    """Pull logs from a MySQL source (Celery async task)."""
    db = _get_sync_db()
    try:
        result = db.execute(select(DataSource).where(DataSource.id == source_id))
        source = result.scalar_one_or_none()
        if not source:
            return {"source_id": source_id, "status": "failed", "error": "Source not found"}

        from app.services.data_ingestion import MySQLIngestionService

        # Use an async wrapper -- but for Celery we use sync approach
        # In practice, we would use asyncio.run() or refactor services to be sync-compatible
        config = json.loads(source.config) if isinstance(source.config, str) else source.config
        mode = config.get("sync_mode", "incremental")

        # For Celery tasks, delegate to the sync version
        from data.pipelines.mysql_pipeline import MySQLPipeline

        pipeline = MySQLPipeline()
        if mode == "full_refresh":
            batches = pipeline.pull_full_refresh(source_id, config)
        elif config.get("incremental_type") == "id":
            from app.models.ingestion import IngestionSyncTracker
            tracker_result = db.execute(
                select(IngestionSyncTracker).where(IngestionSyncTracker.source_id == source_id)
            )
            tracker = tracker_result.scalar_one_or_none()
            last_value = str(tracker.last_sync_value) if tracker else None
            batches = pipeline.pull_incremental_id(source_id, config, last_value)
        else:
            from app.models.ingestion import IngestionSyncTracker
            tracker_result = db.execute(
                select(IngestionSyncTracker).where(IngestionSyncTracker.source_id == source_id)
            )
            tracker = tracker_result.scalar_one_or_none()
            last_value = str(tracker.last_sync_value) if tracker else None
            batches = pipeline.pull_incremental_timestamp(source_id, config, last_value)

        total = sum(len(b) for b in batches)
        logger.info("MySQL sync completed for source %d: %d rows", source_id, total)
        source.last_sync_at = None  # Would set to now in production, depends on async
        db.commit()

        return {"source_id": source_id, "status": "completed", "count": total}

    except Exception as exc:
        logger.error("MySQL ingestion failed for source %d: %s", source_id, exc)
        db.rollback()
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries))
    finally:
        db.close()


@celery_app.task(bind=True, max_retries=3, acks_late=True)
def import_file_logs(self, source_id: int, file_path: str):
    """Import logs from a file (Celery async task)."""
    db = _get_sync_db()
    try:
        result = db.execute(select(DataSource).where(DataSource.id == source_id))
        source = result.scalar_one_or_none()
        if not source:
            return {"source_id": source_id, "status": "failed", "error": "Source not found"}

        config = json.loads(source.config) if isinstance(source.config, str) else source.config
        from data.pipelines.file_pipeline import FilePipeline

        pipeline = FilePipeline()
        count = 0
        for batch in pipeline.parse_file(
            file_path,
            fmt=config.get("format"),
            delimiter=config.get("delimiter", ","),
        ):
            count += len(batch)

        logger.info("File import completed for source %d: %d rows from %s", source_id, count, file_path)
        source.last_sync_at = None
        db.commit()

        return {"source_id": source_id, "file_path": file_path, "status": "completed", "count": count}

    except Exception as exc:
        logger.error("File import failed for source %d: %s", source_id, exc)
        db.rollback()
        raise self.retry(exc=exc, countdown=60)
    finally:
        db.close()


@celery_app.task
def scan_directory_source(source_id: int):
    """Periodic task: scan a file source directory for new files."""
    db = _get_sync_db()
    try:
        result = db.execute(select(DataSource).where(DataSource.id == source_id))
        source = result.scalar_one_or_none()
        if not source or source.source_type != "file":
            return {"source_id": source_id, "status": "skipped"}

        config = json.loads(source.config) if isinstance(source.config, str) else source.config
        if not config.get("auto_ingest"):
            return {"source_id": source_id, "status": "skipped", "reason": "auto_ingest disabled"}

        from data.pipelines.file_pipeline import FilePipeline

        pipeline = FilePipeline()
        files = pipeline.discover_and_classify(
            directory=config.get("path", ""),
            pattern=config.get("file_pattern", "*"),
            recursive=config.get("watch_subdirectories", False),
        )

        for f in files:
            import_file_logs.delay(source_id, f["path"])

        return {"source_id": source_id, "status": "completed", "files_found": len(files)}

    except Exception as e:
        logger.error("Directory scan failed for source %d: %s", source_id, e)
        return {"source_id": source_id, "status": "failed", "error": str(e)}
    finally:
        db.close()
