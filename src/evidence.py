# What sits behind a memo: every number an agent cited, where it came from,
# and how the derived figures were calculated. Used by the dashboard's
# Evidence view. Nothing here calls a model.

from math import sqrt

from src.facts import resolve
from src.fact_check import _matches


def _source(path: str, sheet: dict) -> str:
    head, _, rest = path.partition(".")
    if head == "market":
        return f"Yahoo Finance daily closes to {sheet.get('market', {}).get('as_of', 'run date')}"
    if head in ("risk_decision", "risk_assessment"):
        return "Risk code and risk manager, this run"
    src = sheet.get(head, {}).get("source", {})
    year = sheet.get(head, {}).get("ratios", {}).get("fiscal_year_end") or src.get("fiscal_year_end")
    filing = f"{head} 10-K, fiscal year ending {year}" if year else f"{head} 10-K"
    recent = sheet.get(head, {}).get("recent", {})
    if rest.startswith("recent") and recent:
        return f"{head} 10-Q, {recent.get('months')} months to {recent.get('period_end')}, filed {recent.get('filed')}"
    if rest.startswith("valuation"):
        basis = sheet.get(head, {}).get("valuation", {}).get("basis")
        return f"Market value and {head} filings, {basis}" if basis else f"Yahoo market value and {filing}"
    return filing + (f", filed {src['filed']}" if src.get("filed") else "")


def cited_numbers(result: dict) -> list[dict]:
    """One row per number the bull, bear or PM cited, checked the same way the
    fact-checker does: the cited value against the value stored at its path."""
    sheet = {**result["fact_sheet"], "risk_decision": result["risk_decision"],
             "risk_assessment": result["risk_assessment"]}
    rows = []
    for who in ("bull", "bear", "pm"):
        for n in result[who].get("key_numbers", []):
            try:
                actual = resolve(sheet, n["path"])
            except (KeyError, IndexError, TypeError, ValueError):
                actual = None
            rows.append({"by": who, "label": n["label"], "path": n["path"], "cited": n["value"],
                         "in_data": actual, "source": _source(n["path"], sheet),
                         "ok": actual is not None and _matches(n["value"], actual)})
    return rows


def valuation_lines(sheet: dict, ticker: str) -> list[str]:
    """The arithmetic behind P/E, price to sales and FCF yield, written out."""
    c = sheet.get(ticker, {})
    v, latest, ratios = c.get("valuation", {}), c.get("latest", {}), c.get("ratios", {})
    cap = v.get("market_cap")
    if not cap:
        return []
    ni = v.get("earnings_used", latest.get("net_income"))          # older runs stored no inputs
    rev = v.get("revenue_used", latest.get("revenue"))
    fcf = v.get("free_cash_flow_used", ratios.get("free_cash_flow"))
    basis = v.get("basis", f"fiscal year ending {ratios.get('fiscal_year_end', 'latest')}")
    b = lambda x: f"${x / 1e9:,.2f}B"
    lines = []
    if v.get("pe_ratio") and ni:
        lines.append(f"P/E = market value {b(cap)} / net income {b(ni)} = {v['pe_ratio']:.1f}x")
    if v.get("price_to_sales") and rev:
        lines.append(f"Price to sales = {b(cap)} / revenue {b(rev)} = {v['price_to_sales']:.2f}x")
    if v.get("fcf_yield") is not None and fcf is not None:
        lines.append(f"Free cash flow yield = free cash flow {b(fcf)} / {b(cap)} = {v['fcf_yield']:.2%}")
    if lines:
        lines.append(f"Income figures: {basis}")
    return lines


def typical_swing(leg_usd: float, spread_vol_annual: float, months: int) -> float:
    """One standard deviation of P&L over the holding period, in dollars.
    Spread volatility is for $1 long and $1 short, so it scales with the leg."""
    return leg_usd * spread_vol_annual * sqrt(months / 12)
