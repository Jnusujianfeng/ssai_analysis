"""ETL transformer chain -- clean, normalize, validate, and enrich log data.

Implements the chain-of-responsibility pattern: raw parsed data passes
through a sequence of transformers before being written to storage.
"""

import logging
import re
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Optional

import pandas as pd

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Domain types (mirrors backend LogEntry shape for use in the data layer)
# ---------------------------------------------------------------------------

class LogEntryData:
    """Lightweight log entry container for the data pipeline layer."""

    def __init__(
        self,
        source_id: int,
        log_type: str,
        raw_data: str,
        parsed_data: dict | None = None,
        log_time: datetime | None = None,
        batch_id: str | None = None,
    ):
        self.source_id = source_id
        self.log_type = log_type
        self.raw_data = raw_data
        self.parsed_data = parsed_data or {}
        self.log_time = log_time
        self.batch_id = batch_id


# ---------------------------------------------------------------------------
# Abstract Transformer
# ---------------------------------------------------------------------------

class Transformer(ABC):
    """Base transformer -- all transformers must implement transform()."""

    @abstractmethod
    def transform(self, entry: LogEntryData) -> LogEntryData:
        """Transform a single log entry in-place."""


# ---------------------------------------------------------------------------
# Built-in Transformers
# ---------------------------------------------------------------------------

class TimestampNormalizer(Transformer):
    """Normalize timestamps to UTC datetime."""

    TIMESTAMP_FORMATS = [
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S",
        "%Y/%m/%d %H:%M:%S",
        "%d/%b/%Y:%H:%M:%S",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S.%fZ",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S.%f%z",
    ]

    def transform(self, entry: LogEntryData) -> LogEntryData:
        ts = entry.parsed_data.get("timestamp") or entry.parsed_data.get("time")
        if not ts and not entry.log_time:
            entry.log_time = datetime.utcnow()
            return entry

        if isinstance(ts, datetime):
            entry.log_time = ts
        elif isinstance(ts, str):
            entry.log_time = self._parse(ts)
        elif entry.log_time is None:
            entry.log_time = datetime.utcnow()

        # Convert to naive UTC
        if entry.log_time and entry.log_time.tzinfo is not None:
            entry.log_time = entry.log_time.replace(tzinfo=None)

        return entry

    def _parse(self, ts_str: str) -> datetime:
        for fmt in self.TIMESTAMP_FORMATS:
            try:
                return datetime.strptime(ts_str.strip(), fmt)
            except ValueError:
                continue
        logger.warning("Could not parse timestamp: %s, using current time", ts_str)
        return datetime.utcnow()


class FieldExtractor(Transformer):
    """Extract key fields from parsed_data to the LogEntry top level."""

    FIELD_MAP = {
        "ssai_request": ["ad_slot_id", "device_type", "country", "status_code"],
        "impression": ["ad_slot_id", "device_type", "country"],
        "error": ["error_code", "ad_slot_id"],
    }

    def transform(self, entry: LogEntryData) -> LogEntryData:
        fields = self.FIELD_MAP.get(entry.log_type, [])
        for field in fields:
            if field in entry.parsed_data:
                setattr(entry, f"_{field}", entry.parsed_data[field])
        return entry


class DataValidator(Transformer):
    """Validate required fields, types, and null ratios."""

    VALIDATION_RULES = {
        "ssai_request": {
            "required": ["ad_slot_id", "status_code"],
            "types": {"status_code": int, "latency_ms": int, "bid_price": float},
        },
        "impression": {
            "required": ["ad_slot_id", "creative_id"],
            "types": {"impression_duration": int, "revenue": float},
        },
        "error": {
            "required": ["error_code"],
            "types": {},
        },
    }

    def transform(self, entry: LogEntryData) -> LogEntryData:
        rules = self.VALIDATION_RULES.get(entry.log_type)
        if not rules:
            return entry

        data = entry.parsed_data
        errors = []

        # Check required fields
        for field in rules["required"]:
            if field not in data or data[field] is None:
                errors.append(f"Missing required field: {field}")

        # Type coercion
        for field, expected_type in rules["types"].items():
            if field in data and data[field] is not None:
                try:
                    if not isinstance(data[field], expected_type):
                        data[field] = expected_type(data[field])
                except (ValueError, TypeError):
                    errors.append(f"Type error: {field} expected {expected_type.__name__}, got {type(data[field]).__name__}")

        data["_validation_errors"] = errors
        data["_valid"] = len(errors) == 0
        return entry


