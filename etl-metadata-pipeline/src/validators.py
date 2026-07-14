"""
Registry of validation functions used by the metadata-driven ETL engine.

Every function has the signature:

    fn(value, spec: dict) -> tuple[bool, str | None]

Returns (passed, reason). `reason` is None when passed is True.
`spec` is the `validation:` mapping from the YAML rule (minus the `type` key).
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict, Optional, Tuple


def not_null(value: Any, spec: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return False, "value is null/empty"
    return True, None


def regex(value: Any, spec: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    if value is None:
        return False, "value is null"
    pattern = spec["pattern"]
    if re.match(pattern, str(value)):
        return True, None
    return False, f"value {value!r} does not match pattern {pattern!r}"


def range_check(value: Any, spec: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    if value is None:
        return True, None  # nulls are handled by not_null / required separately
    try:
        num = float(value)
    except (TypeError, ValueError):
        return False, f"value {value!r} is not numeric"
    lo = spec.get("min")
    hi = spec.get("max")
    if lo is not None and num < lo:
        return False, f"value {num} below minimum {lo}"
    if hi is not None and num > hi:
        return False, f"value {num} above maximum {hi}"
    return True, None


def date_range(value: Any, spec: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    if value is None:
        return True, None
    fmt = spec.get("format", "%Y-%m-%d")
    try:
        dt = datetime.strptime(str(value), fmt)
    except ValueError:
        return False, f"value {value!r} is not a valid date in format {fmt}"
    lo = spec.get("min")
    hi = spec.get("max")
    if lo and dt < datetime.strptime(lo, fmt):
        return False, f"date {value} earlier than minimum {lo}"
    if hi and dt > datetime.strptime(hi, fmt):
        return False, f"date {value} later than maximum {hi}"
    return True, None


def allowed_values(value: Any, spec: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    if value is None:
        return True, None
    values = spec.get("values", [])
    if value in values:
        return True, None
    return False, f"value {value!r} not in allowed set {values}"


VALIDATION_REGISTRY = {
    "not_null": not_null,
    "regex": regex,
    "range": range_check,
    "date_range": date_range,
    "allowed_values": allowed_values,
}
