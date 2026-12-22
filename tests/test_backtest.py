# The backtest's scoring, and that a historical run leaves no trace in the book.
import pandas as pd
import pytest

import src.orchestrator as orch
from src.backtest import cutoff_note, forward_spread, summarize
from tests.test_orchestrator import PM_GOOD, FakeClient, fake_research


def closes(long, short):
    idx = pd.bdate_range("2026-06-22", periods=len(long))
    return pd.DataFrame({"AAA": long, "BBB": short}, index=idx)


def test_forward_spread_is_long_minus_short():
    r = forward_spread(closes([100, 105, 110], [50, 50, 50]), "AAA", "BBB", stop=0.07)
    assert r["spread_return"] == 0.10 and not r["stopped"] and r["days"] == 2


def test_stop_caps_the_loss_even_if_the_spread_recovers():
    r = forward_spread(closes([100, 90, 120], [50, 50, 50]), "AAA", "BBB", stop=0.07)
    assert r["stopped"] and r["return_with_stop"] == -0.07 and r["spread_return"] == 0.20
    assert r["worst_point"] == -0.10


def test_summary_separates_trades_from_passes():
    rows = [{"decision": "trade", "spread_return": 0.10, "return_with_stop": 0.10, "leg_usd": 400_000},
            {"decision": "trade", "spread_return": -0.20, "return_with_stop": -0.07, "leg_usd": 400_000},
            {"decision": "pass", "spread_return": -0.05, "return_with_stop": -0.05, "leg_usd": 0},
            {"decision": "error", "title": "no data"}]
    s = summarize(rows)
    assert (s["trades"], s["passes"], s["trades_that_made_money"]) == (2, 1, 1)
    assert s["avg_trade_return"] == 0.015 and s["avg_pass_return"] == -0.05
    assert s["trade_pnl_usd"] == 12_000


def test_cutoff_note_says_which_side_of_the_line(monkeypatch):
    monkeypatch.setattr("src.backtest.load_config", lambda: {"models": {"training_cutoff": "2026-03-31"}})
    assert "can't know the outcome" in cutoff_note("2026-06-22")
    assert "may remember" in cutoff_note("2026-01-15")
    monkeypatch.setattr("src.backtest.load_config", lambda: {"models": {}})
    assert "not set" in cutoff_note("2026-06-22")


def test_historical_run_records_nothing_and_skips_the_book(tmp_path, monkeypatch):
    import src.tracing as tr
    monkeypatch.setattr(tr, "ROOT", tmp_path)
    monkeypatch.setattr(orch, "run_research", lambda a, b, tracer, client=None, as_of=None: fake_research(a, b, tracer))
    recorded = []
    monkeypatch.setattr(orch, "record_proposal", lambda *args: recorded.append(args) or True)
    r = orch.run_pod("AAA", "BBB", tr.Tracer("bt"), FakeClient([PM_GOOD]), as_of="2026-06-22")
    assert r["as_of"] == "2026-06-22" and recorded == []
    assert any("fund book not checked" in c.detail for c in r["risk_decision"].checks)
