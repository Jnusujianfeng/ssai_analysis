"""Analysis engine -- multi-dimensional log data aggregation.

Provides SQL generation for base/cardinality metrics, Pandas post-processing
for percentiles and ratios, and result caching via Redis.
"""

import hashlib
import json
import logging
from datetime import datetime
from typing import Any, Optional

import pandas as pd
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Metric and dimension definitions
# ---------------------------------------------------------------------------

METRICS_REGISTRY: dict[str, dict] = {
    "total_requests": {"label": "Total Requests", "type": "count", "field": None, "category": "base"},
    "total_impressions": {"label": "Total Impressions", "type": "count", "field": None, "category": "base"},
    "fill_rate": {"label": "Fill Rate", "type": "ratio", "field": None, "category": "ratio"},
    "avg_latency": {"label": "Avg Latency (ms)", "type": "avg", "field": "latency_ms", "category": "base"},
    "p95_latency": {"label": "P95 Latency (ms)", "type": "p95", "field": "latency_ms", "category": "percentile"},
    "p99_latency": {"label": "P99 Latency (ms)", "type": "p99", "field": "latency_ms", "category": "percentile"},
    "error_rate": {"label": "Error Rate", "type": "ratio", "field": None, "category": "ratio"},
    "total_bid_price": {"label": "Total Bid Price", "type": "sum", "field": "bid_price", "category": "base"},
    "avg_bid_price": {"label": "Avg Bid Price", "type": "avg", "field": "bid_price", "category": "base"},
    "unique_devices": {"label": "Unique Devices", "type": "distinct", "field": "device_type", "category": "cardinality"},
    "unique_creatives": {"label": "Unique Creatives", "type": "distinct", "field": "creative_id", "category": "cardinality"},
    "total_errors": {"label": "Total Errors", "type": "count", "field": None, "category": "base"},
}

DIMENSIONS_REGISTRY: dict[str, dict] = {
    "time": {"label": "Time", "levels": ["hour", "day", "week", "month"], "json_path": "log_time"},
    "device_type": {"label": "Device Type", "json_path": "$.device_type"},
    "country": {"label": "Country", "json_path": "$.country"},
    "region": {"label": "Region", "json_path": "$.region"},
    "ad_slot_id": {"label": "Ad Slot", "json_path": "$.ad_slot_id"},
    "creative_id": {"label": "Creative", "json_path": "$.creative_id"},
    "status_code": {"label": "Status Code", "json_path": "$.status_code"},
    "error_code": {"label": "Error Code", "json_path": "$.error_code"},
    "os_type": {"label": "OS Type", "json_path": "$.os_type"},
    "browser": {"label": "Browser", "json_path": "$.browser"},
    "device_group": {"label": "Device Group", "json_path": "$.device_group"},
    "time_period": {"label": "Time Period", "json_path": "$.time_period"},
    "status_category": {"label": "Status Category", "json_path": "$.status_category"},
}


# ---------------------------------------------------------------------------
# Cache key helper
# ---------------------------------------------------------------------------

def _cache_key(metrics: list[str], dimensions: list[str] | None, filters: dict | None) -> str:
    raw = json.dumps({
        "metrics": sorted(metrics),
        "dimensions": sorted(dimensions) if dimensions else [],
        "filters": _normalize_filters(filters or {}),
    }, sort_keys=True)
    return "analysis:result:" + hashlib.sha256(raw.encode()).hexdigest()[:32]


def _normalize_filters(filters: dict) -> dict:
    """Normalize filter values for deterministic hashing."""
    normalized = {}
    for k, v in sorted(filters.items()):
        if isinstance(v, dict):
            normalized[k] = {sk: str(sv) for sk, sv in sorted(v.items())}
        else:
            normalized[k] = str(v)
    return normalized


# ---------------------------------------------------------------------------
# Analysis Engine
# ---------------------------------------------------------------------------

