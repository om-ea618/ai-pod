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

# metric -> XBRL tags to try. Companies don't all use the same tag, and some
# change tags over the years, so the parser takes whichever listed tag has
# the most recent annual figure (ties go to the earlier tag in the list).
METRICS = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax"],
    "gross_profit": ["GrossProfit"],
    "cost_of_revenue": ["CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfGoodsSold"],
    "operating_income": ["OperatingIncomeLoss"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue",
             "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
    "total_assets": ["Assets"],
    "total_liabilities": ["Liabilities"],
    "equity": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "long_term_debt": ["LongTermDebtNoncurrent", "LongTermDebt", "LongTermDebtAndCapitalLeaseObligations"],
}
FLOW_METRICS = {"revenue", "gross_profit", "cost_of_revenue", "operating_income",
                "net_income", "operating_cash_flow", "capex"}
TOTAL_TAG = "LiabilitiesAndStockholdersEquity"


def _headers() -> dict:
    env_name = load_config()["sec"]["user_agent_env"]
    ua = os.environ.get(env_name)
    if not ua:
        raise RuntimeError(f"Set {env_name} in .env, e.g. {env_name}=Your Name your@email.com")
    return {"User-Agent": ua}


def ticker_to_cik(ticker: str) -> dict:
    overrides = load_config()["sec"].get("cik_overrides") or {}
    if ticker.upper() in overrides:          # checked before the cache, so edits apply at once
        o = overrides[ticker.upper()]
        return {"cik": int(o["cik"]), "name": o["name"]}
    return _lookup_cik(ticker)


@cached("sec")
def _lookup_cik(ticker: str) -> dict:
    data = get_json(TICKERS_URL, headers=_headers())
    for row in data.values():
        if row["ticker"].upper() == ticker.upper():
            return {"cik": row["cik_str"], "name": row["title"]}
    raise ValueError(f"Ticker {ticker} not found in SEC list")


@cached("sec")
def _company_facts(cik: int) -> dict:
    return get_json(FACTS_URL.format(cik=cik), headers=_headers())


def _days(e: dict) -> int:
    return (date.fromisoformat(e["end"]) - date.fromisoformat(e["start"])).days


def _known(entries: list[dict], as_of: str | None) -> list[dict]:
    """Only what had been filed by as_of. This is what makes a backtest honest:
    a number filed in March can't be used for a decision dated February."""
    return [e for e in entries if as_of is None or e["filed"] <= as_of]


def _annual_values(entries: list[dict], is_flow: bool, years: int) -> list[dict]:
    """Keep full-year 10-K values, one per period end, newest filing wins."""
    by_end = {}
    for e in entries:
        if e.get("form") != "10-K":
            continue
        if is_flow:
            if "start" not in e:
                continue
            if not 350 <= _days(e) <= 380:  # skip quarterly numbers inside the 10-K
                continue
        prev = by_end.get(e["end"])
        if prev is None or e["filed"] > prev["filed"]:
            by_end[e["end"]] = e
    latest = sorted(by_end.values(), key=lambda e: e["end"], reverse=True)[:years]
    return [{"period_end": e["end"], "value": e["val"], "form": e["form"],
             "filed": e["filed"], "accession": e["accn"]} for e in latest]


def recent_period(entries: list[dict]) -> dict | None:
    """What the 10-Qs since the last 10-K add, for one flow metric.

    A 10-Q reports the fiscal year to date. So:
      year-to-date growth = this year's YTD / the same months last year - 1
      trailing 12 months  = last full year + this YTD - last year's YTD
    Returns None when there's no 10-Q after the latest 10-K (the annual
    figure is already the freshest) or when the matching periods are missing."""
    periods = {}
    for e in entries:
        if "start" not in e or e.get("form") not in ("10-Q", "10-K"):
            continue
        key = (e["start"], e["end"])
        if key not in periods or e["filed"] > periods[key]["filed"]:
            periods[key] = e
    annual = [e for e in periods.values() if 350 <= _days(e) <= 380 and e["form"] == "10-K"]
    if not annual:
        return None
    fy = max(annual, key=lambda e: e["end"])
    fy_end = date.fromisoformat(fy["end"])

    def starts_new_year(e):
        return abs((date.fromisoformat(e["start"]) - fy_end).days - 1) <= 10

    ytd = [e for e in periods.values() if e["end"] > fy["end"] and _days(e) < 350 and starts_new_year(e)]
    if not ytd:
        return None
    cur = max(ytd, key=lambda e: e["end"])
    cur_end = date.fromisoformat(cur["end"])
    prior = [e for e in periods.values()
             if abs((cur_end - date.fromisoformat(e["end"])).days - 365) <= 10 and abs(_days(e) - _days(cur)) <= 10]
    if not prior:
        return None
    prev = max(prior, key=lambda e: e["filed"])
    out = {"period_end": cur["end"], "months": round(_days(cur) / 30.44), "ytd": cur["val"],
           "ytd_prior_year": prev["val"], "ttm": fy["val"] + cur["val"] - prev["val"],
           "form": "10-Q", "filed": cur["filed"], "accession": cur["accn"]}
    if prev["val"] and prev["val"] > 0:
        out["ytd_growth"] = round(cur["val"] / prev["val"] - 1, 4)
    return out


