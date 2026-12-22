# Offline tests for the data tools: no network, no API key needed.

import numpy as np
import pandas as pd
import pytest

from src.tools.market import compute_pair_stats
from src.tools.news import normalize_item
from src.tools.sec import derived_ratios, parse_fundamentals


def fact(end, val, filed, start=None, form="10-K"):
    e = {"end": end, "val": val, "filed": filed, "form": form, "accn": "0000-test"}
    if start:
        e["start"] = start
    return e


FACTS = {"facts": {"us-gaap": {
    "Revenues": {"units": {"USD": [
        fact("2024-12-31", 1_000, "2025-02-01", start="2024-01-01"),
        fact("2023-12-31", 800, "2024-02-01", start="2023-01-01"),
        fact("2024-12-31", 300, "2025-02-01", start="2024-10-01"),       # quarter: skip
        fact("2024-12-31", 990, "2025-01-15", start="2024-01-01"),       # older filing: skip
        fact("2024-06-30", 500, "2024-08-01", start="2023-07-01", form="10-Q"),  # 10-Q: skip
    ]}},
    "GrossProfit": {"units": {"USD": [fact("2024-12-31", 400, "2025-02-01", start="2024-01-01")]}},
    "NetIncomeLoss": {"units": {"USD": [fact("2024-12-31", 100, "2025-02-01", start="2024-01-01")]}},
    "Assets": {"units": {"USD": [fact("2024-12-31", 5_000, "2025-02-01")]}},  # instant value
}}}


def test_parse_keeps_only_full_year_10k_and_newest_filing():
    m = parse_fundamentals(FACTS)
    rev = m["revenue"]["values"]
    assert [v["value"] for v in rev] == [1_000, 800]
    assert m["revenue"]["tag"] == "Revenues"
    assert m["total_assets"]["values"][0]["value"] == 5_000


def test_ratios_are_computed_exactly():
    r = derived_ratios(parse_fundamentals(FACTS))
    assert r["gross_margin"] == 0.4
    assert r["net_margin"] == 0.1
    assert r["revenue_growth"] == 0.25


def test_pair_stats_on_known_prices():
    idx = pd.bdate_range("2025-01-01", periods=260)
    a = 100 * (1.001 ** np.arange(260))           # steady riser
    b = 100 * (0.999 ** np.arange(260))           # steady faller
    rng = np.random.default_rng(0)
    spy = 100 * np.cumprod(1 + rng.normal(0, 0.01, 260))
    closes = pd.DataFrame({"AAA": a, "BBB": b, "SPY": spy}, index=idx)
    s = compute_pair_stats(closes, "AAA", "BBB", "SPY")
    assert s["stocks"]["AAA"]["return_12m"] > 0
    assert s["stocks"]["BBB"]["return_12m"] < 0
    assert s["stocks"]["BBB"]["max_drawdown"] < 0
    assert s["pair"]["spread_return_12m"] > 0     # long riser / short faller makes money


def test_news_handles_both_yfinance_formats():
    new = {"content": {"title": "T1", "pubDate": "2026-12-01", "provider": {"displayName": "Reuters"},
                       "canonicalUrl": {"url": "https://x"}}}
    old = {"title": "T2", "publisher": "AP", "link": "https://y", "providerPublishTime": 1700000000}
    assert normalize_item(new)["publisher"] == "Reuters"
    assert normalize_item(old)["url"] == "https://y"
    assert normalize_item({"content": {}}) is None


def test_ratios_never_mix_fiscal_years():
    # gross profit only reported for an OLD year: margin must be skipped, and marked stale
    facts = {"facts": {"us-gaap": {
        "Revenues": {"units": {"USD": [fact("2024-12-31", 1_000, "2025-02-01", start="2024-01-01")]}},
        "GrossProfit": {"units": {"USD": [fact("2019-12-31", 90, "2020-02-01", start="2019-01-01")]}},
    }}}
    m = parse_fundamentals(facts)
    assert m["gross_profit"]["stale"] is True
    assert "gross_margin" not in derived_ratios(m)


def test_gross_margin_falls_back_to_cost_of_revenue():
    facts = {"facts": {"us-gaap": {
        "Revenues": {"units": {"USD": [fact("2024-12-31", 1_000, "2025-02-01", start="2024-01-01")]}},
        "CostOfRevenue": {"units": {"USD": [fact("2024-12-31", 700, "2025-02-01", start="2024-01-01")]}},
    }}}
    assert derived_ratios(parse_fundamentals(facts))["gross_margin"] == 0.3


def test_growth_rates_computed_in_code():
    r = derived_ratios(parse_fundamentals(FACTS))
    assert r["revenue_growth"] == 0.25
    assert "operating_income_growth" not in r     # no prior-year value in FACTS


def test_spread_zscore_flags_a_stretched_pair():
    idx = pd.bdate_range("2025-01-01", periods=260)
    flat = np.full(260, 100.0)
    a = flat.copy()
    a[-5:] = [104, 108, 112, 116, 120]            # long leg jumps at the end
    closes = pd.DataFrame({"AAA": a, "BBB": flat * 1.0 + np.sin(np.arange(260)) * 0.1,
                           "SPY": 100 + np.cos(np.arange(260))}, index=idx)
    pair = compute_pair_stats(closes, "AAA", "BBB", "SPY")["pair"]
    assert pair["spread_zscore_60d"] > 2
    assert pair["spread_percentile_12m"] == 1.0


def test_valuation_is_computed_in_code():
    from src.facts import valuation
    company = {"latest": {"net_income": 10e9, "revenue": 100e9},
               "ratios": {"free_cash_flow": 5e9}}
    v = valuation(200e9, company)
    assert v == {"market_cap": 200e9, "pe_ratio": 20.0, "price_to_sales": 2.0, "fcf_yield": 0.025}
    assert valuation(None, company)["market_cap"] is None
