from src.validators import allowed_values, date_range, not_null, range_check, regex


def test_not_null():
    assert not_null("x", {})[0] is True
    assert not_null(None, {})[0] is False
    assert not_null("", {})[0] is False


def test_regex_email():
    spec = {"pattern": r"^[^@\s]+@[^@\s]+\.[^@\s]+$"}
    assert regex("a@b.com", spec)[0] is True
    assert regex("not-an-email", spec)[0] is False


def test_range_check():
    spec = {"min": 0, "max": 100}
    assert range_check(50, spec)[0] is True
    assert range_check(-1, spec)[0] is False
    assert range_check(101, spec)[0] is False
    assert range_check(None, spec)[0] is True  # nulls pass range, handled separately


def test_range_check_non_numeric():
    ok, reason = range_check("abc", {"min": 0})
    assert ok is False
    assert "not numeric" in reason


def test_date_range():
    spec = {"min": "2000-01-01", "max": "2100-01-01"}
    assert date_range("2022-01-15", spec)[0] is True
    assert date_range("1999-01-01", spec)[0] is False


def test_allowed_values():
    spec = {"values": ["USA", "GBR"]}
    assert allowed_values("USA", spec)[0] is True
    assert allowed_values("XXX", spec)[0] is False
