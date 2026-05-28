"""Dashboard API -- aggregated stats for the homepage."""
import logging
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.data_source import DataSource
from app.models.log_entry import LogEntry
from app.models.analysis_job import AnalysisJob
from app.models.report import Report
from app.schemas import ApiResponse, DashboardOut, DashboardStatsOut, TrendPoint

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/stats", response_model=ApiResponse[DashboardOut])
async def get_dashboard_stats(db: AsyncSession = Depends(get_db)):
    """Get aggregated dashboard statistics."""
    # Data source count
    ds_result = await db.execute(select(func.count(DataSource.id)))
    data_source_count = ds_result.scalar() or 0

    # Log count
    log_result = await db.execute(select(func.count(LogEntry.id)))
    log_count = log_result.scalar() or 0

    # Analysis job count
    job_result = await db.execute(select(func.count(AnalysisJob.id)))
    job_count = job_result.scalar() or 0

    # Report count
    report_result = await db.execute(select(func.count(Report.id)))
    report_count = report_result.scalar() or 0

    # Log trend (last 7 days)
    trend = []
    for i in range(6, -1, -1):
        day = datetime.utcnow() - timedelta(days=i)
        day_start = day.replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = day_start + timedelta(days=1)

        count_result = await db.execute(
            select(func.count(LogEntry.id))
            .where(LogEntry.log_time >= day_start)
            .where(LogEntry.log_time < day_end)
        )
        count = count_result.scalar() or 0
        trend.append(TrendPoint(date=day_start.strftime("%Y-%m-%d"), count=count))

    return ApiResponse(data=DashboardOut(
        stats=DashboardStatsOut(
            data_source_count=data_source_count,
            log_count=log_count,
            job_count=job_count,
            report_count=report_count,
        ),
        trend=trend,
    ))