class AnalysisEngine:
    """Core analysis engine for multi-dimensional log data aggregation.

    Supports two execution modes:
    - Real-time: pure SQL aggregation for base/cardinality metrics
    - Batch: SQL + Pandas post-processing for percentiles and ratios
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def aggregate(
        self,
        metrics: list[str],
        dimensions: list[str] | None = None,
        filters: dict | None = None,
    ) -> dict:
        """Aggregate log data by specified metrics and dimensions.

        Returns a dict with 'summary' (overall totals) and 'series' (breakdown).
        """
        # Validate metrics and dimensions
        for m in metrics:
            if m not in METRICS_REGISTRY:
                raise ValueError(f"Unknown metric: '{m}'. Available: {list(METRICS_REGISTRY.keys())}")
        if dimensions:
            for d in dimensions:
                if d not in DIMENSIONS_REGISTRY:
                    raise ValueError(f"Unknown dimension: '{d}'. Available: {list(DIMENSIONS_REGISTRY.keys())}")

        # Determine if batch mode is needed (percentile or ratio metrics)
        needs_batch = any(
            METRICS_REGISTRY[m]["category"] in ("percentile", "ratio")
            for m in metrics
        )

        if needs_batch:
            return await self._batch_aggregate(metrics, dimensions, filters)
        else:
            return await self._sql_aggregate(metrics, dimensions, filters)

    async def query_logs_dataframe(self, query: str) -> pd.DataFrame:
        """Execute raw SQL query and return results as a DataFrame."""
        result = await self.db.execute(text(query))
        rows = result.fetchall()
        if not rows:
            return pd.DataFrame()
        columns = list(rows[0]._mapping.keys())
        data = [dict(r._mapping) for r in rows]
        return pd.DataFrame(data)

    # ------------------------------------------------------------------
    # Real-time mode: pure SQL aggregation
    # ------------------------------------------------------------------

    async def _sql_aggregate(
        self,
        metrics: list[str],
        dimensions: list[str] | None,
        filters: dict | None,
    ) -> dict:
        """Execute a pure SQL aggregation query."""
        sql, summary_sql = self._build_sql(metrics, dimensions or [], filters or {})

        # Get breakdown
        result = await self.db.execute(text(sql))
        rows = result.fetchall()
        columns = list(rows[0]._mapping.keys()) if rows else []
        series_data = [dict(r._mapping) for r in rows]

        # Get summary (overall totals)
        summary = {}
        if summary_sql:
            s_result = await self.db.execute(text(summary_sql))
            s_row = s_result.fetchone()
            if s_row:
                summary = dict(s_row._mapping)

        return {
            "summary": summary,
            "series": series_data,
        }

    # ------------------------------------------------------------------
    # Batch mode: SQL + Pandas post-processing
    # ------------------------------------------------------------------

    async def _batch_aggregate(
        self,
        metrics: list[str],
        dimensions: list[str] | None,
        filters: dict | None,
    ) -> dict:
        """Execute aggregation with Pandas post-processing for percentile/ratio metrics."""
        dims = dimensions or []

        # Step 1: Pull raw data via SQL
        sql = self._build_raw_sql(metrics, dims, filters or {})
        df = await self.query_logs_dataframe(sql)

        if df.empty:
            return {"summary": {}, "series": []}

        # Step 2: Group and aggregate in Pandas
        base_metrics = [m for m in metrics if METRICS_REGISTRY[m]["category"] == "base"]
        complex_metrics = [m for m in metrics if METRICS_REGISTRY[m]["category"] in ("percentile", "ratio")]

        if dims:
            grouped = df.groupby(dims)
        else:
            grouped = df.groupby(lambda _: True)  # single group

        series = []
        summary_totals: dict = {}

        for group_keys, group_df in grouped:
            group_keys_list = group_keys if isinstance(group_keys, tuple) else (group_keys,)
            dim_dict = dict(zip(dims, group_keys_list)) if dims else {}

            row_metrics = {}

            # Base metrics from SQL columns
            for m in base_metrics:
                col = m
                if col in group_df.columns:
                    row_metrics[m] = float(group_df[col].iloc[0]) if not group_df[col].empty else 0

            # Percentile metrics
            for m in complex_metrics:
                meta = METRICS_REGISTRY[m]
                if meta["category"] == "percentile":
                    raw_col = f"{meta['field']}_raw" if meta["field"] else m
                    if raw_col in group_df.columns and not group_df[raw_col].dropna().empty:
                        p = int(meta["type"][1:])  # "p95" -> 95
                        row_metrics[m] = float(group_df[raw_col].dropna().quantile(p / 100.0))
                    else:
                        row_metrics[m] = 0

            # Ratio metrics
            for m in complex_metrics:
                if METRICS_REGISTRY[m]["category"] == "ratio":
                    row_metrics[m] = self._compute_ratio(m, row_metrics, group_df)

            series.append({"dimensions": dim_dict, "metrics": row_metrics})

            # Accumulate summary totals
            for k, v in row_metrics.items():
                if isinstance(v, (int, float)):
                    summary_totals[k] = summary_totals.get(k, 0) + (v if k in ("total_requests", "total_impressions", "total_bid_price") else v)

        # Compute overall ratios for summary
        for m in complex_metrics:
            if METRICS_REGISTRY[m]["category"] == "ratio":
                summary_totals[m] = self._compute_ratio(m, summary_totals, df)

        return {
            "summary": summary_totals,
            "series": series,
        }

    # ------------------------------------------------------------------
    # Ratio computation
    # ------------------------------------------------------------------

    def _compute_ratio(self, metric: str, current: dict, df: pd.DataFrame) -> float:
        """Compute ratio metrics (fill_rate, error_rate)."""
        if metric == "fill_rate":
            total_req = current.get("total_requests", 0) or len(df)
            total_imp = current.get("total_impressions", 0) or len(df[df["log_type"] == "impression"]) if "log_type" in df.columns else 0
            return round(total_imp / max(total_req, 1), 4)
        if metric == "error_rate":
            total = current.get("total_requests", 0) or len(df)
            errors = current.get("total_errors", 0) or len(df[df["log_type"] == "error"]) if "log_type" in df.columns else 0
            return round(errors / max(total, 1), 4)
        return 0.0

    # ------------------------------------------------------------------
    # SQL generation
    # ------------------------------------------------------------------

    def _build_sql(self, metrics: list[str], dimensions: list[str], filters: dict) -> tuple[str, str]:
        """Build main SQL and summary SQL for base/cardinality metrics.

        Returns (main_sql, summary_sql).
        """
        dim_cols = []
        for dim in dimensions:
            if dim == "time":
                dim_cols.append("DATE_FORMAT(log_time, '%Y-%m-%d') AS time")
            else:
                path = DIMENSIONS_REGISTRY[dim]["json_path"]
                dim_cols.append(f"JSON_UNQUOTE(JSON_EXTRACT(parsed_data, '{path}')) AS {dim}")

        agg_cols = []
        summary_agg_cols = []
        for m in metrics:
            meta = METRICS_REGISTRY[m]
            cat = meta["category"]
            field = meta["field"]

            if cat == "base":
                if meta["type"] == "count":
                    agg_expr = "COUNT(*) AS total_requests" if m == "total_requests" else f"COUNT(*) AS {m}"
                    if m == "total_impressions":
                        agg_expr = "SUM(CASE WHEN log_type='impression' THEN 1 ELSE 0 END) AS total_impressions"
                    if m == "total_errors":
                        agg_expr = "SUM(CASE WHEN log_type='error' THEN 1 ELSE 0 END) AS total_errors"
                elif meta["type"] == "sum":
                    agg_expr = f"SUM(JSON_EXTRACT(parsed_data, '$.{field}')) AS {m}"
                elif meta["type"] == "avg":
                    agg_expr = f"AVG(JSON_EXTRACT(parsed_data, '$.{field}')) AS {m}"
                elif meta["type"] == "distinct":
                    agg_expr = f"COUNT(DISTINCT JSON_UNQUOTE(JSON_EXTRACT(parsed_data, '$.{field}'))) AS {m}"
                else:
                    agg_expr = f"COUNT(*) AS {m}"
                agg_cols.append(agg_expr)
                summary_agg_cols.append(agg_expr)

            elif cat == "cardinality":
                agg_expr = f"COUNT(DISTINCT JSON_UNQUOTE(JSON_EXTRACT(parsed_data, '$.{field}'))) AS {m}"
                agg_cols.append(agg_expr)
                summary_agg_cols.append(agg_expr)

            elif cat in ("percentile", "ratio"):
                # For complex metrics, pull raw values
                if field:
                    agg_cols.append(f"JSON_EXTRACT(parsed_data, '$.{field}') AS {m}_raw")
                    summary_agg_cols.append(f"JSON_EXTRACT(parsed_data, '$.{field}') AS {m}_raw")
                else:
                    agg_cols.append(f"COUNT(*) AS {m}")
                    summary_agg_cols.append(f"COUNT(*) AS {m}")

        where_clauses = self._build_where(filters)

        if dimensions:
            dim_list = ", ".join(dim_cols) + ", " if dim_cols else ""
            group_by = ", ".join(dimensions)
            main_sql = (
                f"SELECT {dim_list}{', '.join(agg_cols)} "
                f"FROM log_entries "
                f"WHERE {' AND '.join(where_clauses)} "
                f"GROUP BY {group_by} "
                f"ORDER BY {dimensions[0]}"
            )
        else:
            main_sql = (
                f"SELECT {', '.join(agg_cols)} "
                f"FROM log_entries "
                f"WHERE {' AND '.join(where_clauses)}"
            )

        summary_sql = (
            f"SELECT {', '.join(summary_agg_cols)} "
            f"FROM log_entries "
            f"WHERE {' AND '.join(where_clauses)}"
        )

        return main_sql, summary_sql

    def _build_raw_sql(self, metrics: list[str], dimensions: list[str], filters: dict) -> str:
        """Build SQL to pull raw values for Pandas processing."""
        select_cols = ["id", "log_type", "log_time"]

        for dim in dimensions:
            if dim == "time":
                select_cols.append("DATE_FORMAT(log_time, '%Y-%m-%d') AS time")
            else:
                path = DIMENSIONS_REGISTRY[dim]["json_path"]
                select_cols.append(f"JSON_UNQUOTE(JSON_EXTRACT(parsed_data, '{path}')) AS {dim}")

        for m in metrics:
            meta = METRICS_REGISTRY[m]
            field = meta.get("field")
            if field:
                select_cols.append(f"JSON_EXTRACT(parsed_data, '$.{field}') AS {m}_raw")
            elif meta["type"] == "count":
                select_cols.append(f"1 AS {m}")

        where_clauses = self._build_where(filters)

        return (
            f"SELECT {', '.join(select_cols)} "
            f"FROM log_entries "
            f"WHERE {' AND '.join(where_clauses)} "
            f"LIMIT 1000000"
        )

    def _build_where(self, filters: dict) -> list[str]:
        """Build WHERE clause list from filter dict."""
        clauses = ["1=1"]

        for key, cond in filters.items():
            if key == "log_time":
                if isinstance(cond, dict):
                    if "gte" in cond:
                        clauses.append(f"log_time >= '{cond['gte']}'")
                    if "gt" in cond:
                        clauses.append(f"log_time > '{cond['gt']}'")
                    if "lte" in cond:
                        clauses.append(f"log_time <= '{cond['lte']}'")
                    if "lt" in cond:
                        clauses.append(f"log_time < '{cond['lt']}'")
                else:
                    clauses.append(f"log_time = '{cond}'")
            elif key == "source_id":
                clauses.append(f"source_id = {int(cond)}")
            elif key == "log_type":
                if isinstance(cond, str) and "," in cond:
                    types = [f"'{t.strip()}'" for t in cond.split(",")]
                    clauses.append(f"log_type IN ({', '.join(types)})")
                else:
                    clauses.append(f"log_type = '{cond}'")
            else:
                # Dimension filter via JSON_EXTRACT
                path = DIMENSIONS_REGISTRY.get(key, {}).get("json_path")
                if path:
                    clauses.append(f"JSON_UNQUOTE(JSON_EXTRACT(parsed_data, '{path}')) = '{cond}'")

        return clauses


# ---------------------------------------------------------------------------
# Convenience helpers
# ---------------------------------------------------------------------------

def get_metrics_list() -> list[dict]:
    return [
        {"name": k, "label": v["label"], "type": v["type"]}
        for k, v in METRICS_REGISTRY.items()
    ]


def get_dimensions_list() -> list[dict]:
    return [
        {"name": k, "label": v["label"], "levels": v.get("levels")}
        for k, v in DIMENSIONS_REGISTRY.items()
    ]
