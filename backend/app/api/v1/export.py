"""Report export (PDF, Excel, CSV)."""
import json
import logging
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.config import settings
from app.models.report import Report, ExportRecord
from app.schemas import ApiResponse, ExportOut, ExportRecordOut
from app.services.report_service import ReportService
from app.services.analysis_engine import AnalysisEngine

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/export", tags=["Export"])


async def _run_export(report_id: int, export_format: str, db: AsyncSession) -> ExportRecord:
    """Shared export logic: analyze report config, generate file, create record."""
    # Fetch report
    result = await db.execute(select(Report).where(Report.id == report_id))
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail=f"Report {report_id} not found")

    # Create export record
    record = ExportRecord(
        report_id=report_id,
        format=export_format,
        status="processing",
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)

    try:
        # Run analysis
        config = report.config if isinstance(report.config, dict) else json.loads(report.config)
        metrics = config.get("metrics", [])
        dimensions = config.get("dimensions", [])
        filters = config.get("filters", {})

        engine = AnalysisEngine(db)
        analysis_result = await engine.aggregate(
            metrics=metrics,
            dimensions=dimensions,
            filters=filters,
        )

        # Generate export
        service = ReportService()
        if export_format == "pdf":
            file_path = await service.generate_pdf(report_id, analysis_result, report.template or "summary")
        elif export_format == "excel":
            adapted = service.adapt_summary(analysis_result)
            file_path = await service.generate_excel(report_id, adapted)
        elif export_format == "csv":
            adapted = service.adapt_summary(analysis_result)
            file_path = await service.generate_csv(report_id, adapted)
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported format: {export_format}")

        if not file_path:
            raise RuntimeError(f"Failed to generate {export_format} for report {report_id}")

        # Update record
        record.status = "completed"
        record.file_path = file_path
        record.file_size = await service.get_file_size(file_path)
        record.completed_at = datetime.utcnow()
        await db.commit()

    except Exception as e:
        logger.error("Export failed for report %d (%s): %s", report_id, export_format, e)
        record.status = "failed"
        record.error_message = str(e)
        await db.commit()
        raise HTTPException(status_code=500, detail=f"Export failed: {str(e)}")

    return record


@router.post("/{report_id}/pdf", response_model=ApiResponse[ExportOut])
async def export_pdf(report_id: int, db: AsyncSession = Depends(get_db)):
    """Export report as PDF."""
    record = await _run_export(report_id, "pdf", db)
    return ApiResponse(data=ExportOut(export_id=record.id, status=record.status))


@router.post("/{report_id}/excel", response_model=ApiResponse[ExportOut])
async def export_excel(report_id: int, db: AsyncSession = Depends(get_db)):
    """Export report as Excel."""
    record = await _run_export(report_id, "excel", db)
    return ApiResponse(data=ExportOut(export_id=record.id, status=record.status))


@router.post("/{report_id}/csv", response_model=ApiResponse[ExportOut])
async def export_csv(report_id: int, db: AsyncSession = Depends(get_db)):
    """Export report as CSV."""
    record = await _run_export(report_id, "csv", db)
    return ApiResponse(data=ExportOut(export_id=record.id, status=record.status))


@router.get("/{export_id}/download")
async def download_export(export_id: int, db: AsyncSession = Depends(get_db)):
    """Download an exported file."""
    result = await db.execute(select(ExportRecord).where(ExportRecord.id == export_id))
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(status_code=404, detail=f"Export record {export_id} not found")
    if record.status != "completed":
        raise HTTPException(status_code=400, detail=f"Export is in status: {record.status}")
    if not record.file_path or not Path(record.file_path).exists():
        raise HTTPException(status_code=404, detail="Export file not found on disk")

    filename = Path(record.file_path).name
    return FileResponse(
        path=record.file_path,
        filename=filename,
        media_type="application/octet-stream",
    )


@router.get("/records/{report_id}", response_model=ApiResponse[list[ExportRecordOut]])
async def list_export_records(report_id: int, db: AsyncSession = Depends(get_db)):
    """List export records for a report."""
    result = await db.execute(
        select(ExportRecord)
        .where(ExportRecord.report_id == report_id)
        .order_by(ExportRecord.created_at.desc())
    )
    records = result.scalars().all()

    items = [
        ExportRecordOut(
            id=r.id, report_id=r.report_id, format=r.format,
            file_path=r.file_path, file_size=r.file_size,
            status=r.status, error_message=r.error_message,
            created_at=r.created_at, completed_at=r.completed_at,
        )
        for r in records
    ]
    return ApiResponse(data=items)
