"""Data source management: MySQL & file log sources."""
import json
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.data_source import DataSource
from app.models.ingestion import IngestionSyncTracker, FileIngestionTracker
from app.schemas import (
    ApiResponse, PaginatedResponse, PaginatedData,
    DataSourceOut, CreateMySQLSource, CreateFileSource, SyncResult,
)
from app.services.data_ingestion import MySQLIngestionService, FileIngestionService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/data-sources", tags=["Data Sources"])


@router.get("/", response_model=PaginatedResponse[DataSourceOut])
async def list_sources(
    source_type: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
):
    """List all configured data sources with optional filters."""
    query = select(DataSource)
    if source_type:
        query = query.where(DataSource.source_type == source_type)
    if status:
        query = query.where(DataSource.status == status)
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    sources = result.scalars().all()

    # Get total count
    count_query = select(DataSource.id)
    if source_type:
        count_query = count_query.where(DataSource.source_type == source_type)
    if status:
        count_query = count_query.where(DataSource.status == status)
    count_result = await db.execute(count_query)
    total = len(count_result.all())

    items = []
    for s in sources:
        config = json.loads(s.config) if isinstance(s.config, str) else s.config
        items.append(DataSourceOut(
            id=s.id, name=s.name, source_type=s.source_type,
            config=config, status=s.status,
            last_sync_at=s.last_sync_at,
            created_at=s.created_at, updated_at=s.updated_at,
        ))

    return PaginatedResponse(
        data=PaginatedData(
            items=items, total=total, page=page, page_size=page_size,
            total_pages=max(1, (total + page_size - 1) // page_size),
        )
    )


@router.post("/mysql", response_model=ApiResponse[DataSourceOut], status_code=201)
async def add_mysql_source(
    payload: CreateMySQLSource,
    db: AsyncSession = Depends(get_db),
):
    """Register a MySQL log source."""
    source = DataSource(
        name=payload.name,
        source_type="mysql",
        config=json.dumps(payload.config.model_dump(), ensure_ascii=False),
        status="active",
    )
    db.add(source)
    await db.commit()
    await db.refresh(source)

    config = json.loads(source.config) if isinstance(source.config, str) else source.config
    return ApiResponse(data=DataSourceOut(
        id=source.id, name=source.name, source_type="mysql",
        config=config, status=source.status,
        last_sync_at=source.last_sync_at,
        created_at=source.created_at, updated_at=source.updated_at,
    ))


@router.post("/file", response_model=ApiResponse[DataSourceOut], status_code=201)
async def add_file_source(
    payload: CreateFileSource,
    db: AsyncSession = Depends(get_db),
):
    """Register a file log source."""
    source = DataSource(
        name=payload.name,
        source_type="file",
        config=json.dumps(payload.config.model_dump(), ensure_ascii=False),
        status="active",
    )
    db.add(source)
    await db.commit()
    await db.refresh(source)

    config = json.loads(source.config) if isinstance(source.config, str) else source.config
    return ApiResponse(data=DataSourceOut(
        id=source.id, name=source.name, source_type="file",
        config=config, status=source.status,
        last_sync_at=source.last_sync_at,
        created_at=source.created_at, updated_at=source.updated_at,
    ))


@router.delete("/{source_id}", response_model=ApiResponse[dict])
async def delete_source(
    source_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Delete a data source and its trackers."""
    # Check existence
    result = await db.execute(select(DataSource).where(DataSource.id == source_id))
    source = result.scalar_one_or_none()
    if not source:
        raise HTTPException(status_code=404, detail=f"Data source {source_id} not found")

    # Delete trackers
    await db.execute(delete(IngestionSyncTracker).where(IngestionSyncTracker.source_id == source_id))
    await db.execute(delete(FileIngestionTracker).where(FileIngestionTracker.source_id == source_id))
    # Delete the source
    await db.execute(delete(DataSource).where(DataSource.id == source_id))
    await db.commit()

    return ApiResponse(data={"deleted": True})


@router.post("/{source_id}/sync", response_model=ApiResponse[SyncResult])
async def sync_source(
    source_id: int,
    sync_mode: str = "incremental",
    db: AsyncSession = Depends(get_db),
):
    """Trigger a log pull from the given data source."""
    result = await db.execute(select(DataSource).where(DataSource.id == source_id))
    source = result.scalar_one_or_none()
    if not source:
        raise HTTPException(status_code=404, detail=f"Data source {source_id} not found")

    try:
        if source.source_type == "mysql":
            service = MySQLIngestionService(db)
            outcome = await service.pull_logs(source, sync_mode=sync_mode)
        elif source.source_type == "file":
            config = json.loads(source.config) if isinstance(source.config, str) else source.config
            service = FileIngestionService(db)
            outcome = await service.import_file(source, config.get("path", ""))
        else:
            raise HTTPException(status_code=400, detail=f"Unknown source type: {source.source_type}")

        return ApiResponse(data=SyncResult(
            job_id=outcome.get("batch_id", ""),
            status="completed",
        ))
    except Exception as e:
        logger.error("Sync failed for source %d: %s", source_id, e)
        raise HTTPException(status_code=500, detail=f"Sync failed: {str(e)}")
