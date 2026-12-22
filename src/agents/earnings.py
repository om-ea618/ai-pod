from src.engine import run_agent
from src.schemas import EarningsReport
from src.tools.filings import figures, latest_release
from src.tools.sec import ticker_to_cik
from src.tracing import Tracer


def build_payload(a: str, b: str, as_of: str | None = None) -> dict:
    releases = {}
    for t in (a.upper(), b.upper()):
        r = latest_release(ticker_to_cik(t)["cik"], as_of)
        releases[t] = r or {"missing": "no earnings release (8-K, Item 2.02) found"}
    if all("missing" in r for r in releases.values()):
        raise LookupError("no earnings release found for either company")
    return {"releases": releases}


def run(a: str, b: str, tracer: Tracer, client=None, as_of: str | None = None) -> tuple[EarningsReport, dict]:
    payload = build_payload(a, b, as_of)
    report = run_agent("earnings", payload, EarningsReport, tracer, client)
    # keep the release figures so the fact-checker accepts numbers quoted from them
    for r in payload["releases"].values():
        if "text" in r:
            r["figures"] = figures(r["text"])
    return report, payload
