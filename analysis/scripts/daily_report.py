"""Daily SSAI analysis report generator."""

import pandas as pd
from datetime import datetime, timedelta


def generate_daily_summary(df: pd.DataFrame, date: str | None = None) -> dict:
    """Generate a daily summary report from log data.

    Args:
        df: DataFrame containing SSAI log entries
        date: Date string in YYYY-MM-DD format (default: yesterday)

    Returns:
        Dict with summary statistics
    """
    target_date = date or (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    day_df = df[df["timestamp"].dt.strftime("%Y-%m-%d") == target_date]

    summary = {
        "date": target_date,
        "total_requests": len(day_df),
        "unique_slots": day_df["ad_slot_id"].nunique() if "ad_slot_id" in day_df.columns else 0,
        "unique_creatives": day_df["creative_id"].nunique() if "creative_id" in day_df.columns else 0,
        "avg_latency_ms": float(day_df["latency_ms"].mean()) if "latency_ms" in day_df.columns else 0,
        "status_distribution": day_df["status_code"].value_counts().to_dict() if "status_code" in day_df.columns else {},
        "device_breakdown": day_df["device_type"].value_counts().to_dict() if "device_type" in day_df.columns else {},
        "geo_breakdown": day_df["country"].value_counts().to_dict() if "country" in day_df.columns else {},
    }

    return summary
