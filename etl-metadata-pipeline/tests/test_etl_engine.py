import json
from pathlib import Path

from src.etl_engine import load_metadata, read_source_rows, transform_rows

FIXTURE_DIR = Path(__file__).resolve().parent.parent
METADATA_PATH = FIXTURE_DIR / "config" / "mapping_metadata.yaml"
SOURCE_PATH = FIXTURE_DIR / "sample_data" / "source_customers.csv"


def _run():
    metadata = load_metadata(str(METADATA_PATH))
    rows = read_source_rows(str(SOURCE_PATH))
    return transform_rows(metadata, rows, run_id="TEST_RUN")


def test_pipeline_produces_expected_row_count():
    output_rows, lineage, rejected_rows = _run()
    # 9 source rows, 1 fully-blank row should be rejected by ROW_001
    assert len(rejected_rows) == 1
    assert len(output_rows) == 8


def test_concat_full_name():
    output_rows, _, _ = _run()
    ada = next(r for r in output_rows if r["customer_id"] == "1001")
    assert ada["full_name"] == "Ada Lovelace"


def test_email_is_lowercased():
    output_rows, _, _ = _run()
    ada = next(r for r in output_rows if r["customer_id"] == "1001")
    assert ada["email"] == "ada.lovelace@example.com"


def test_date_format_normalizes_both_formats():
    output_rows, _, _ = _run()
    ada = next(r for r in output_rows if r["customer_id"] == "1001")  # 01/15/2022
    alan = next(r for r in output_rows if r["customer_id"] == "1002")  # 2021-11-03
    assert ada["signup_date"] == "2022-01-15"
    assert alan["signup_date"] == "2021-11-03"


def test_invalid_revenue_falls_back_to_default_and_is_flagged_in_lineage():
    output_rows, lineage, _ = _run()
    margaret = next(r for r in output_rows if r["customer_id"] == "1005")  # revenue = "not_a_number"
    assert margaret["annual_revenue"] == 0  # default_on_null applied after TransformError
    failing_events = [
        e for e in lineage.events
        if e.rule_id == "MAP_005" and e.row_number == 5
    ]
    assert failing_events[0].error is not None


def test_unknown_country_maps_to_default():
    output_rows, _, _ = _run()
    hedy = next(r for r in output_rows if r["customer_id"] == "1009")  # country = "AT", not in lookup
    assert hedy["country_code"] == "UNK"


def test_revenue_out_of_range_flagged_failed_in_lineage():
    _, lineage, _ = _run()
    # Linus Torvalds row (row 7) has revenue 99999999999, exceeds max in validation
    linus_events = [e for e in lineage.events if e.rule_id == "MAP_005" and e.row_number == 7]
    assert linus_events[0].validation_status == "FAILED"


def test_lineage_written_to_jsonl(tmp_path):
    output_rows, lineage, _ = _run()
    out_file = tmp_path / "lineage_log.jsonl"
    lineage.write_jsonl(str(out_file))
    lines = out_file.read_text().strip().split("\n")
    assert len(lines) == len(lineage.events)
    first = json.loads(lines[0])
    assert {"run_id", "rule_id", "target_field", "transform", "validation_status"} <= first.keys()
