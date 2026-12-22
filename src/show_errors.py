# Show every failed agent call in a run, with the exact validation error.
#   python -m src.show_errors            (latest run)
#   python -m src.show_errors <run_id>
import json
import sys

from src.config import ROOT

runs = sorted(p for p in (ROOT / "runs").iterdir() if (p / "trace.jsonl").exists())
run = ROOT / "runs" / sys.argv[1] if len(sys.argv) > 1 else runs[-1]
print(f"run {run.name}")
for line in (run / "trace.jsonl").read_text().splitlines():
    r = json.loads(line)
    if r.get("event") == "agent_call" and not r.get("valid"):
        print(f"\n{r['agent']} attempt {r['attempt']} ({r['model']}):")
        print(r.get("error"))
