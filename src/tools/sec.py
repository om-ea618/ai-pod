# Company fundamentals from SEC EDGAR (free, official).
# Every number keeps its source (XBRL tag, form, filing date, accession no.)
# so the fact-checker can trace it back later.

import os
from datetime import date

from src.config import load_config
from src.tools.cache import cached
from src.tools.http import get_json

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"

# metric -> XBRL tags to try, in order. Companies don't all use the same tag.
METRICS = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"],
    "gross_profit": ["GrossProfit"],
    "cost_of_revenue": ["CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfGoodsSold"],
    "operating_income": ["OperatingIncomeLoss"],
    "net_income": ["NetIncomeLoss"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "total_assets": ["Assets"],
    "total_liabilities": ["Liabilities"],
    "equity": ["StockholdersEquity"],
    "long_term_debt": ["LongTermDebtNoncurrent", "LongTermDebt"],
}
FLOW_METRICS = {"revenue", "gross_profit", "cost_of_revenue", "operating_income",
                "net_income", "operating_cash_flow", "capex"}


def _headers() -> dict:
    env_name = load_config()["sec"]["user_agent_env"]
    ua = os.getenv(env_name)
    if not ua:
        raise RuntimeError(f"Set {env_name} in .env, e.g. {env_name}=Your Name your@email.com")
    return {"User-Agent": ua}


@cached("sec")
def ticker_to_cik(ticker: str) -> dict:
    data = get_json(TICKERS_URL, headers=_headers())
    for row in data.values():
        if row["ticker"].upper() == ticker.upper():
            return {"cik": row["cik_str"], "name": row["title"]}
    raise ValueError(f"Ticker {ticker} not found in SEC list")


@cached("sec")
def _company_facts(cik: int) -> dict:
    return get_json(FACTS_URL.format(cik=cik), headers=_headers())


def _annual_values(entries: list[dict], is_flow: bool, years: int) -> list[dict]:
    """Keep full-year 10-K values, one per period end, newest filing wins."""
    by_end = {}
    for e in entries:
        if e.get("form") != "10-K":
            continue
        if is_flow:
            if "start" not in e:
                continue
            days = (date.fromisoformat(e["end"]) - date.fromisoformat(e["start"])).days
            if not 350 <= days <= 380:  # skip quarterly numbers inside the 10-K
                continue
        prev = by_end.get(e["end"])
        if prev is None or e["filed"] > prev["filed"]:
            by_end[e["end"]] = e
    latest = sorted(by_end.values(), key=lambda e: e["end"], reverse=True)[:years]
    return [{"period_end": e["end"], "value": e["val"], "form": e["form"],
             "filed": e["filed"], "accession": e["accn"]} for e in latest]


def parse_fundamentals(facts: dict, years: int = 3) -> dict:
    """Pure function: raw companyfacts JSON -> clean metrics with sources.
    A metric whose newest value is older than the newest revenue year is
    marked stale, so nobody mistakes an old number for a current one."""
    gaap = facts.get("facts", {}).get("us-gaap", {})
    out = {}
    for metric, tags in METRICS.items():
        for tag in tags:
            usd = gaap.get(tag, {}).get("units", {}).get("USD")
            if not usd:
                continue
            values = _annual_values(usd, metric in FLOW_METRICS, years)
            if values:
                out[metric] = {"tag": tag, "values": values}
                break
    latest_rev = (out.get("revenue") or {}).get("values", [{}])[0].get("period_end")
    for m in out.values():
        m["stale"] = bool(latest_rev and m["values"][0]["period_end"] < latest_rev)
    return out


def _value_at(metrics: dict, name: str, period_end: str):
    for v in metrics.get(name, {}).get("values", []):
        if v["period_end"] == period_end:
            return v["value"]
    return None


def derived_ratios(metrics: dict) -> dict:
    """Ratios for the latest fiscal year, computed in code (never by the model).
    Numerator and denominator must come from the SAME fiscal year, otherwise
    the ratio is skipped rather than guessed."""
    revs = metrics.get("revenue", {}).get("values", [])
    if not revs:
        return {}
    fy = revs[0]["period_end"]
    rev = revs[0]["value"]
    ratios = {"fiscal_year_end": fy}

    gross = _value_at(metrics, "gross_profit", fy)
    if gross is None:
        cost = _value_at(metrics, "cost_of_revenue", fy)
        if cost is not None:
            gross = rev - cost
    for name, num in [("gross_margin", gross),
                      ("operating_margin", _value_at(metrics, "operating_income", fy)),
                      ("net_margin", _value_at(metrics, "net_income", fy))]:
        if num is not None and rev:
            ratios[name] = round(num / rev, 4)
    # year-over-year growth for each flow metric, same two fiscal years only
    if len(revs) > 1:
        prev_fy = revs[1]["period_end"]
        for name in ["revenue", "gross_profit", "operating_income", "net_income",
                     "operating_cash_flow", "capex"]:
            now, before = _value_at(metrics, name, fy), _value_at(metrics, name, prev_fy)
            if name == "gross_profit" and now is None:
                continue
            if now is not None and before:
                ratios[f"{name}_growth"] = round(now / before - 1, 4)

    ocf, capex = _value_at(metrics, "operating_cash_flow", fy), _value_at(metrics, "capex", fy)
    if ocf is not None and capex is not None:
        ratios["free_cash_flow"] = ocf - capex
    debt, equity = _value_at(metrics, "long_term_debt", fy), _value_at(metrics, "equity", fy)
    if debt is not None and equity:
        ratios["debt_to_equity"] = round(debt / equity, 4)
    return ratios


def get_fundamentals(ticker: str, years: int = 3) -> dict:
    company = ticker_to_cik(ticker)
    metrics = parse_fundamentals(_company_facts(company["cik"]), years)
    return {
        "ticker": ticker.upper(),
        "company": company["name"],
        "cik": company["cik"],
        "metrics": metrics,
        "ratios": derived_ratios(metrics),
        "source": "SEC EDGAR companyfacts (10-K filings)",
    }
