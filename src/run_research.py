# Run the whole research phase for a pair.
#   python -m src.run_research COST TGT

import json
import logging
import sys

from src.research import run_research
from src.tracing import Tracer

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


def main():
    a, b = (sys.argv[1:3] if len(sys.argv) >= 3 else ["COST", "TGT"])
    tracer = Tracer()
    out = run_research(a, b, tracer)

    for name, report in out["reports"].items():
        d = report.model_dump()
        print(f"\n=== {name} (confidence: {d.get('confidence')}) ===")
        print(d.get("summary") or d.get("relative_strength"))
        tracer.save(f"{name}.json", d)
    tracer.save("sources.json", out["sources"])

    totals = tracer.totals()
    print(f"\nwall time {out['seconds']}s vs {totals['seconds']}s if run one by one")
    print(f"run {tracer.run_id}: {json.dumps(totals)}")


if __name__ == "__main__":
    main()
