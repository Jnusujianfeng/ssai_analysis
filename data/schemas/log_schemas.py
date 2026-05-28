"""Standardized log schemas and parser registry for SSAI data.

Provides:
- Column schemas for each log type (ssai_request, impression, error)
- A parser registry with built-in parsers
- Dimension definitions for multi-dimensional analysis
"""

import json
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Schema definitions
# ---------------------------------------------------------------------------

SSAI_REQUEST_SCHEMA = {
    "required_columns": [
        "timestamp", "ad_slot_id", "creative_id",
        "device_type", "status_code", "latency_ms",
    ],
    "optional_columns": [
        "user_agent", "referrer", "country", "region", "city",
        "os_type", "browser", "device_model", "bid_price",
    ],
    "type_map": {
        "timestamp": "datetime64[ns, UTC]",
        "ad_slot_id": "string",
        "creative_id": "string",
        "latency_ms": "int64",
        "status_code": "int64",
        "bid_price": "float64",
    },
}

SSAI_IMPRESSION_SCHEMA = {
    "required_columns": [
        "timestamp", "impression_id", "creative_id",
        "ad_slot_id", "device_type",
    ],
    "optional_columns": [
        "country", "region", "os_type", "browser", "bid_price",
        "impression_duration", "completed", "revenue",
    ],
    "type_map": {
        "timestamp": "datetime64[ns, UTC]",
        "impression_id": "string",
        "bid_price": "float64",
        "impression_duration": "int64",
        "revenue": "float64",
    },
}

SSAI_ERROR_SCHEMA = {
    "required_columns": [
        "timestamp", "error_code", "error_message",
    ],
    "optional_columns": [
        "ad_slot_id", "stack_trace", "source_component", "severity",
    ],
    "type_map": {
        "timestamp": "datetime64[ns, UTC]",
        "error_code": "string",
    },
}

# Map log_type to schema
SCHEMA_MAP = {
    "ssai_request": SSAI_REQUEST_SCHEMA,
    "impression": SSAI_IMPRESSION_SCHEMA,
    "error": SSAI_ERROR_SCHEMA,
}

# ---------------------------------------------------------------------------
# Dimension definitions
# ---------------------------------------------------------------------------

DIMENSION_DEFS: dict[str, dict] = {
    "time": {"label": "Time", "levels": ["hour", "day", "week", "month"]},
    "device_type": {"label": "Device Type", "values": ["desktop", "mobile", "tablet", "tv", "other"]},
    "country": {"label": "Country"},
    "region": {"label": "Region"},
    "ad_slot_id": {"label": "Ad Slot"},
    "creative_id": {"label": "Creative"},
    "status_code": {"label": "Status Code"},
    "error_code": {"label": "Error Code"},
    "os_type": {"label": "OS Type"},
    "browser": {"label": "Browser"},
    "device_group": {"label": "Device Group", "values": ["mobile", "desktop", "other"]},
    "time_period": {"label": "Time Period", "values": ["morning", "afternoon", "evening", "night"]},
    "status_category": {"label": "Status Category"},
}

# ---------------------------------------------------------------------------
# ParseResult
# ---------------------------------------------------------------------------

@dataclass
class ParseResult:
    """Result of parsing a single raw log line."""
    success: bool
    parsed_data: Optional[dict] = None
    log_time: Optional[datetime] = None
    log_type: str = ""
    error_message: Optional[str] = None
    raw_data: str = ""


# ---------------------------------------------------------------------------
# Base Parser
# ---------------------------------------------------------------------------

class BaseParser(ABC):
    """Abstract base for all log parsers."""

    @property
    @abstractmethod
    def log_type(self) -> str:
        ...

    @abstractmethod
    def parse(self, raw_data: str, **kwargs) -> ParseResult:
        ...


# ---------------------------------------------------------------------------
# Parser Registry (singleton + decorator)
# ---------------------------------------------------------------------------

