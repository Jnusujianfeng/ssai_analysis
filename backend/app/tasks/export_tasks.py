"""Celery tasks for report export."""
import json
import logging
from datetime import datetime
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.models.report import Report, ExportRecord
from app.tasks.celery_app import celery_app
from app.services.report_service import ReportService

logger = logging.getLogger(__name__)

_sync_engine = create_engine(settings.database_url_sync, pool_pre_ping=True)
_SyncSession = sessionmaker(bind=_sync_engine)


@celery_app.task(bind=True, max_retries=2, acks_late=True)
def export_report(self, report_id: int, export_format: str):
    """Generate and export a report in the specified format."""
    db = _SyncSession()
    try:
        result = db.execute(select(Report).where(Report.id == report_id))
        report = result.scalar_one_or_none()
        if not report:
            return {"report_id": report_id, "status": "failed", "error": "Report not found"}

        # Create export record
        record = ExportRecord(
            report_id=report_id,
            format=export_format,
            status="processing",
        )
        db.add(record)
        db.commit()
        db.refresh(record)

        # Get report config
        config = report.config if isinstance(report.config, dict) else json.loads(report.config)

        # Run analysis query
        metrics = config.get("metrics", [])
        dimensions = config.get("dimensions", [])
        filters = config.get("filters", {})

        import pandas as pd
        from app.services.analysis_engine import AnalysisEngine

        engine = AnalysisEngine.__new__(AnalysisEngine)
        sql, summary_sql = engine._build_sql(metrics, dimensions, filters)

        df = pd.read_sql(summary_sql, _sync_engine)
        summary = df.iloc[0].to_dict() if not df.empty else {}
        df_detail = pd.read_sql(sql, _sync_engine)
        series = df_detail.to_dict(orient="records") if not df_detail.empty else []

        analysis_result = {"summary": summary, "series": series}

        # Generate export
        service = ReportService()
        adapted = service.adapt_summary(analysis_result)
        file_path = None

        if export_format == "pdf":
            file_path = service._fallback_pdf(report_id, adapted)
        elif export_format == "excel":
            file_path = service.generate_excel(report_id, adapted)
        elif export_format == "csv":
            file_path = service.generate_csv(report_id, adapted)

        # Handle async methods
        if export_format != "pdf":
            import asyncio
            if export_format == "excel":
                file_path = asyncio.run(service.generate_excel(report_id, adapted))
            elif export_format == "csv":
                file_path = asyncio.run(service.generate_csv(report_id, adapted))

        if not file_path:
            raise RuntimeError(f"Failed to generate {export_format}")

        # Update record
        record.status = "completed"
        record.file_path = file_path
        try:
            record.file_size = Path(file_path).stat().st_size
        except Exception:
            pass
        record.completed_at = datetime.utcnow()
        db.commit()

        logger.info("Export %s completed for report %d", export_format, report_id)
        return {"report_id": report_id, "format": export_format, "status": "completed", "file_path": file_path}

    except Exception as exc:
        logger.error("Export failed for report %d (%s): %s", report_id, export_format, exc)
        db.rollback()
        raise self.retry(exc=exc, countdown=30)
    finally:
        db.close()
