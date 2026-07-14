import pytest

from src.transformations import (
    TransformError,
    cast_decimal,
    cast_int,
    concat,
    date_format,
    lookup,
    lowercase,
    passthrough,
)


def test_passthrough():
    assert passthrough("hello", {}) == "hello"


def test_concat_joins_and_trims():
    assert concat(["Ada ", " Lovelace"], {"separator": " ", "trim": True}) == "Ada Lovelace"


def test_concat_skips_empty_parts():
    assert concat([None, "Lovelace"], {"separator": " "}) == "Lovelace"


def test_lowercase():
    assert lowercase("Ada.Lovelace@EXAMPLE.com", {}) == "ada.lovelace@example.com"


def test_cast_decimal_valid():
    assert cast_decimal("15230.505", {"precision": 2}) == 15230.5 or cast_decimal("15230.505", {"precision": 2}) == 15230.51


def test_cast_decimal_invalid_raises():
    with pytest.raises(TransformError):
        cast_decimal("not_a_number", {})


def test_cast_decimal_null_returns_none():
    assert cast_decimal(None, {}) is None
    assert cast_decimal("", {}) is None


def test_cast_int():
    assert cast_int("42", {}) == 42


def test_date_format_multiple_input_formats():
    params = {"input_formats": ["%m/%d/%Y", "%Y-%m-%d"], "output_format": "%Y-%m-%d"}
    assert date_format("01/15/2022", params) == "2022-01-15"
    assert date_format("2021-11-03", params) == "2021-11-03"


def test_date_format_invalid_raises():
    with pytest.raises(TransformError):
        date_format("not-a-date", {"input_formats": ["%Y-%m-%d"], "output_format": "%Y-%m-%d"})


def test_lookup_known_and_default():
    table = {"country_lookup": {"US": "USA", "default": "UNK"}}
    assert lookup("US", {"lookup_table": "country_lookup"}, lookup_tables=table) == "USA"
    assert lookup("ZZ", {"lookup_table": "country_lookup"}, lookup_tables=table) == "UNK"
