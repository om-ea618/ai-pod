# Every agent call is written to runs/<run_id>/trace.jsonl: who ran, which
# model, what went in, what came out, how long it took and what it cost.
# One line per call, so a run can be audited or replayed later.

import json
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from src.config import ROOT, load_config


def new_run_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    p = load_config().get("pricing", {}).get(model) or {}
    if p.get("input") is None or p.get("output") is None:
        return None
    return round((input_tokens * p["input"] + output_tokens * p["output"]) / 1_000_000, 6)


class Tracer:
    def __init__(self, run_id: str | None = None):
        self.run_id = run_id or new_run_id()
        self.dir = ROOT / "runs" / self.run_id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "trace.jsonl"
        self.records: list[dict] = []
        self._lock = threading.Lock()  # agents run in parallel threads

    def log(self, **record) -> dict:
        record = {"run_id": self.run_id,
                  "ts": datetime.now(timezone.utc).isoformat(), **record}
        with self._lock:
            self.records.append(record)
            with open(self.path, "a") as f:
                f.write(json.dumps(record, default=str) + "\n")
        return record

    def save(self, name: str, obj) -> Path:
        path = self.dir / name
        path.write_text(json.dumps(obj, indent=2, default=str))
        return path

    def totals(self) -> dict:
        calls = [r for r in self.records if r.get("event") == "agent_call"]
        costs = [r["cost_usd"] for r in calls if r.get("cost_usd") is not None]
        return {
            "agent_calls": len(calls),
            "input_tokens": sum(r["input_tokens"] for r in calls),
            "output_tokens": sum(r["output_tokens"] for r in calls),
            "seconds": round(sum(r["seconds"] for r in calls), 2),
            "cost_usd": round(sum(costs), 4) if costs else None,
        }


class Timer:
    def __enter__(self):
        self.start = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.seconds = round(time.perf_counter() - self.start, 2)
