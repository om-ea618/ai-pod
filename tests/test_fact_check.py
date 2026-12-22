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
