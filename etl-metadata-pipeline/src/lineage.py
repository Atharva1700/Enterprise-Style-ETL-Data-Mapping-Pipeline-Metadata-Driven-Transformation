"""
Data lineage capture.

Every time the engine derives one target field from source data, it records a
LineageEvent. This is what makes the pipeline "metadata-driven" in a way that's
actually useful downstream: for any value in the target table, you can answer
"which rule produced this, from which source field(s), and did it pass
validation?" by reading this log — no code archaeology required.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, List, Optional


@dataclass
class LineageEvent:
    run_id: str
    row_number: int
    rule_id: str
    source_field: Optional[str]
    target_field: str
    transform: Optional[str]
    source_value: Any
    output_value: Any
    validation_status: str  # "PASSED" | "FAILED" | "SKIPPED"
    validation_type: Optional[str] = None
    error: Optional[str] = None


class LineageLog:
    """Accumulates lineage events for a run and writes them to disk."""

    def __init__(self, run_id: str):
        self.run_id = run_id
        self.events: List[LineageEvent] = []

    def record(self, **kwargs) -> None:
        self.events.append(LineageEvent(run_id=self.run_id, **kwargs))

    def write_jsonl(self, path: str) -> None:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as f:
            for event in self.events:
                f.write(json.dumps(asdict(event), default=str) + "\n")

    def summary(self) -> dict:
        """Small aggregate summary: counts of pass/fail per rule_id."""
        summary: dict = {}
        for e in self.events:
            bucket = summary.setdefault(
                e.rule_id, {"target_field": e.target_field, "passed": 0, "failed": 0, "skipped": 0}
            )
            key = e.validation_status.lower()
            if key in bucket:
                bucket[key] += 1
        return summary
