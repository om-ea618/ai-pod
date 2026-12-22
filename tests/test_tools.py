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
    assert (v["pe_ratio"], v["price_to_sales"], v["fcf_yield"]) == (20.0, 2.0, 0.025)
    assert v["basis"] == "fiscal year ending None" and v["earnings_used"] == 10e9
    # with 10-Q data, valuation switches to the trailing twelve months
    company["recent"] = {"period_end": "2026-10-31", "net_income_ttm": 16e9, "revenue_ttm": 120e9}
    v = valuation(200e9, company)
    assert v["pe_ratio"] == 12.5 and v["basis"] == "trailing 12 months to 2026-10-31"
    assert valuation(None, company)["market_cap"] is None


def test_pair_history_is_indexed_and_has_a_zscore():
    from src.tools.market import pair_history
    idx = pd.bdate_range("2025-01-01", periods=120)
    closes = pd.DataFrame({"AAA": np.linspace(50, 75, 120), "BBB": np.full(120, 20.0)}, index=idx)
    h = pair_history(closes, "AAA", "BBB")
    assert h["AAA"][0] == 100 and h["AAA"][-1] == 150 and h["BBB"][-1] == 100
    assert h["zscore"][0] is None and h["zscore"][-1] > 0
    assert len(h["dates"]) == len(h["zscore"]) == 120


def q(start, end, val, filed, form="10-Q"):
    return {"start": start, "end": end, "val": val, "filed": filed, "form": form, "accn": "0000-q"}


QUARTERLY = [
    q("2024-01-01", "2024-12-31", 1_000, "2025-02-01", "10-K"),
    q("2025-01-01", "2025-12-31", 900, "2026-02-01", "10-K"),            # the annual trend: down 10%
    q("2025-01-01", "2025-09-30", 660, "2025-11-01"),                    # last year's nine months
    q("2026-01-01", "2026-09-30", 792, "2026-11-01"),                    # this year's nine months: up 20%
    q("2026-07-01", "2026-09-30", 280, "2026-11-01"),                    # a single quarter: not year-to-date
    q("2026-01-01", "2026-06-30", 500, "2026-08-01"),
    q("2025-01-01", "2025-06-30", 430, "2025-08-01"),
]


def test_ten_q_data_gives_year_to_date_growth_and_trailing_twelve_months():
    from src.tools.sec import recent_period
    r = recent_period(QUARTERLY)
    assert (r["period_end"], r["months"]) == ("2026-09-30", 9)
    assert r["ytd_growth"] == 0.2                    # the turn the annual numbers miss
    assert r["ttm"] == 900 + 792 - 660
    assert recent_period(QUARTERLY[:2]) is None      # no 10-Q since the 10-K


def test_as_of_hides_filings_made_later():
    from src.tools.sec import recent_ratios
    facts = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": QUARTERLY}}}}}
    then = parse_fundamentals(facts, as_of="2026-08-15")
    assert recent_ratios(then)["period_end"] == "2026-06-30"       # the Q3 10-Q wasn't out yet
    early = parse_fundamentals(facts, as_of="2026-01-15")
    assert early["revenue"]["values"][0]["value"] == 1_000         # nor was the 2025 10-K


def test_parser_takes_the_tag_the_company_uses_now():
    old_tag = [fact("2019-12-31", 500, "2020-02-01", start="2019-01-01")]
    new_tag = [fact("2025-12-31", 900, "2026-02-01", start="2025-01-01")]
    facts = {"facts": {"us-gaap": {
        "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": old_tag}},
        "Revenues": {"units": {"USD": new_tag}},
        "LiabilitiesAndStockholdersEquity": {"units": {"USD": [fact("2025-12-31", 1_000, "2026-02-01")]}},
        "StockholdersEquity": {"units": {"USD": [fact("2025-12-31", 400, "2026-02-01")]}},
    }}}
    m = parse_fundamentals(facts)
    assert m["revenue"]["tag"] == "Revenues" and m["revenue"]["values"][0]["value"] == 900
    assert m["total_liabilities"]["values"][0]["value"] == 600      # total minus equity


def test_share_count_is_point_in_time_and_never_stale():
    from src.tools.sec import shares_outstanding
    shares = [{"end": "2026-05-20", "val": 100, "filed": "2026-05-28"},
              {"end": "2026-11-18", "val": 90, "filed": "2026-11-25"}]
    facts = {"facts": {"dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": shares}}}}}
    assert shares_outstanding(facts, "2026-06-22") == 100
    assert shares_outstanding(facts, "2026-12-22") == 90
    assert shares_outstanding(facts, "2028-01-01") is None
