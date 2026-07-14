# Metadata-Driven ETL & Data Mapping Pipeline

A small but "real" ETL engine built around the design philosophy behind enterprise
mapping tools like Informatica PowerCenter, Ab Initio, and Talend: **the
transformation logic is not hardcoded in Python — it's declared as metadata**
(field mappings, transformation rules, validation constraints, lookups) and a
generic engine interprets that metadata at runtime.

This is a learning/portfolio project that demonstrates the *pattern*, not a
claim of hands-on experience with any licensed enterprise ETL product.

## Why metadata-driven?

In hand-written scripts, the mapping between `source.field` and `target.field`,
and the business rule that transforms one into the other, is buried inside
imperative code. Change the rule → change the code → redeploy.

In enterprise-style ETL tools, that mapping is a **first-class, inspectable
artifact**. Analysts and engineers can look at one YAML/XML file and answer
"where does `dim_customers.email` come from, and what happens to it on the way?"
without reading a line of Python. That artifact is also what powers **data
lineage** — the ability to trace any output field back to its exact source
column and transformation rule.

This project reproduces that separation:

```
config/mapping_metadata.yaml   ← the "mapping" (declarative, edited by anyone)
src/etl_engine.py              ← the generic engine (interprets the mapping)
src/transformations.py         ← a small library of reusable transform functions
src/validators.py              ← reusable validation rules
src/lineage.py                 ← lineage capture — one record per output field
lineage_output/lineage_log.jsonl  ← generated lineage trace (one line per field, per row)
```

Adding a new business rule means **editing YAML**, not writing new Python.

## Project structure

```
etl-metadata-pipeline/
├── README.md
├── requirements.txt
├── .gitignore
├── config/
│   └── mapping_metadata.yaml     # field mappings, transforms, validations, lookups
├── sql/
│   └── schema.sql                # target table DDL (PostgreSQL)
├── sample_data/
│   └── source_customers.csv      # sample source extract
├── src/
│   ├── __init__.py
│   ├── etl_engine.py              # reads metadata, drives extract → transform → load
│   ├── transformations.py         # registry of transform functions (concat, lookup, cast, etc.)
│   ├── validators.py              # registry of validation functions (regex, range, not_null, etc.)
│   ├── lineage.py                 # lineage event capture + writer
│   └── db.py                      # PostgreSQL connection + load helpers
├── lineage_output/                # generated at runtime (gitkeep only)
└── tests/
    ├── test_transformations.py
    ├── test_validators.py
    └── test_etl_engine.py
```

## How the metadata drives the engine

Each entry in `mapping_metadata.yaml` under `field_mappings` looks like:

```yaml
- rule_id: MAP_005
  target_field: annual_revenue
  source_field: revenue
  transform: cast_decimal
  transform_params:
    precision: 2
  validation:
    type: range
    min: 0
  required: true
  default_on_null: 0
```

`etl_engine.py` never mentions `annual_revenue` or `cast_decimal` by name — it:

1. Loads the YAML.
2. For each row from the source, iterates `field_mappings`.
3. Looks up `transform` in the `TRANSFORM_REGISTRY` (a dict of callables) and
   calls it with `transform_params`.
4. Looks up `validation.type` in the `VALIDATION_REGISTRY` and runs it.
5. Writes a **lineage event** recording `rule_id`, `source_field`,
   `target_field`, `transform`, and pass/fail of validation.
6. Loads the resulting rows into the PostgreSQL target table defined in
   `sql/schema.sql`.

Add a new field mapping or change a rule → edit the YAML → rerun. No code
changes, matching the metadata-driven pattern enterprise ETL tools are built
around.

## Running it

```bash
pip install -r requirements.txt

# 1. Create the target schema (optional — only needed if loading to Postgres)
psql "$DATABASE_URL" -f sql/schema.sql

# 2. Run the pipeline (defaults to sample_data/source_customers.csv)
python -m src.etl_engine \
    --metadata config/mapping_metadata.yaml \
    --source sample_data/source_customers.csv \
    --database-url "$DATABASE_URL"   # omit to do a dry run (no DB load)

# 3. Inspect lineage
cat lineage_output/lineage_log.jsonl | head
```

Without `--database-url`, the engine still extracts, transforms, validates,
and writes the full lineage log and a transformed-output CSV — it just skips
the load step. That makes it easy to run and inspect without a database handy.

## Data lineage output

Every field, for every row, produces one lineage record:

```json
{
  "run_id": "20260713T101530Z",
  "row_number": 1,
  "rule_id": "MAP_002",
  "source_field": "first_name, last_name",
  "target_field": "full_name",
  "transform": "concat",
  "source_value": "Ada | Lovelace",
  "output_value": "Ada Lovelace",
  "validation_status": "PASSED",
  "validation_type": null
}
```

This lets you answer "which rule produced this value, and did it pass
validation?" for any cell in the target table — the core promise of
metadata-driven lineage in tools like Informatica.

## Tests

```bash
pytest tests/ -v
```

## Disclosure

This project was built to explore and demonstrate the metadata-driven ETL
design pattern used by enterprise tools (Informatica/Ab Initio/Talend-style
mapping engines). It is an original, independent implementation and does not
use or claim experience with any licensed enterprise ETL product.
