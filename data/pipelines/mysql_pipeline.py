"""MySQL log ingestion pipeline.

Provides connection pool management, cursor-based pagination,
incremental sync (timestamp/ID), and full refresh modes.
"""

import logging
from datetime import datetime, timedelta
from typing import AsyncGenerator, Optional
from sqlalchemy import create_engine, text, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.pool import QueuePool
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Retryable exceptions
# ---------------------------------------------------------------------------
RETRYABLE_EXCEPTIONS = (
    TimeoutError,
    ConnectionError,
    ConnectionRefusedError,
)


class NonRetryableError(Exception):
    """Permanent error -- do not retry."""


# ---------------------------------------------------------------------------
# Connection pool manager (per-source-id)
# ---------------------------------------------------------------------------
class MySQLSourceConnector:
    """Manages independent connection pools per data source."""

    _pools: dict[int, Engine] = {}

    @classmethod
    def get_engine(cls, source_id: int, config: dict) -> Engine:
        if source_id not in cls._pools:
            connect_url = (
                f"mysql+pymysql://{config['user']}:{config['password']}"
                f"@{config['host']}:{config.get('port', 3306)}/{config['database']}"
                f"?charset={config.get('charset', 'utf8mb4')}"
            )
            engine = create_engine(
                connect_url,
                poolclass=QueuePool,
                pool_size=config.get("max_connections", 5),
                max_overflow=2,
                pool_timeout=config.get("connection_timeout_sec", 30),
                pool_pre_ping=True,
                connect_args={
                    "connect_timeout": config.get("connection_timeout_sec", 30),
                    "read_timeout": config.get("read_timeout_sec", 120),
                },
            )
            cls._pools[source_id] = engine
        return cls._pools[source_id]

    @classmethod
    def remove_engine(cls, source_id: int):
        if source_id in cls._pools:
            cls._pools[source_id].dispose()
            del cls._pools[source_id]

    @classmethod
    def dispose_all(cls):
        for sid, eng in cls._pools.items():
            eng.dispose()
        cls._pools.clear()


# ---------------------------------------------------------------------------
# Sliding-window rate limiter
# ---------------------------------------------------------------------------
class RateLimiter:
    """Simple in-process sliding-window rate limiter."""

    def __init__(self, max_qps: int = 1000):
        self.max_qps = max_qps
        self.window: list[float] = []

    def acquire(self) -> float:
        import time
        now = time.monotonic()
        cutoff = now - 1.0
        self.window = [t for t in self.window if t > cutoff]
        if len(self.window) >= self.max_qps:
            sleep_for = self.window[0] + 1.0 - now
            if sleep_for > 0:
                return sleep_for
        self.window.append(now)
        return 0.0