class ParserRegistry:
    """Registry mapping log_type strings to parser classes."""

    _parsers: dict[str, type[BaseParser]] = {}

    @classmethod
    def register(cls, log_type: str, parser_cls: type[BaseParser]):
        cls._parsers[log_type] = parser_cls

    @classmethod
    def get(cls, log_type: str) -> BaseParser:
        parser_cls = cls._parsers.get(log_type)
        if not parser_cls:
            raise ValueError(
                f"Unknown log type: '{log_type}'. "
                f"Available: {list(cls._parsers.keys())}"
            )
        return parser_cls()

    @classmethod
    def list_types(cls) -> list[str]:
        return list(cls._parsers.keys())


def register_parser(log_type: str):
    """Decorator: register a parser class for the given log type."""
    def wrapper(cls):
        ParserRegistry.register(log_type, cls)
        return cls
    return wrapper


# ---------------------------------------------------------------------------
# Built-in parsers
# ---------------------------------------------------------------------------

@register_parser("ssai_request")
class SSAIRequestParser(BaseParser):
    """Parse SSAI ad request logs.

    Expected format (pipe-delimited):
        2026-05-28 10:00:00.123 | REQ | slot_123 | creative_456 | mobile | 200 | 45 | US | 0.50

    Fields: timestamp | type | ad_slot_id | creative_id | device_type
            | status_code | latency_ms | country (opt) | bid_price (opt)
    """

    @property
    def log_type(self) -> str:
        return "ssai_request"

    def parse(self, raw_data: str, **kwargs) -> ParseResult:
        try:
            parts = [p.strip() for p in raw_data.split("|")]
            if len(parts) < 7:
                return ParseResult(
                    success=False,
                    raw_data=raw_data,
                    error_message=f"Expected >=7 pipe-delimited fields, got {len(parts)}",
                )

            timestamp_str = parts[0]
            log_time = self._parse_timestamp(timestamp_str)

            parsed = {
                "ad_slot_id": parts[2],
                "creative_id": parts[3],
                "device_type": parts[4],
                "status_code": int(parts[5]),
                "latency_ms": int(parts[6]),
                "country": parts[7] if len(parts) > 7 and parts[7] else None,
                "bid_price": float(parts[8]) if len(parts) > 8 and parts[8] else None,
            }

            return ParseResult(
                success=True,
                parsed_data=parsed,
                log_time=log_time,
                log_type=self.log_type,
                raw_data=raw_data,
            )
        except (ValueError, IndexError) as e:
            return ParseResult(
                success=False,
                raw_data=raw_data,
                error_message=f"ssai_request parse error: {e}",
            )

    def _parse_timestamp(self, ts: str) -> datetime:
        formats = [
            "%Y-%m-%d %H:%M:%S.%f",
            "%Y-%m-%d %H:%M:%S",
            "%Y/%m/%d %H:%M:%S",
            "%d/%b/%Y:%H:%M:%S",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%dT%H:%M:%S.%fZ",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(ts.strip(), fmt)
            except ValueError:
                continue
        raise ValueError(f"Cannot parse timestamp: {ts}")


@register_parser("impression")
class ImpressionParser(BaseParser):
    """Parse impression (ad display) logs.

    Expected format (JSON):
        {"time":"...", "type":"impression", "slot":"slot_123",
         "creative":"creative_456", "device":"mobile", "country":"US",
         "duration":30, "completed":true, "revenue":0.05}
    """

    FIELD_MAP = {
        "slot": "ad_slot_id",
        "creative": "creative_id",
        "device": "device_type",
        "duration": "impression_duration",
    }

    @property
    def log_type(self) -> str:
        return "impression"

    def parse(self, raw_data: str, **kwargs) -> ParseResult:
        try:
            data = json.loads(raw_data)

            # Map non-standard keys
            for src, dst in self.FIELD_MAP.items():
                if src in data and dst not in data:
                    data[dst] = data.pop(src)

            ts = data.get("time") or data.get("timestamp", "")
            log_time = self._parse_timestamp(ts)

            parsed = {
                "ad_slot_id": data.get("ad_slot_id"),
                "creative_id": data.get("creative_id"),
                "device_type": data.get("device_type"),
                "country": data.get("country"),
                "impression_duration": data.get("impression_duration") or data.get("duration"),
                "completed": data.get("completed", False),
                "revenue": data.get("revenue"),
                "bid_price": data.get("bid_price"),
            }

            return ParseResult(
                success=True,
                parsed_data=parsed,
                log_time=log_time,
                log_type=self.log_type,
                raw_data=raw_data,
            )
        except (json.JSONDecodeError, ValueError) as e:
            return ParseResult(
                success=False,
                raw_data=raw_data,
                error_message=f"impression parse error: {e}",
            )

    def _parse_timestamp(self, ts: str) -> datetime:
        if not ts:
            return datetime.utcnow()
        formats = [
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%dT%H:%M:%S.%fZ",
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M:%S.%f",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(ts.strip(), fmt)
            except ValueError:
                continue
        raise ValueError(f"Cannot parse impression timestamp: {ts}")


@register_parser("error")
class ErrorLogParser(BaseParser):
    """Parse SSAI error logs.

    Expected format (pipe-delimited):
        2026-05-28 10:00:05.678 | ERROR | timeout | slot_123 | connection timeout after 5000ms

    Fields: timestamp | ERROR | error_code | ad_slot_id (opt) | error_message (opt)
    """

    CRITICAL_CODES = {"fatal", "crash", "data_loss"}
    WARNING_CODES = {"timeout", "retry", "degraded"}

    @property
    def log_type(self) -> str:
        return "error"

    def parse(self, raw_data: str, **kwargs) -> ParseResult:
        try:
            parts = [p.strip() for p in raw_data.split("|")]
            if len(parts) < 3:
                return ParseResult(
                    success=False,
                    raw_data=raw_data,
                    error_message=f"Error log has too few fields: {len(parts)}",
                )

            log_time = self._parse_timestamp(parts[0])
            error_code = parts[2]

            parsed = {
                "error_code": error_code,
                "ad_slot_id": parts[3] if len(parts) > 3 and parts[3] else None,
                "error_message": "|".join(parts[4:]).strip() if len(parts) > 4 else None,
                "severity": self._classify(error_code),
            }

            return ParseResult(
                success=True,
                parsed_data=parsed,
                log_time=log_time,
                log_type=self.log_type,
                raw_data=raw_data,
            )
        except Exception as e:
            return ParseResult(
                success=False,
                raw_data=raw_data,
                error_message=f"error log parse error: {e}",
            )

    def _classify(self, code: str) -> str:
        lower = code.lower()
        if lower in self.CRITICAL_CODES:
            return "critical"
        elif lower in self.WARNING_CODES:
            return "warning"
        return "info"

    def _parse_timestamp(self, ts: str) -> datetime:
        formats = [
            "%Y-%m-%d %H:%M:%S.%f",
            "%Y-%m-%d %H:%M:%S",
            "%Y/%m/%d %H:%M:%S",
            "%d/%b/%Y:%H:%M:%S",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(ts.strip(), fmt)
            except ValueError:
                continue
        return datetime.utcnow()


# ---------------------------------------------------------------------------
# Custom parser example (extendable)
# ---------------------------------------------------------------------------

@register_parser("custom")
class CustomParser(BaseParser):
    """Placeholder custom parser -- users can extend this."""

    @property
    def log_type(self) -> str:
        return "custom"

    def parse(self, raw_data: str, **kwargs) -> ParseResult:
        return ParseResult(
            success=True,
            parsed_data={"raw": raw_data},
            log_time=datetime.utcnow(),
            log_type="custom",
            raw_data=raw_data,
        )
