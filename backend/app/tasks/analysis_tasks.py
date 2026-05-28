"""Celery tasks for data analysis execution."""
import json
import logging
from datetime import datetime

from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.models.analysis_job import AnalysisJob
from app.tasks.celery_app import celery_app
from app.services.analysis_engine import AnalysisEngine

logger = logging.getLogger(__name__)

_sync_engine = create_engine(settings.database_url_sync, pool_pre_ping=True)
_SyncSession = sessionmaker(bind=_sync_engine)


@celery_app.task(bind=True, max_retries=2, acks_late=True)
def run_analysis_job(self, job_id: int):
    """Execute an analysis job asynchronously."""
    db = _SyncSession()
    try:
        result = db.execute(select(AnalysisJob).where(AnalysisJob.id == job_id))
        job = result.scalar_one_or_none()
        if not job:
            return {"job_id": job_id, "status": "failed", "error": "Job not found"}

        # Mark as running
        job.status = "running"
        job.started_at = datetime.utcnow()
        db.commit()

        # Execute analysis
        # For sync Celery tasks, we use a simplified synchronous approach
        metrics = job.metrics if isinstance(job.metrics, list) else json.loads(job.metrics)
        dimensions = job.dimensions if isinstance(job.dimensions, (list, type(None))) else json.loads(job.dimensions) if job.dimensions else None
        filters = job.filters if isinstance(job.filters, (dict, type(None))) else json.loads(job.filters) if job.filters else None

        # Build and execute SQL directly
        from app.services.analysis_engine import AnalysisEngine

        engine = AnalysisEngine.__new__(AnalysisEngine)
        engine.db = None  # Not used in sync mode

        # For sync, use raw SQL via the sync engine
        sql, summary_sql = engine._build_sql(metrics, dimensions or [], filters or {})

        import pandas as pd
        df = pd.read_sql(summary_sql, _sync_engine)

        summary = {}
        if not df.empty:
            summary = df.iloc[0].to_dict()

        # Get breakdown
        df_detail = pd.read_sql(sql, _sync_engine)
        series = df_detail.to_dict(orient="records") if not df_detail.empty else []

        result_data = {"summary": summary, "series": series}

        # Update job
        job.status = "completed"
        job.result_summary = result_data
        job.completed_at = datetime.utcnow()
        db.commit()

        logger.info("Analysis job %d completed", job_id)
        return {"job_id": job_id, "status": "completed", "series_count": len(series)}

    except Exception as exc:
        logger.error("Analysis job %d failed: %s", job_id, exc)
        db.rollback()
        try:
            db.execute(
                update(AnalysisJob)
                .where(AnalysisJob.id == job_id)
                .values(status="failed", error_message=str(exc), completed_at=datetime.utcnow())
            )
            db.commit()
        except Exception:
            db.rollback()
        raise self.retry(exc=exc, countdown=30)
    finally:
        db.close()