def _best_tag(gaap: dict, tags: list[str], is_flow: bool, years: int, as_of: str | None):
    """The listed tag with the most recent annual figure, and its values."""
    best = None
    for tag in tags:
        usd = _known(gaap.get(tag, {}).get("units", {}).get("USD") or [], as_of)
        values = _annual_values(usd, is_flow, years)
        if values and (best is None or values[0]["period_end"] > best[1][0]["period_end"]):
            best = (tag, values, usd)
    return best


def parse_fundamentals(facts: dict, years: int = 3, as_of: str | None = None) -> dict:
    """Pure function: raw companyfacts JSON -> clean metrics with sources.
    A metric whose newest value is older than the newest revenue year is
    marked stale, so nobody mistakes an old number for a current one.
    With as_of, only filings made on or before that date are used."""
    gaap = facts.get("facts", {}).get("us-gaap", {})
    out = {}
    for metric, tags in METRICS.items():
        best = _best_tag(gaap, tags, metric in FLOW_METRICS, years, as_of)
        if not best:
            continue
        tag, values, usd = best
        out[metric] = {"tag": tag, "values": values}
        if metric in FLOW_METRICS:
            recent = recent_period(usd)
            if recent:
                out[metric]["recent"] = recent

    # many companies don't tag total liabilities; it is total minus equity
    total = _best_tag(gaap, [TOTAL_TAG], False, years, as_of)
    eq = out.get("equity")
    if total and eq and ("total_liabilities" not in out or
                         out["total_liabilities"]["values"][0]["period_end"] < total[1][0]["period_end"]):
        eq_by_end = {v["period_end"]: v["value"] for v in eq["values"]}
        derived = [{**v, "value": v["value"] - eq_by_end[v["period_end"]]}
                   for v in total[1] if v["period_end"] in eq_by_end]
        if derived:
            out["total_liabilities"] = {"tag": f"{TOTAL_TAG} minus {eq['tag']}", "values": derived}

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


def recent_ratios(metrics: dict) -> dict:
    """Year-to-date growth and trailing-12-month figures from the 10-Qs filed
    since the last 10-K. Empty when the 10-K is still the latest filing.
    Every figure uses the same 10-Q period, or it is left out."""
    rev = (metrics.get("revenue") or {}).get("recent")
    if not rev:
        return {}
    end = rev["period_end"]

    def recent(name):
        r = (metrics.get(name) or {}).get("recent")
        return r if r and r["period_end"] == end else None

    out = {"period_end": end, "months": rev["months"], "filed": rev["filed"], "revenue_ttm": rev["ttm"]}
    if "ytd_growth" in rev:
        out["revenue_ytd_growth"] = rev["ytd_growth"]
    for name in ["operating_income", "net_income", "operating_cash_flow"]:
        r = recent(name)
        if r:
            out[f"{name}_ttm"] = r["ttm"]
            if "ytd_growth" in r:
                out[f"{name}_ytd_growth"] = r["ytd_growth"]
    gross, cost = recent("gross_profit"), recent("cost_of_revenue")
    gross_ttm = gross["ttm"] if gross else (rev["ttm"] - cost["ttm"] if cost else None)
    for name, num in [("gross_margin_ttm", gross_ttm), ("operating_margin_ttm", out.get("operating_income_ttm")),
                      ("net_margin_ttm", out.get("net_income_ttm"))]:
        if num is not None and rev["ttm"]:
            out[name] = round(num / rev["ttm"], 4)
    capex = recent("capex")
    if "operating_cash_flow_ttm" in out and capex:
        out["free_cash_flow_ttm"] = out["operating_cash_flow_ttm"] - capex["ttm"]
    return out


def shares_outstanding(facts: dict, as_of: str | None = None) -> float | None:
    """Share count from the cover page of the latest filing made by as_of.
    None if the company doesn't report one total or the figure is over a year old."""
    entries = facts.get("facts", {}).get("dei", {}).get("EntityCommonStockSharesOutstanding", {}) \
        .get("units", {}).get("shares") or []
    entries = _known(entries, as_of)
    if not entries:
        return None
    latest = max(entries, key=lambda e: e["end"])
    today = date.fromisoformat(as_of) if as_of else date.today()
    if (today - date.fromisoformat(latest["end"])).days > 370:
        return None
    return float(latest["val"])


def shares_from_eps(facts: dict, metrics: dict, as_of: str | None = None) -> float | None:
    """Net income / diluted EPS for the latest fiscal year: the share count the
    company itself used. For companies whose cover page gives no single total."""
    usd = _known(facts.get("facts", {}).get("us-gaap", {}).get("EarningsPerShareDiluted", {})
                 .get("units", {}).get("USD/shares") or [], as_of)
    eps = _annual_values(usd, True, 1)
    ni = (metrics.get("net_income") or {}).get("values") or []
    if not eps or not ni or eps[0]["period_end"] != ni[0]["period_end"] or not eps[0]["value"]:
        return None
    return round(ni[0]["value"] / eps[0]["value"])


def get_fundamentals(ticker: str, years: int = 3, as_of: str | None = None) -> dict:
    company = ticker_to_cik(ticker)
    facts = _company_facts(company["cik"])
    metrics = parse_fundamentals(facts, years, as_of)
    return {
        "ticker": ticker.upper(),
        "company": company["name"],
        "cik": company["cik"],
        "metrics": metrics,
        "ratios": derived_ratios(metrics),
        "recent": recent_ratios(metrics),
        "shares_outstanding": shares_outstanding(facts, as_of) or shares_from_eps(facts, metrics, as_of),
        "source": "SEC EDGAR companyfacts (10-K and 10-Q filings)",
    }