class DataEnricher(Transformer):
    """Add derived fields: country_full, device_group, time_period."""

    GEO_MAP = {
        "US": "United States", "CN": "China", "JP": "Japan",
        "GB": "United Kingdom", "DE": "Germany", "FR": "France",
        "IN": "India", "BR": "Brazil", "KR": "South Korea",
        "CA": "Canada", "AU": "Australia", "SG": "Singapore",
        "HK": "Hong Kong", "TW": "Taiwan", "NL": "Netherlands",
    }

    def transform(self, entry: LogEntryData) -> LogEntryData:
        data = entry.parsed_data

        # Country full name
        country = data.get("country")
        if country:
            data["country_full"] = self.GEO_MAP.get(country, country)

        # Device group
        device = data.get("device_type", "")
        if device.lower() in ("mobile", "tablet"):
            data["device_group"] = "mobile"
        elif device.lower() in ("desktop", "laptop"):
            data["device_group"] = "desktop"
        else:
            data["device_group"] = "other"

        # Time period
        if entry.log_time:
            hour = entry.log_time.hour
            if 6 <= hour < 12:
                data["time_period"] = "morning"
            elif 12 <= hour < 18:
                data["time_period"] = "afternoon"
            elif 18 <= hour < 24:
                data["time_period"] = "evening"
            else:
                data["time_period"] = "night"

        # Status category
        sc = data.get("status_code")
        if sc is not None:
            try:
                sc = int(sc)
                if sc < 200:
                    data["status_category"] = "info"
                elif sc < 300:
                    data["status_category"] = "success"
                elif sc < 400:
                    data["status_category"] = "redirect"
                elif sc < 500:
                    data["status_category"] = "client_error"
                else:
                    data["status_category"] = "server_error"
            except (ValueError, TypeError):
                pass

        return entry


class FieldMapper(Transformer):
    """Rename fields from source-specific names to canonical names."""

    def __init__(self, mapping: dict[str, str] | None = None):
        self.mapping = mapping or {
            "slot": "ad_slot_id",
            "slot_id": "ad_slot_id",
            "creative": "creative_id",
            "device": "device_type",
            "ip": "ip_address",
            "ts": "timestamp",
            "latency": "latency_ms",
            "bid": "bid_price",
        }

    def transform(self, entry: LogEntryData) -> LogEntryData:
        data = entry.parsed_data
        for src, dst in self.mapping.items():
            if src in data and dst not in data:
                data[dst] = data.pop(src)
        return entry


# ---------------------------------------------------------------------------
# Transformer Chain
# ---------------------------------------------------------------------------

class TransformerChain:
    """Ordered pipeline of transformers applied sequentially."""

    def __init__(self):
        self._transformers: list[Transformer] = []

    def add(self, transformer: Transformer) -> "TransformerChain":
        self._transformers.append(transformer)
        return self

    def extend(self, transformers: list[Transformer]) -> "TransformerChain":
        self._transformers.extend(transformers)
        return self

    def execute(self, entry: LogEntryData) -> LogEntryData:
        for transformer in self._transformers:
            try:
                entry = transformer.transform(entry)
            except Exception as e:
                logger.error("Transformer %s failed: %s", type(transformer).__name__, e)
                entry.parsed_data["_transform_error"] = str(e)
                break
        return entry

    def execute_batch(self, entries: list[LogEntryData]) -> list[LogEntryData]:
        return [self.execute(e) for e in entries]


# Default pipeline
def default_transformer_chain() -> TransformerChain:
    """Create the default transformer chain with all built-in transformers in order."""
    return (
        TransformerChain()
        .add(FieldMapper())
        .add(TimestampNormalizer())
        .add(FieldExtractor())
        .add(DataValidator())
        .add(DataEnricher())
    )
