"""Core SSAI analysis metrics definitions."""

from dataclasses import dataclass
from typing import Callable

import pandas as pd


@dataclass
class MetricDefinition:
    """Definition of an analysis metric."""
    name: str
    label: str
    description: str
    aggregation: str  # count, sum, avg, distinct, p95, p99
    field: str | None = None
    filter_expr: str | None = None


# Standard metrics for SSAI log analysis
CORE_METRICS = [
    MetricDefinition("total_requests", "Total Requests", "Total number of ad requests", "count", "request_id"),
    MetricDefinition("total_impressions", "Total Impressions", "Total number of ad impressions", "count", "impression_id"),
    MetricDefinition("fill_rate", "Fill Rate", "Impressions / Requests ratio", "avg", None),
    MetricDefinition("avg_latency", "Avg Latency (ms)", "Average request latency", "avg", "latency_ms"),
    MetricDefinition("p95_latency", "P95 Latency (ms)", "95th percentile latency", "p95", "latency_ms"),
    MetricDefinition("error_rate", "Error Rate", "Percentage of errored requests", "avg", None),
    MetricDefinition("total_bid_price", "Total Bid Price", "Sum of bid prices", "sum", "bid_price"),
    MetricDefinition("avg_bid_price", "Avg Bid Price", "Average bid price", "avg", "bid_price"),
    MetricDefinition("unique_devices", "Unique Devices", "Count of distinct devices", "distinct", "device_type"),
    MetricDefinition("unique_creatives", "Unique Creatives", "Count of distinct creatives", "distinct", "creative_id"),
]


def compute_metric(metric: MetricDefinition, df: pd.DataFrame) -> float:
    """Compute a single metric value from a DataFrame."""
    if metric.name == "fill_rate":
        if "impression_id" in df.columns and "request_id" in df.columns:
            return len(df["impression_id"].dropna()) / max(len(df["request_id"]), 1)
        return 0.0

    if metric.name == "error_rate":
        if "status_code" in df.columns:
            return (df["status_code"] >= 400).mean()
        return 0.0

    if metric.aggregation == "count":
        return float(len(df))
    elif metric.aggregation == "sum":
        return float(df[metric.field].sum()) if metric.field and metric.field in df.columns else 0.0
    elif metric.aggregation == "avg":
        return float(df[metric.field].mean()) if metric.field and metric.field in df.columns else 0.0
    elif metric.aggregation == "distinct":
        return int(df[metric.field].nunique()) if metric.field and metric.field in df.columns else 0
    elif metric.aggregation == "p95":
        return float(df[metric.field].quantile(0.95)) if metric.field and metric.field in df.columns else 0.0

    return 0.0
