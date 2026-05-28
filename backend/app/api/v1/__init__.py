from fastapi import APIRouter

router = APIRouter()

# Import sub-routers and register them
from app.api.v1 import data_sources, analysis, reports, export, logs, dashboard

router.include_router(data_sources.router)
router.include_router(analysis.router)
router.include_router(reports.router)
router.include_router(export.router)
router.include_router(logs.router)
router.include_router(dashboard.router)
