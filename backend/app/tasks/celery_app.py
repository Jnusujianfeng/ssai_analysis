"""Celery worker configuration for async task processing."""

from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "ssai_analysis",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=[
        "app.tasks.ingestion_tasks",
        "app.tasks.analysis_tasks",
        "app.tasks.export_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)
