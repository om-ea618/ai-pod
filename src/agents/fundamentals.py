from src.engine import run_agent
from src.schemas import FundamentalsReport
from src.tools.sec import get_fundamentals
from src.tools.street import get_street
from src.tracing import Tracer


def _street(ticker: str) -> dict:
    """Consensus and crowding. Today's figures only, and optional: a Yahoo
    outage leaves the section empty rather than stopping the run."""
    try:
        return get_street(ticker)
    except Exception as e:
        return {"unavailable": str(e)[:120]}


def build_payload(ticker: str, as_of: str | None = None) -> dict:
    f = get_fundamentals(ticker, as_of=as_of)
    street = {} if as_of else _street(f["ticker"])
    if not f["shares_outstanding"] and street.get("shares_outstanding"):
        f["shares_outstanding"] = street["shares_outstanding"]          # Yahoo, when the SEC has none
    return {
        "ticker": f["ticker"],
        "company": f["company"],
        "cik": str(f["cik"]),
        "source": f["source"],
        "ratios": f["ratios"],
        "recent": f["recent"],
        "shares_outstanding": f["shares_outstanding"],
        "street": street,
        "metrics": f["metrics"],
    }


def run(ticker: str, tracer: Tracer, client=None, as_of: str | None = None) -> tuple[FundamentalsReport, dict]:
    payload = build_payload(ticker, as_of)
    report = run_agent("fundamentals", payload, FundamentalsReport, tracer, client)
    return report, payload
