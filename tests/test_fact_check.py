from src.fact_check import check_cited, check_pm, check_text
from src.schemas import CitedNumber, PMDecision

SHEET = {"COST": {"ratios": {"revenue_growth": 0.1014, "operating_income_growth": 0.1254},
                  "latest": {"revenue": 303_154_000_000}},
         "market": {"pair": {"correlation": 0.384}}}


def num(value, path):
    return CitedNumber(label="x", value=value, path=path)


def test_cited_numbers():
    total, issues = check_cited([num(0.1014, "COST.ratios.revenue_growth"),
                                 num(10.14, "COST.ratios.revenue_growth"),      # percent form ok
                                 num(0.2, "COST.ratios.revenue_growth"),        # wrong value
                                 num(1, "COST.ratios.made_up")], SHEET, "t")    # bad path
    assert total == 4 and len(issues) == 2


def test_text_catches_a_miscalculated_growth_rate():
    # the real case from our first live run: 12.54% written as 12.6%
    bad = check_text({"t": "Operating income rose 12.6% last year."}, SHEET)
    good = check_text({"t": "Operating income rose 12.5% and revenue 10.14% to $303.2B."}, SHEET)
    assert len(bad) == 1 and "12.6%" in bad[0].detail
    assert good == []


def test_text_ignores_years_horizons_and_scores():
    assert check_text({"t": "In FY2026, over 6 months, conviction 5/10."}, SHEET) == []


def test_check_pm_status():
    pm = PMDecision(decision="trade", long="COST", short="TGT", conviction=6, title="Long COST",
                    thesis="Revenue grew 10.14%.", reasons=["a", "b"], bear_response="ok",
                    risks=["r"], exit_plan="7% stop",
                    key_numbers=[num(0.1014, "COST.ratios.revenue_growth"),
                                 num(0.384, "market.pair.correlation"),
                                 num(303_154_000_000, "COST.latest.revenue")])
    fc = check_pm(pm, SHEET)
    assert fc.status == "warn"            # "7%" isn't a data number -> warning, not failure
    assert fc.verified == 3 and not fc.failed


def test_text_accepts_percent_written_without_minus_sign():
    from src.fact_check import check_text
    sheet = {"HD": {"ratios": {"operating_income_growth": -0.0295}}}
    assert check_text({"t": "operating income fell 2.95%, about 3.0%"}, sheet) == []
    assert len(check_text({"t": "operating income fell 3.4%"}, sheet)) == 1


def test_memo_shows_ratios_as_percent():
    from src.memo import pretty
    assert pretty(0.0523, "market.pair.spread_return_12m") == "5.23%"
    assert pretty(-0.1759, "HD.ratios.operating_cash_flow_growth") == "-17.59%"
    assert pretty(0.917, "market.pair.correlation") == "0.917"
    assert pretty(164.68e9, "HD.latest.revenue") == "$164.68B"


def _result():
    sheet = {"AAA": {"ratios": {"revenue_growth": 0.1014, "free_cash_flow": 5e9, "fiscal_year_end": "2026-08-30"},
                     "latest": {"net_income": 10e9, "revenue": 100e9},
                     "valuation": {"market_cap": 200e9, "pe_ratio": 20.0, "price_to_sales": 2.0, "fcf_yield": 0.025},
                     "source": {"filed": "2026-10-08"}},
             "market": {"as_of": "2026-12-21", "AAA": {"last_price": 100.0}, "BBB": {"last_price": 50.0},
                        "pair": {"correlation": 0.6}}}
    cite = lambda value, path: {"label": "x", "value": value, "path": path}
    return {"fact_sheet": sheet, "risk_decision": {"long": "AAA", "short": "BBB", "stop_loss_pct": 0.07},
            "risk_assessment": {}, "bull": {"key_numbers": [cite(10.14, "AAA.ratios.revenue_growth")]},
            "bear": {"key_numbers": [cite(0.9, "market.pair.correlation")]},
            "pm": {"key_numbers": [cite(0.07, "risk_decision.stop_loss_pct"), cite(1, "AAA.made.up")]}}


def test_evidence_rows_match_the_fact_checker():
    from src.evidence import cited_numbers, typical_swing, valuation_lines
    rows = cited_numbers(_result())
    assert [r["ok"] for r in rows] == [True, False, True, False]
    assert rows[0]["source"] == "AAA 10-K, fiscal year ending 2026-08-30, filed 2026-10-08"
    assert rows[1]["source"].startswith("Yahoo Finance daily closes to 2026-12-21")
    assert rows[3]["in_data"] is None
    lines = valuation_lines(_result()["fact_sheet"], "AAA")
    assert lines[0] == "P/E = market value $200.00B / net income $10.00B = 20.0x" and len(lines) == 4
    assert lines[-1] == "Income figures: fiscal year ending 2026-08-30"
    assert round(typical_swing(400_000, 0.30, 6)) == 84853


def test_calls_are_marked_to_market():
    from src.track import mark, spread_since
    assert round(spread_since(100, 50, 110, 50), 4) == 0.10        # long up 10%, short flat
    assert round(spread_since(100, 50, 100, 55), 4) == -0.10       # short up 10% hurts
    assert mark(_result(), {"AAA": 105.0, "BBB": 50.0}) == 0.05
    assert mark(_result(), {"AAA": 105.0}) is None


def test_fact_sheet_links_to_the_filing():
    from src.facts import filing_source
    data = {"cik": "909832", "metrics": {"revenue": {"values": [
        {"period_end": "2026-08-30", "filed": "2026-10-08", "accession": "0000909832-26-000101", "value": 1}]}}}
    src = filing_source(data)
    assert src["url"] == "https://www.sec.gov/Archives/edgar/data/909832/000090983226000101/"
    assert src["fiscal_year_end"] == "2026-08-30"


def test_dates_and_form_names_are_not_treated_as_figures():
    from src.fact_check import check_text
    sheet = {"TGT": {"recent": {"revenue_ytd_growth": 0.0635}}}
    text = "The 10-Q for the nine months to 2026-10-31 shows revenue up 6.35%, against the last 10-K."
    assert check_text({"t": text}, sheet) == []
