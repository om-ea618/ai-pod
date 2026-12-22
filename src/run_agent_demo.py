# Run one agent end to end and show what it produced.
#   python -m src.run_agent_demo COST

import json
import logging
import sys

from src.agents import fundamentals
from src.tracing import Tracer

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


def main():
    ticker = sys.argv[1] if len(sys.argv) > 1 else "COST"
    tracer = Tracer()
    report, _ = fundamentals.run(ticker, tracer)

    print(json.dumps(report.model_dump(), indent=2))
    tracer.save(f"fundamentals_{ticker}.json", report.model_dump())
    print(f"\nrun {tracer.run_id}: {tracer.totals()}")
    print(f"trace saved to runs/{tracer.run_id}/trace.jsonl")


if __name__ == "__main__":
    main()
