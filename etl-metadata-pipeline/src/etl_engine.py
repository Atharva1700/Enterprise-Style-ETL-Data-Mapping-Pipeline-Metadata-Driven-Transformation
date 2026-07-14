"""
Metadata-driven ETL engine.

This module contains NO knowledge of what "customer_id" or "annual_revenue"
mean. Everything field-specific lives in config/mapping_metadata.yaml. This
file only knows how to:

    1. read a mapping metadata document
    2. extract rows from the declared source
    3. for each field mapping, pull the source value(s), run the declared
       transform, run the declared validation, and record a lineage event
    4. apply row-level rules
    5. optionally load the result + lineage into Postgres
    6. always write the transformed output and lineage log to disk

Run standalone:

    python -m src.etl_engine \
        --metadata config/mapping_metadata.yaml \
        --source sample_data/source_customers.csv \
        --database-url postgresql://user:pass@host/db   # optional
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from .lineage import LineageLog
from .transformations import TRANSFORM_REGISTRY, TransformError
from .validators import VALIDATION_REGISTRY


def load_metadata(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def read_source_rows(path: str) -> List[Dict[str, str]]:
    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return [row for row in reader]


def _extract_source_value(row: Dict[str, str], source_field):
    """source_field may be a single column name or a list of column names."""
    if isinstance(source_field, list):
        return [row.get(col) for col in source_field]
    val = row.get(source_field)
    if val is not None and val.strip() == "":
        return None
    return val


def _run_transform(name: str, value: Any, params: Dict[str, Any], lookup_tables: Dict[str, Any]) -> Any:
    fn = TRANSFORM_REGISTRY.get(name)
    if fn is None:
        raise TransformError(f"unknown transform '{name}' — is it registered in transformations.py?")
    if name == "lookup":
        return fn(value, params, lookup_tables=lookup_tables)
    return fn(value, params)


def _run_validation(spec: Optional[Dict[str, Any]], value: Any):
    """Returns (status, validation_type, reason)."""
    if not spec:
        return "SKIPPED", None, None
    vtype = spec.get("type")
    fn = VALIDATION_REGISTRY.get(vtype)
    if fn is None:
        return "SKIPPED", vtype, f"unknown validation type '{vtype}'"
    passed, reason = fn(value, {k: v for k, v in spec.items() if k != "type"})
    return ("PASSED" if passed else "FAILED"), vtype, reason


def transform_rows(metadata: Dict[str, Any], source_rows: List[Dict[str, str]], run_id: str):
    """Apply all field mappings + row rules. Returns (output_rows, lineage_log, rejected_rows)."""
    lineage = LineageLog(run_id=run_id)
    lookup_tables = metadata.get("lookup_tables", {})
    field_mappings = metadata["field_mappings"]
    row_rules = metadata.get("row_rules", [])

    output_rows: List[Dict[str, Any]] = []
    rejected_rows: List[Dict[str, Any]] = []

    for row_number, source_row in enumerate(source_rows, start=1):
        target_row: Dict[str, Any] = {}

        for rule in field_mappings:
            rule_id = rule["rule_id"]
            target_field = rule["target_field"]
            source_field = rule["source_field"]
            transform_name = rule.get("transform", "passthrough")
            transform_params = rule.get("transform_params", {})
            default_on_null = rule.get("default_on_null")
            validation_spec = rule.get("validation")

            raw_value = _extract_source_value(source_row, source_field)
            source_field_label = (
                ", ".join(source_field) if isinstance(source_field, list) else source_field
            )

            error_msg = None
            try:
                output_value = _run_transform(transform_name, raw_value, transform_params, lookup_tables)
            except TransformError as exc:
                output_value = default_on_null
                error_msg = str(exc)

            if output_value is None and default_on_null is not None:
                output_value = default_on_null

            status, vtype, reason = _run_validation(validation_spec, output_value)
            if reason and not error_msg:
                error_msg = reason

            lineage.record(
                row_number=row_number,
                rule_id=rule_id,
                source_field=source_field_label,
                target_field=target_field,
                transform=transform_name,
                source_value=raw_value,
                output_value=output_value,
                validation_status=status,
                validation_type=vtype,
                error=error_msg,
            )

            target_row[target_field] = output_value

        # --- row-level rules ---
        rejected = False
        for rr in row_rules:
            if rr.get("type") == "reject_if_all_null":
                fields = rr.get("fields", [])
                if all(target_row.get(f) in (None, "") for f in fields):
                    rejected = True

        if rejected:
            rejected_rows.append({"row_number": row_number, "row": target_row})
        else:
            output_rows.append(target_row)

    return output_rows, lineage, rejected_rows


def write_output_csv(rows: List[Dict[str, Any]], path: str) -> None:
    if not rows:
        Path(path).write_text("")
        return
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys())
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def run_pipeline(metadata_path: str, source_path: str, database_url: Optional[str] = None,
                  output_dir: str = "lineage_output"):
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    metadata = load_metadata(metadata_path)
    source_rows = read_source_rows(source_path)

    output_rows, lineage, rejected_rows = transform_rows(metadata, source_rows, run_id)

    lineage_path = str(Path(output_dir) / "lineage_log.jsonl")
    output_csv_path = str(Path(output_dir) / "transformed_output.csv")
    rejects_path = str(Path(output_dir) / "rejected_rows.json")

    lineage.write_jsonl(lineage_path)
    write_output_csv(output_rows, output_csv_path)
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    Path(rejects_path).write_text(json.dumps(rejected_rows, indent=2, default=str))

    print(f"[{run_id}] source rows: {len(source_rows)}  loaded: {len(output_rows)}  rejected: {len(rejected_rows)}")
    print(f"[{run_id}] lineage events: {len(lineage.events)}  -> {lineage_path}")
    failed = [e for e in lineage.events if e.validation_status == "FAILED"]
    if failed:
        print(f"[{run_id}] WARNING: {len(failed)} validation failures. See lineage log (validation_status=FAILED).")

    if database_url:
        from . import db  # imported lazily so a dry run never needs psycopg2

        conn = db.get_connection(database_url)
        try:
            n_loaded = db.load_target_rows(conn, metadata["target"]["table"], output_rows, run_id)
            n_events = db.load_lineage_events(conn, [
                {**e.__dict__, "source_value": str(e.source_value), "output_value": str(e.output_value)}
                for e in lineage.events
            ])
            print(f"[{run_id}] Postgres load complete: {n_loaded} target rows, {n_events} lineage events.")
        finally:
            conn.close()
    else:
        print(f"[{run_id}] Dry run (no --database-url): skipped Postgres load. "
              f"Transformed output written to {output_csv_path}.")

    return output_rows, lineage


def main():
    parser = argparse.ArgumentParser(description="Metadata-driven ETL engine")
    parser.add_argument("--metadata", required=True, help="Path to mapping metadata YAML")
    parser.add_argument("--source", required=True, help="Path to source CSV file")
    parser.add_argument("--database-url", default=None, help="Postgres connection string (omit for dry run)")
    parser.add_argument("--output-dir", default="lineage_output", help="Where to write lineage/output files")
    args = parser.parse_args()

    run_pipeline(args.metadata, args.source, args.database_url, args.output_dir)


if __name__ == "__main__":
    sys.exit(main())
