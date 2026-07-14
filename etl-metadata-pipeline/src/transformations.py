"""
Registry of transformation functions used by the metadata-driven ETL engine.

Every function has the signature:

    fn(value, params: dict) -> Any

`value` is whatever the engine extracted for this rule's `source_field`:
  - a single scalar, if `source_field` in the metadata was a single string
  - a list of scalars (in declared order), if `source_field` was a YAML list

The engine looks these up purely by name (the `transform:` key in the YAML),
so adding a new transform means adding one function + one registry entry —
no changes anywhere else.
"""
from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Union


class TransformError(Exception):
    """Raised when a transform cannot be applied to the given value."""


def _as_list(value: Union[Any, List[Any]]) -> List[Any]:
    return value if isinstance(value, list) else [value]


def passthrough(value: Any, params: Dict[str, Any]) -> Any:
    """Return the source value unchanged."""
    return value


def concat(value: Any, params: Dict[str, Any]) -> str:
    """Join a list of source values with a separator, optionally trimming each part."""
    parts = _as_list(value)
    sep = params.get("separator", " ")
    trim = params.get("trim", False)
    cleaned = []
    for p in parts:
        s = "" if p is None else str(p)
        if trim:
            s = s.strip()
        cleaned.append(s)
    result = sep.join(c for c in cleaned if c != "")
    return result if result else None


def lowercase(value: Any, params: Dict[str, Any]) -> Any:
    if value is None:
        return None
    return str(value).strip().lower()


def uppercase(value: Any, params: Dict[str, Any]) -> Any:
    if value is None:
        return None
    return str(value).strip().upper()


def cast_decimal(value: Any, params: Dict[str, Any]) -> Any:
    """Cast to a decimal with the given precision. Non-numeric input -> raises TransformError."""
    if value is None or str(value).strip() == "":
        return None
    precision = params.get("precision", 2)
    try:
        d = Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise TransformError(f"cannot cast {value!r} to decimal") from exc
    return float(round(d, precision))


def cast_int(value: Any, params: Dict[str, Any]) -> Any:
    if value is None or str(value).strip() == "":
        return None
    try:
        return int(float(str(value).strip()))
    except ValueError as exc:
        raise TransformError(f"cannot cast {value!r} to int") from exc


def date_format(value: Any, params: Dict[str, Any]) -> Any:
    """Parse using any of `input_formats` and re-emit using `output_format`."""
    if value is None or str(value).strip() == "":
        return None
    input_formats = params.get("input_formats", ["%Y-%m-%d"])
    output_format = params.get("output_format", "%Y-%m-%d")
    raw = str(value).strip()
    for fmt in input_formats:
        try:
            dt = datetime.strptime(raw, fmt)
            return dt.strftime(output_format)
        except ValueError:
            continue
    raise TransformError(f"date {raw!r} does not match any of {input_formats}")


def lookup(value: Any, params: Dict[str, Any], *, lookup_tables: Dict[str, Dict[str, str]]) -> Any:
    """Map a raw code to a canonical value using a named lookup table from the metadata."""
    table_name = params["lookup_table"]
    table = lookup_tables.get(table_name, {})
    key = "" if value is None else str(value).strip()
    if key in table:
        return table[key]
    return table.get("default")


def strip_whitespace(value: Any, params: Dict[str, Any]) -> Any:
    if value is None:
        return None
    return str(value).strip()


def regex_extract(value: Any, params: Dict[str, Any]) -> Any:
    if value is None:
        return None
    pattern = params["pattern"]
    group = params.get("group", 0)
    m = re.search(pattern, str(value))
    if not m:
        return None
    return m.group(group)


# Functions that need extra engine-provided context (like lookup_tables) are
# wrapped by the engine at call time; everything else is called directly.
TRANSFORM_REGISTRY = {
    "passthrough": passthrough,
    "concat": concat,
    "lowercase": lowercase,
    "uppercase": uppercase,
    "cast_decimal": cast_decimal,
    "cast_int": cast_int,
    "date_format": date_format,
    "strip_whitespace": strip_whitespace,
    "regex_extract": regex_extract,
    "lookup": lookup,  # special-cased in engine (needs lookup_tables)
}
