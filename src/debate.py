# Debate and risk phase: bull pitches, bear attacks, risk manager sizes.
# These run in order because each one reads the previous one's output.

from src.engine import run_agent
from src.facts import build_fact_sheet
from src.risk import size_pair
from src.schemas import BearCase, BullCase, RiskAssessment
from src.tracing import Tracer


def _research_dump(research: dict) -> dict:
    return {name: r.model_dump() for name, r in research["reports"].items()}


def run_debate(research: dict, tracer: Tracer, client=None) -> dict:
    sheet = build_fact_sheet(research["sources"])
    base = {"research": _research_dump(research), "fact_sheet": sheet}

    bull = run_agent("bull", base, BullCase, tracer, client)
    bear = run_agent("bear", {**base, "bull_case": bull.model_dump()}, BearCase, tracer, client)
    assessment = run_agent("risk", {**base, "bull_case": bull.model_dump(),
                                    "bear_case": bear.model_dump()},
                           RiskAssessment, tracer, client)

    pair = sheet["market"]["pair"]
    decision = size_pair(bull.long, bull.short, pair["spread_volatility_annual"],
                         pair["correlation"], assessment)
    tracer.log(event="risk_decision", **decision.model_dump())
    return {"fact_sheet": sheet, "bull": bull, "bear": bear,
            "risk_assessment": assessment, "risk_decision": decision}
