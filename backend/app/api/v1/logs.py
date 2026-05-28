"""Log data querying and browsing."""
import json
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.log_entry import LogEntry
from app.schemas import (
    ApiResponse, PaginatedResponse, PaginatedData,
    LogEntryOut, LogStatsOut,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/logs", tags=["Logs"])


@router.get("/", response_model=PaginatedResponse[LogEntryOut])
async def query_logs(
    source_id: int | None = None,
    log_type: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    q: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
):
    """Query log entries with filters."""
    query = select(LogEntry)
    count_query = select(func.count(LogEntry.id))

    if source_id is not None:
        query = query.where(LogEntry.source_id == source_id)
        count_query = count_query.where(LogEntry.source_id == source_id)
    if log_type:
        query = query.where(LogEntry.log_type == log_type)
        count_query = count_query.where(LogEntry.log_type == log_type)
    if start_time:
        dt = _parse_dt(start_time)
        query = query.where(LogEntry.log_time >= dt)
        count_query = count_query.where(LogEntry.log_time >= dt)
    if end_time:
        dt = _parse_dt(end_time)
        query = query.where(LogEntry.log_time < dt)
        count_query = count_query.where(LogEntry.log_time < dt)
    if q:
        like = f"%{q}%"
        query = query.where(LogEntry.raw_data.like(like))
        count_query = count_query.where(LogEntry.raw_data.like(like))

    # Get total
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Get page
    query = query.order_by(LogEntry.log_time.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    logs = result.scalars().all()

    items = [
        LogEntryOut(
            id=log.id, source_id=log.source_id, log_type=log.log_type,
            raw_data=log.raw_data, parsed_data=log.parsed_data,
            log_time=log.log_time, ingested_at=log.ingested_at,
            batch_id=log.batch_id,
        )
        for log in logs
    ]

    return PaginatedResponse(
        data=PaginatedData(
            items=items, total=total, page=page, page_size=page_size,
            total_pages=max(1, (total + page_size - 1) // page_size),
        )
    )


@router.get("/stats", response_model=ApiResponse[LogStatsOut])
async def log_stats(
    source_id: int | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Get log ingestion statistics."""
    base_query = select(LogEntry)
    if source_id:
        base_query = base_query.where(LogEntry.source_id == source_id)

    # Total count
    total_result = await db.execute(select(func.count(LogEntry.id)))
    total_logs = total_result.scalar() or 0

    # By type
    type_query = select(LogEntry.log_type, func.count(LogEntry.id).label("cnt"))
    if source_id:
        type_query = type_query.where(LogEntry.source_id == source_id)
    type_query = type_query.group_by(LogEntry.log_type)
    type_result = await db.execute(type_query)
    by_type = {row.log_type: row.cnt for row in type_result.fetchall()}

    # By source
    source_query = select(LogEntry.source_id, func.count(LogEntry.id).label("cnt"))
    if source_id:
        source_query = source_query.where(LogEntry.source_id == source_id)
    source_query = source_query.group_by(LogEntry.source_id).limit(20)
    source_result = await db.execute(source_query)
    by_source = [{"source_id": row.source_id, "count": row.cnt} for row in source_result.fetchall()]

    return ApiResponse(data=LogStatsOut(
        total_logs=total_logs,
        by_source=by_source,
        by_type=by_type,
    ))


@router.get("/{log_id}", response_model=ApiResponse[LogEntryOut])
async def get_log(log_id: int, db: AsyncSession = Depends(get_db)):
    """Get a single log entry detail."""
    result = await db.execute(select(LogEntry).where(LogEntry.id == log_id))
    log = result.scalar_one_or_none()
    if not log:
        raise HTTPException(status_code=404, detail=f"Log entry {log_id} not found")

    return ApiResponse(data=LogEntryOut(
        id=log.id, source_id=log.source_id, log_type=log.log_type,
        raw_data=log.raw_data, parsed_data=log.parsed_data,
        log_time=log.log_time, ingested_at=log.ingested_at,
        batch_id=log.batch_id,
    ))


def _parse_dt(s: str) -> datetime:
    """Parse ISO datetime string, returning UTC datetime."""
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail=f"Invalid datetime: {s}")
