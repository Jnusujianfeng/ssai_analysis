"""Report management -- CRUD for report definitions and templates."""
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.report import Report
from app.schemas import (
    ApiResponse, PaginatedResponse, PaginatedData,
    ReportOut, CreateReport, UpdateReport,
    TemplateOut, TemplatesListOut,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/reports", tags=["Reports"])

# Available templates
TEMPLATES = [
    TemplateOut(id="summary", name="Summary Table", description="Tabular summary view"),
    TemplateOut(id="trend", name="Trend Chart", description="Time trend line chart"),
    TemplateOut(id="comparison", name="Comparison Chart", description="Grouped bar chart comparison"),
    TemplateOut(id="geo", name="Geo Distribution", description="Geographic heatmap"),
]


@router.get("/", response_model=PaginatedResponse[ReportOut])
async def list_reports(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """List saved reports."""
    total_result = await db.execute(select(func.count(Report.id)))
    total = total_result.scalar() or 0

    query = select(Report).order_by(Report.updated_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    reports = result.scalars().all()

    items = [
        ReportOut(
            id=r.id, name=r.name, config=r.config,
            template=r.template, schedule=r.schedule,
            created_at=r.created_at, updated_at=r.updated_at,
        )
        for r in reports
    ]

    return PaginatedResponse(
        data=PaginatedData(
            items=items, total=total, page=page, page_size=page_size,
            total_pages=max(1, (total + page_size - 1) // page_size),
        )
    )


@router.post("/", response_model=ApiResponse[ReportOut], status_code=201)
async def create_report(
    payload: CreateReport,
    db: AsyncSession = Depends(get_db),
):
    """Create a new report definition."""
    report = Report(
        name=payload.name,
        config=payload.config,
        template=payload.template,
        schedule=payload.schedule,
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)

    return ApiResponse(data=ReportOut(
        id=report.id, name=report.name, config=report.config,
        template=report.template, schedule=report.schedule,
        created_at=report.created_at, updated_at=report.updated_at,
    ))


@router.get("/{report_id}", response_model=ApiResponse[ReportOut])
async def get_report(report_id: int, db: AsyncSession = Depends(get_db)):
    """Get report detail."""
    result = await db.execute(select(Report).where(Report.id == report_id))
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail=f"Report {report_id} not found")

    return ApiResponse(data=ReportOut(
        id=report.id, name=report.name, config=report.config,
        template=report.template, schedule=report.schedule,
        created_at=report.created_at, updated_at=report.updated_at,
    ))


@router.put("/{report_id}", response_model=ApiResponse[ReportOut])
async def update_report(
    report_id: int,
    payload: UpdateReport,
    db: AsyncSession = Depends(get_db),
):
    """Update a report definition."""
    result = await db.execute(select(Report).where(Report.id == report_id))
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail=f"Report {report_id} not found")

    if payload.name is not None:
        report.name = payload.name
    if payload.config is not None:
        report.config = payload.config
    if payload.template is not None:
        report.template = payload.template
    if payload.schedule is not None:
        report.schedule = payload.schedule

    await db.commit()
    await db.refresh(report)

    return ApiResponse(data=ReportOut(
        id=report.id, name=report.name, config=report.config,
        template=report.template, schedule=report.schedule,
        created_at=report.created_at, updated_at=report.updated_at,
    ))


@router.delete("/{report_id}", response_model=ApiResponse[dict])
async def delete_report(report_id: int, db: AsyncSession = Depends(get_db)):
    """Delete a report."""
    result = await db.execute(select(Report).where(Report.id == report_id))
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail=f"Report {report_id} not found")

    await db.delete(report)
    await db.commit()

    return ApiResponse(data={"deleted": True})


@router.get("/templates", response_model=ApiResponse[TemplatesListOut])
async def list_templates():
    """List available report templates."""
    return ApiResponse(data=TemplatesListOut(templates=TEMPLATES))
