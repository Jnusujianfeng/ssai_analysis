"""Schema validators for log data quality checks.

Provides field-level validation, type coercion, pattern matching,
range validation, and null-ratio monitoring.
"""

import logging
import re
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Individual field validation rule definition
# ---------------------------------------------------------------------------

FIELD_RULES: dict[str, list[dict]] = {
    "ssai_request": [
        {"name": "ad_slot_id", "type": "string", "required": True, "pattern": r"^slot_[a-zA-Z0-9]+$", "nullable": False},
        {"name": "creative_id", "type": "string", "required": True, "nullable": True},
        {"name": "device_type", "type": "string", "required": False, "nullable": True},
        {"name": "status_code", "type": "integer", "required": True, "range": [100, 599], "nullable": False},
        {"name": "latency_ms", "type": "integer", "required": False, "range": [0, 300000], "nullable": True},
        {"name": "bid_price", "type": "float", "required": False, "range": [0.0, 1_000_000.0], "nullable": True},
        {"name": "country", "type": "string", "required": False, "nullable": True, "max_length": 8},
    ],
    "impression": [
        {"name": "ad_slot_id", "type": "string", "required": True, "nullable": False},
        {"name": "creative_id", "type": "string", "required": True, "nullable": True},
        {"name": "device_type", "type": "string", "required": False, "nullable": True},
        {"name": "impression_duration", "type": "integer", "required": False, "range": [0, 86400], "nullable": True},
        {"name": "revenue", "type": "float", "required": False, "range": [0.0, 1_000_000.0], "nullable": True},
        {"name": "completed", "type": "boolean", "required": False, "nullable": True},
    ],
    "error": [
        {"name": "error_code", "type": "string", "required": True, "nullable": False},
        {"name": "ad_slot_id", "type": "string", "required": False, "nullable": True},
        {"name": "error_message", "type": "string", "required": False, "nullable": True, "max_length": 4096},
        {"name": "severity", "type": "string", "required": False, "nullable": True},
    ],
}


# ---------------------------------------------------------------------------
# SchemaValidator (DataFrame-level validations)
# ---------------------------------------------------------------------------

class SchemaValidator:
    """Validate log data against expected schemas."""

    def __init__(
        self,
        required_columns: list[str] | None = None,
        type_map: dict[str, type] | None = None,
        log_type: str | None = None,
    ):
        self.required_columns = required_columns or []
        self.type_map = type_map or {}
        self.log_type = log_type

    def validate(self, df: pd.DataFrame) -> dict[str, Any]:
        """Run validation checks and return a report dict."""
        issues: list[dict] = []

        # Check required columns
        missing = [c for c in self.required_columns if c not in df.columns]
        if missing:
            issues.append({"type": "missing_column", "columns": missing})

        # Check null ratios
        for col in df.columns:
            null_pct = df[col].isna().mean()
            if null_pct > 0.5:
                issues.append({"type": "high_null_ratio", "column": col, "ratio": float(null_pct)})
            elif null_pct > 0.3:
                issues.append({"type": "elevated_null_ratio", "column": col, "ratio": float(null_pct)})

        # Check types
        for col, expected_type in self.type_map.items():
            if col in df.columns:
                try:
                    expected_dtype = {
                        "datetime64[ns, UTC]": "datetime64",
                        "string": "object",
                        "int64": "int64",
                        "float64": "float64",
                    }.get(str(expected_type), str(expected_type))
                    if not pd.api.types.is_dtype_equal(df[col].dtype, expected_dtype):
                        issues.append({
                            "type": "type_mismatch",
                            "column": col,
                            "expected": str(expected_type),
                            "actual": str(df[col].dtype),
                        })
                except Exception:
                    pass

        return {
            "row_count": len(df),
            "column_count": len(df.columns),
            "issues": issues,
            "valid": len(issues) == 0,
        }


# ---------------------------------------------------------------------------
# FieldValidator (per-entry / per-row validations)
# ---------------------------------------------------------------------------

class FieldValidator:
    """Validate individual fields against rule definitions."""

    def __init__(self, log_type: str):
        self.rules = FIELD_RULES.get(log_type, [])

    def validate_entry(self, data: dict) -> tuple[bool, list[str]]:
        """Validate a single dict entry against field rules.

        Returns (is_valid, list_of_error_messages).
        """
        errors: list[str] = []

        for rule in self.rules:
            name = rule["name"]
            value = data.get(name)
            nullable = rule.get("nullable", True)

            # Required + not nullable
            if rule.get("required") and not nullable:
                if value is None or (isinstance(value, str) and value.strip() == ""):
                    errors.append(f"{name}: required field is empty")
                    continue

            if value is None:
                continue

            # Type check & coercion
            expected = rule["type"]
            coerced = self._coerce(value, expected)
            if coerced is None and expected != "null":
                errors.append(f"{name}: cannot coerce to {expected} (got {type(value).__name__}: {value})")
                continue
            data[name] = coerced

            # Pattern match
            if isinstance(coerced, str) and rule.get("pattern"):
                if not re.match(rule["pattern"], coerced):
                    errors.append(f"{name}: pattern mismatch (expected {rule['pattern']}, got {coerced})")

            # Range check
            if isinstance(coerced, (int, float)) and rule.get("range"):
                lo, hi = rule["range"]
                if not (lo <= coerced <= hi):
                    errors.append(f"{name}: value out of range [{lo}, {hi}] (got {coerced})")

            # Max length
            if isinstance(coerced, str) and rule.get("max_length"):
                if len(coerced) > rule["max_length"]:
                    errors.append(f"{name}: exceeds max length {rule['max_length']} (got {len(coerced)})")

        return len(errors) == 0, errors

    @staticmethod
    def _coerce(value: Any, expected_type: str) -> Any:
        """Attempt type coercion, returning None on failure."""
        try:
            if expected_type == "integer":
                return int(value)
            elif expected_type == "float":
                return float(value)
            elif expected_type == "string":
                return str(value) if not isinstance(value, str) else value
            elif expected_type == "boolean":
                if isinstance(value, bool):
                    return value
                if isinstance(value, str):
                    return value.lower() in ("true", "1", "yes")
                return bool(value)
            return value
        except (ValueError, TypeError, AttributeError):
            return None

    def validate_batch(self, entries: list[dict]) -> list[tuple[bool, list[str]]]:
        """Validate a batch of entries."""
        return [self.validate_entry(e) for e in entries]


# ---------------------------------------------------------------------------
# Convenience
# ---------------------------------------------------------------------------

def get_validator_for(log_type: str) -> FieldValidator:
    """Factory: return a FieldValidator for the given log type."""
    return FieldValidator(log_type)


def get_rules_for(log_type: str) -> list[dict]:
    """Get field rules for a log type."""
    return FIELD_RULES.get(log_type, [])
