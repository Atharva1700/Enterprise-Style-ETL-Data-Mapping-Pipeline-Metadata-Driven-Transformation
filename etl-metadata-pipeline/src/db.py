"""
Minimal PostgreSQL helpers for loading transformed rows and lineage events.

Kept deliberately thin: the engine builds plain dicts, this module just knows
how to get them into Postgres. Swappable for another backend without touching
etl_engine.py's transformation logic.
"""
from __future__ import annotations

from typing import Any, Dict, List

import psycopg2
import psycopg2.extras


def get_connection(database_url: str):
    return psycopg2.connect(database_url)


def load_target_rows(conn, table: str, rows: List[Dict[str, Any]], run_id: str) -> int:
    """Upsert rows into the target table. Assumes `customer_id` is the primary key
    and every row dict's keys match column names (see sql/schema.sql)."""
    if not rows:
        return 0

    columns = list(rows[0].keys()) + ["etl_run_id"]
    placeholders = ", ".join(["%s"] * len(columns))
    col_list = ", ".join(columns)
    update_cols = ", ".join(f"{c} = EXCLUDED.{c}" for c in columns if c != "customer_id")

    sql = f"""
        INSERT INTO {table} ({col_list})
        VALUES ({placeholders})
        ON CONFLICT (customer_id) DO UPDATE SET {update_cols}
    """

    values = [tuple(r.get(c) for c in columns[:-1]) + (run_id,) for r in rows]

    with conn.cursor() as cur:
        psycopg2.extras.execute_batch(cur, sql, values)
    conn.commit()
    return len(rows)


def load_lineage_events(conn, events: List[dict]) -> int:
    if not events:
        return 0
    sql = """
        INSERT INTO etl_lineage_log
            (run_id, row_number, rule_id, source_field, target_field,
             transform, source_value, output_value, validation_status, validation_type)
        VALUES (%(run_id)s, %(row_number)s, %(rule_id)s, %(source_field)s, %(target_field)s,
                %(transform)s, %(source_value)s, %(output_value)s, %(validation_status)s, %(validation_type)s)
    """
    with conn.cursor() as cur:
        psycopg2.extras.execute_batch(cur, sql, events)
    conn.commit()
    return len(events)
