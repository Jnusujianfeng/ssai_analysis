"""Analysis job management and execution."""
import json
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.analysis_job import AnalysisJob
from app.schemas import (
    ApiResponse, PaginatedResponse, PaginatedData,
    AnalysisJobOut, CreateAnalysisJob, MetricOut, DimensionOut,
    MetricsListOut, DimensionsListOut,
)
from app.services.analysis_engine import AnalysisEngine, get_metrics_list, get_dimensions_list

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/analysis", tags=["Analysis"])


@router.get("/jobs", response_model=PaginatedResponse[AnalysisJobOut])
async def list_jobs(
    status: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """List analysis jobs with optional status filter."""
    query = select(AnalysisJob)
    count_query = select(func.count(AnalysisJob.id))

    if status:
        query = query.where(AnalysisJob.status == status)
        count_query = count_query.where(AnalysisJob.status == status)

    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    query = query.order_by(AnalysisJob.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    jobs = result.scalars().all()

    items = [
        AnalysisJobOut(
            id=j.id, name=j.name,
            metrics=j.metrics, dimensions=j.dimensions, filters=j.filters,
            status=j.status, result_summary=j.result_summary,
            error_message=j.error_message,
            created_at=j.created_at, started_at=j.started_at,
            completed_at=j.completed_at,
        )
        for j in jobs
    ]

    return PaginatedResponse(
        data=PaginatedData(
            items=items, total=total, page=page, page_size=page_size,
            total_pages=max(1, (total + page_size - 1) // page_size),
        )
    )


@router.post("/jobs", response_model=ApiResponse[AnalysisJobOut], status_code=201)
async def create_job(
    payload: CreateAnalysisJob,
    db: AsyncSession = Depends(get_db),
):
    """Create and trigger an analysis job."""
    job = AnalysisJob(
        name=payload.name,
        metrics=payload.metrics,
        dimensions=payload.dimensions,
        filters=payload.filters,
        status="pending",
        created_at=datetime.utcnow(),
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)

    # Execute analysis synchronously (in production this would be a Celery task)
    try:
        engine = AnalysisEngine(db)
        result = await engine.aggregate(
            metrics=payload.metrics,
            dimensions=payload.dimensions,
            filters=payload.filters,
        )

        job.status = "completed"
        job.result_summary = result
        job.started_at = datetime.utcnow()
        job.completed_at = datetime.utcnow()
        await db.commit()
    except Exception as e:
        logger.error("Analysis job %d failed: %s", job.id, e)
        job.status = "failed"
        job.error_message = str(e)
        job.started_at = datetime.utcnow()
        job.completed_at = datetime.utcnow()
        await db.commit()

    await db.refresh(job)
    return ApiResponse(data=AnalysisJobOut(
        id=job.id, name=job.name,
        metrics=job.metrics, dimensions=job.dimensions, filters=job.filters,
        status=job.status, result_summary=job.result_summary,
        error_message=job.error_message,
        created_at=job.created_at, started_at=job.started_at,
        completed_at=job.completed_at,
    ))


@router.get("/jobs/{job_id}", response_model=ApiResponse[AnalysisJobOut])
async def get_job(job_id: int, db: AsyncSession = Depends(get_db)):
    """Get analysis job detail."""
    result = await db.execute(select(AnalysisJob).where(AnalysisJob.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail=f"Analysis job {job_id} not found")

    return ApiResponse(data=AnalysisJobOut(
        id=job.id, name=job.name,
        metrics=job.metrics, dimensions=job.dimensions, filters=job.filters,
        status=job.status, result_summary=job.result_summary,
        error_message=job.error_message,
        created_at=job.created_at, started_at=job.started_at,
        completed_at=job.completed_at,
    ))


@router.get("/metrics", response_model=ApiResponse[MetricsListOut])
async def get_metrics():
    """Get available analysis metrics."""
    metrics = get_metrics_list()
    return ApiResponse(data=MetricsListOut(
        metrics=[MetricOut(**m) for m in metrics]
    ))


@router.get("/dimensions", response_model=ApiResponse[DimensionsListOut])
async def get_dimensions():
    """Get available data dimensions for slicing."""
    dims = get_dimensions_list()
    return ApiResponse(data=DimensionsListOut(
        dimensions=[DimensionOut(**d) for d in dims]
    ))
