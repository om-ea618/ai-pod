# Research + debate + risk for a pair.
#   python -m src.run_debate COST TGT

import json
import logging
import sys

from src.debate import run_debate
from src.research import run_research
from src.tracing import Tracer

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


def main():
    a, b = (sys.argv[1:3] if len(sys.argv) >= 3 else ["COST", "TGT"])
    tracer = Tracer()
    research = run_research(a, b, tracer)
    out = run_debate(research, tracer)

    bull, bear, ra, rd = out["bull"], out["bear"], out["risk_assessment"], out["risk_decision"]
    print(f"\nBULL: long {bull.long} / short {bull.short}  (conviction {bull.conviction}/10)")
    print(f"  {bull.thesis}")
    print(f"\nBEAR: {bear.verdict}  (conviction against {bear.conviction_against}/10)")
    print(f"  biggest risk: {bear.biggest_risk}")
    print(f"\nRISK AGENT: {ra.risk_level} risk, size x{ra.size_multiplier}, "
          f"stop {ra.stop_loss_pct:.0%}, veto={ra.veto}")
    print(f"\nRISK DECISION (code): {'APPROVED' if rd.approved else 'REJECTED'}")
    print(f"  long {rd.long} ${rd.long_usd:,.0f} / short {rd.short} ${rd.short_usd:,.0f}, "
          f"stop {rd.stop_loss_pct:.0%}, max loss ${rd.max_loss_usd:,.0f}")
    for c in rd.checks:
        print(f"  [{'PASS' if c.passed else 'FAIL'}] {c.rule}: {c.detail}")

    for name in ("bull", "bear", "risk_assessment", "risk_decision"):
        tracer.save(f"{name}.json", out[name].model_dump())
    tracer.save("fact_sheet.json", out["fact_sheet"])
    print(f"\nrun {tracer.run_id}: {json.dumps(tracer.totals())}")


if __name__ == "__main__":
    main()