# ---------------------------------------------------------------------------
# MySQL Pipeline
# ---------------------------------------------------------------------------
class MySQLPipeline:
    """Pull log data from external MySQL databases into the platform."""

    def __init__(self, connection_string: str = ""):
        self._engine: Optional[Engine] = None
        if connection_string:
            self._engine = create_engine(connection_string)
        self._rate_limiters: dict[int, RateLimiter] = {}

    # -- engine lifecycle ---------------------------------------------------

    def _ensure_engine(self, source_id: int, config: dict) -> Engine:
        if config:
            return MySQLSourceConnector.get_engine(source_id, config)
        if self._engine:
            return self._engine
        raise RuntimeError("No engine configured -- provide connection_string or source config.")

    # -- public query helpers -----------------------------------------------

    def fetch_logs(self, query: str, chunksize: int = 5000) -> list["pd.DataFrame"]:
        """Execute SQL and return results as DataFrame chunks."""
        import pandas as pd
        if not self._engine:
            raise RuntimeError("No engine configured.")
        chunks = []
        with self._engine.connect() as conn:
            for chunk in pd.read_sql(text(query), conn, chunksize=chunksize):
                chunks.append(chunk)
        return chunks

    def get_table_schema(self, table_name: str, source_id: int = 0, config: dict | None = None) -> list[dict]:
        """Get column info for a given table."""
        engine = self._ensure_engine(source_id, config) if (source_id or config) else self._engine
        if not engine:
            raise RuntimeError("No engine configured.")
        with engine.connect() as conn:
            result = conn.execute(text(f"DESCRIBE {table_name}"))
            return [dict(row._mapping) for row in result]

    # -- incremental sync helpers -------------------------------------------

    def _build_paginated_query(
        self, base_sql: str, key: str, last_value: str, batch_size: int, direction: str = "asc"
    ) -> str:
        """Wrap base SQL with cursor pagination."""
        op = ">=" if direction == "asc" else "<="
        return f"""
            SELECT * FROM ({base_sql}) AS _sub
            WHERE {key} {op} :last_value
            ORDER BY {key} ASC
            LIMIT {batch_size}
        """

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=16),
        retry=retry_if_exception_type(RETRYABLE_EXCEPTIONS),
        before_sleep=before_sleep_log(logger, logging.WARNING),
    )
    def pull_incremental_timestamp(
        self,
        source_id: int,
        config: dict,
        last_sync_value: str | None,
        now: datetime | None = None,
    ) -> list[list[dict]]:
        """Pull rows incrementally using a timestamp key with time-windowing.

        Returns a list of batches, each batch being a list of row dicts.
        """
        import time as time_module

        engine = self._ensure_engine(source_id, config)
        rate_limiter = self._rate_limiters.setdefault(
            source_id, RateLimiter(config.get("rate_limit_qps", 1000))
        )

        key = config["incremental_key"]
        batch_size = config.get("batch_size", 5000)

        if last_sync_value:
            start = datetime.fromisoformat(last_sync_value)
        else:
            start = datetime.fromisoformat(config.get("initial_value", "2026-01-01T00:00:00"))

        now = now or datetime.utcnow()
        window_minutes = config.get("incremental_window_minutes", 5)
        batches: list[list[dict]] = []

        while start < now:
            end = min(start + timedelta(minutes=window_minutes), now)

            sql = f"""
                SELECT * FROM ({config['query']}) AS _sub
                WHERE {key} >= :start AND {key} < :end
                ORDER BY {key} ASC
                LIMIT :limit
            """
            # Rate-limit
            sleep_for = rate_limiter.acquire()
            if sleep_for:
                time_module.sleep(sleep_for)

            with engine.connect() as conn:
                result = conn.execute(
                    text(sql),
                    {"start": start, "end": end, "limit": batch_size},
                )
                rows = [dict(r._mapping) for r in result.fetchall()]

            if rows:
                batches.append(rows)
                last_row_val = rows[-1].get(key)
                if last_row_val and isinstance(last_row_val, (datetime, str)):
                    start = datetime.fromisoformat(str(last_row_val)) if isinstance(last_row_val, str) else last_row_val
                else:
                    start = end
            else:
                start = end

        return batches

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=16),
        retry=retry_if_exception_type(RETRYABLE_EXCEPTIONS),
        before_sleep=before_sleep_log(logger, logging.WARNING),
    )
    def pull_incremental_id(
        self,
        source_id: int,
        config: dict,
        last_sync_value: str | None,
    ) -> list[list[dict]]:
        """Pull rows incrementally using an auto-increment ID key."""
        import time as time_module

        engine = self._ensure_engine(source_id, config)
        rate_limiter = self._rate_limiters.setdefault(
            source_id, RateLimiter(config.get("rate_limit_qps", 1000))
        )

        key = config["incremental_key"]
        batch_size = config.get("batch_size", 5000)
        last_id = int(last_sync_value or config.get("initial_value", 0))
        batches: list[list[dict]] = []

        while True:
            sql = f"""
                SELECT * FROM ({config['query']}) AS _sub
                WHERE {key} > :last_id
                ORDER BY {key} ASC
                LIMIT :limit
            """
            sleep_for = rate_limiter.acquire()
            if sleep_for:
                time_module.sleep(sleep_for)

            with engine.connect() as conn:
                result = conn.execute(text(sql), {"last_id": last_id, "limit": batch_size})
                rows = [dict(r._mapping) for r in result.fetchall()]

            if not rows:
                break

            batches.append(rows)
            last_id = rows[-1].get(key, last_id)

        return batches

    def pull_full_refresh(
        self,
        source_id: int,
        config: dict,
        chunksize: int = 5000,
    ) -> list[list[dict]]:
        """Full table pull using cursor pagination (keyset)."""
        import time as time_module

        engine = self._ensure_engine(source_id, config)
        rate_limiter = self._rate_limiters.setdefault(
            source_id, RateLimiter(config.get("rate_limit_qps", 1000))
        )

        key = config.get("incremental_key", "id")
        batch_size = config.get("batch_size", chunksize)
        last_value: str | int = 0
        batches: list[list[dict]] = []

        while True:
            sql = f"""
                SELECT * FROM ({config['query']}) AS _sub
                WHERE {key} > :last
                ORDER BY {key} ASC
                LIMIT :limit
            """
            sleep_for = rate_limiter.acquire()
            if sleep_for:
                time_module.sleep(sleep_for)

            with engine.connect() as conn:
                result = conn.execute(text(sql), {"last": last_value, "limit": batch_size})
                rows = [dict(r._mapping) for r in result.fetchall()]

            if not rows:
                break

            batches.append(rows)
            last_value = rows[-1].get(key, last_value)

        return batches

    def test_connection(self, config: dict) -> dict:
        """Test connectivity and return server info."""
        try:
            engine = create_engine(
                f"mysql+pymysql://{config['user']}:{config['password']}"
                f"@{config['host']}:{config.get('port', 3306)}/{config['database']}"
            )
            with engine.connect() as conn:
                result = conn.execute(text("SELECT VERSION() AS version"))
                row = result.fetchone()
                version = row._mapping["version"] if row else "unknown"
                result2 = conn.execute(text("SELECT COUNT(*) AS cnt FROM information_schema.tables WHERE table_schema = :db"),
                                       {"db": config["database"]})
                table_count = result2.fetchone()._mapping["cnt"]
            engine.dispose()
            return {"success": True, "version": version, "table_count": table_count}
        except Exception as e:
            return {"success": False, "error": str(e)}
