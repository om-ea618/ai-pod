from src.engine import run_agent
from src.schemas import FundamentalsReport
from src.tools.sec import get_fundamentals
from src.tracing import Tracer


def build_payload(ticker: str) -> dict:
    f = get_fundamentals(ticker)
    return {
        "ticker": f["ticker"],
        "company": f["company"],
        "source": f["source"],
        "ratios": f["ratios"],
        "metrics": f["metrics"],
    }


def run(ticker: str, tracer: Tracer, client=None) -> tuple[FundamentalsReport, dict]:
    payload = build_payload(ticker)
    report = run_agent("fundamentals", payload, FundamentalsReport, tracer, client)
    return report, payload
