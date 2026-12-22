# The forecast against consensus, the street data parsers, and the earnings
# release helpers. Offline: no Yahoo, no SEC.
import pandas as pd

from src.forecast import forecast, inputs
from src.tools.filings import excerpt, figures, pick_exhibit, to_text
from src.tools.street import consensus, crowding, surprises


def metrics(with_10q=True):
    rev = {"values": [{"period_end": "2026-01-31", "value": 100e9}, {"period_end": "2025-01-31", "value": 98e9}]}
    ni = {"values": [{"period_end": "2026-01-31", "value": 4e9}]}
    if with_10q:
        rev["recent"] = {"period_end": "2026-10-31", "months": 9, "ytd": 77e9, "ytd_prior_year": 70e9,
                         "ytd_growth": 0.10, "ttm": 107e9}
        ni["recent"] = {"period_end": "2026-10-31", "months": 9, "ytd": 3.85e9, "ytd_prior_year": 3e9, "ttm": 4.85e9}
    return {"revenue": rev, "net_income": ni}


STREET = {"consensus": {"eps_current_year": 5.0, "revenue_current_year": 110e9, "eps_last_year": 4.0}}


def test_rest_of_year_grows_at_the_year_to_date_rate():
    f = forecast(metrics(), shares=1e9, street=STREET)
    base = f["base"]
    # last year's last 3 months were 100 - 70 = 30B; grown 10% = 33B; plus 77B reported so far
    assert base["revenue"] == 110e9 and base["net_margin"] == 0.05
    assert base["net_income"] == 3.85e9 + 33e9 * 0.05 and base["eps"] == 5.5
    assert f["eps_vs_consensus"] == 0.10 and f["revenue_vs_consensus"] == 0.0
    assert f["bear"]["growth_rest_of_year"] == 0.05 and f["bull"]["eps"] > base["eps"] > f["bear"]["eps"]
    assert f["basis_check"] == {"filed_eps_last_year": 4.0, "consensus_eps_last_year": 4.0,
                                "difference": 0.0, "comparable": True}


def test_without_a_10q_the_whole_year_grows_at_last_years_rate():
    i = inputs(metrics(with_10q=False), shares=1e9)
    assert i["months_reported"] == 0 and i["growth_basis"] == "last fiscal year"
    f = forecast(metrics(with_10q=False), shares=1e9)
    assert f["base"]["revenue"] == round(100e9 * (1 + i["growth_base"]))
    assert "eps_vs_consensus" not in f                     # no consensus given


def test_gaap_and_adjusted_bases_are_flagged_when_far_apart():
    f = forecast(metrics(), shares=1e9, street={"consensus": {"eps_current_year": 5.0, "eps_last_year": 3.0}})
    assert f["basis_check"]["comparable"] is False


def test_street_parsers_handle_yahoo_tables_and_gaps():
    est = pd.DataFrame({"avg": [2.7, 11.1, 9.8], "low": [2.5, 10.4, 8.8], "high": [2.9, 11.3, 10.4],
                        "yearAgoEps": [2.4, 7.57, 11.1], "numberOfAnalysts": [29, 31, 36]},
                       index=["0q", "0y", "+1y"])
    trend = pd.DataFrame({"current": [11.1], "30daysAgo": [10.55], "90daysAgo": [10.42]}, index=["0y"])
    c = consensus(est, None, trend)
    assert c["eps_current_year"] == 11.1 and c["eps_next_year"] == 9.8 and c["eps_revision_90d"] == 0.0653
    assert consensus(None, None, None) == {}
    hist = pd.DataFrame({"surprisePercent": [0.13, 0.17, -0.05, 0.27]})
    assert surprises(hist) == {"quarters": 4, "beats": 3, "avg_surprise": 0.13, "last_surprise": 0.27}
    crowd = crowding({"shortPercentOfFloat": 0.0352, "sharesShort": 97, "sharesShortPriorMonth": 100}, None)
    assert crowd == {"short_pct_float": 0.0352, "short_interest_change_1m": -0.03}


def test_release_text_and_figures():
    text = to_text("<p>Net sales grew 7.1 percent to $32.1 billion.</p><script>x=1</script><p>EPS was $2.65.</p>")
    assert text == "Net sales grew 7.1 percent to $32.1 billion.\nEPS was $2.65."
    assert figures(text) == [2.65, 7.1, 32.1e9]
    long = "Results. " * 3000 + "\nOutlook: the company expects sales growth of 4 percent."
    cut = excerpt(long, 1000)
    assert len(cut) <= 1000 and cut.endswith("expects sales growth of 4 percent.")


def test_press_release_is_found_whatever_it_is_called():
    files = [{"name": "0001-26-000051-index.html", "size": "900"}, {"name": "ko-20261027.htm", "size": "40000"},
             {"name": "R1.htm", "size": "5000"}, {"name": "a2026q3earningsreleaseex-9.htm", "size": "300000"},
             {"name": "logo.jpg", "size": "1"}]
    assert pick_exhibit(files, "ko-20261027.htm", "0001-26-000051") == "a2026q3earningsreleaseex-9.htm"
    files.append({"name": "exhibit991-10302026.htm", "size": "100"})
    assert pick_exhibit(files, "ko-20261027.htm", "0001-26-000051") == "exhibit991-10302026.htm"
    assert pick_exhibit([{"name": "ko-20261027.htm", "size": "1"}], "ko-20261027.htm", "x") is None


def test_memo_carries_the_forecast_against_consensus():
    from src.memo import expectations
    sheet = {"AAA": {"forecast": forecast(metrics(), 1e9, STREET), "street": STREET}}
    lines = expectations(sheet, "AAA", "BBB")
    assert lines[0] == "## Against expectations"
    assert "| AAA, long | $5.50 | $5.00 | +10.0% | +0.0% | n/a |" in lines
    assert expectations({}, "AAA", "BBB") == []


def test_excel_model_matches_the_python_forecast(tmp_path):
    from io import BytesIO
    from openpyxl import load_workbook
    from src.model_xlsx import build
    f = forecast(metrics(), 1e9, STREET)
    result = {"run_id": "t", "risk_decision": {"long": "AAA", "short": "BBB"},
              "fact_sheet": {"AAA": {"company": "Aaa", "forecast": f, "street": STREET}, "BBB": {}}}
    wb = load_workbook(BytesIO(build(result)))
    ws = wb["AAA"]
    assert ws["B5"].value == 100_000 and ws["C15"].value == 0.10 and ws["C22"].value.startswith("=")
    assert "no forecast" in wb["Pair"]["A6"].value


def test_missing_share_count_never_breaks_the_memo():
    from src.memo import expectations
    f = forecast(metrics(), shares=None, street=STREET)
    assert f["base"]["eps"] is None and "eps_vs_consensus" not in f
    assert expectations({"AAA": {"forecast": f, "street": STREET}}, "AAA", "BBB") == []


def test_share_count_from_net_income_and_diluted_eps():
    from src.tools.sec import shares_from_eps
    eps = [{"start": "2025-01-01", "end": "2025-12-31", "val": 2.0, "form": "10-K", "filed": "2026-02-01",
            "accn": "x"}]
    facts = {"facts": {"us-gaap": {"EarningsPerShareDiluted": {"units": {"USD/shares": eps}}}}}
    m = {"net_income": {"values": [{"period_end": "2025-12-31", "value": 4e9}]}}
    assert shares_from_eps(facts, m) == 2e9
    assert shares_from_eps(facts, m, as_of="2026-01-15") is None      # the 10-K wasn't out yet
