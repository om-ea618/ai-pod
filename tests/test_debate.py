# End-to-end wiring of the debate phase with a fake Claude.

from types import SimpleNamespace

import pytest

from src.debate import run_debate
from src.tracing import Tracer

OUTPUTS = {
    "bull": {"long": "AAA", "short": "BBB", "thesis": "AAA executes better.",
             "arguments": [{"point": "growth", "evidence": "AAA.ratios.revenue_growth"},
                           {"point": "cash", "evidence": "AAA.latest.cash"}],
             "key_numbers": [{"label": "AAA growth", "value": 0.1, "path": "AAA.ratios.revenue_growth"},
                             {"label": "corr", "value": 0.6, "path": "market.pair.correlation"}],
             "horizon_months": 6, "what_would_prove_me_wrong": ["BBB margins recover"], "conviction": 7},
    "bear": {"verdict": "thesis_weak",
             "counter_arguments": [{"point": "momentum", "evidence": "x"}, {"point": "crowded", "evidence": "y"}],
             "biggest_risk": "BBB momentum", "conviction_against": 5,
             "key_numbers": [{"label": "corr", "value": 0.6, "path": "market.pair.correlation"}]},
    "risk": {"risks": ["momentum"], "risk_level": "medium", "size_multiplier": 0.5,
             "stop_loss_pct": 0.06, "veto": False},
}


class FakeClient:
    def __init__(self):
        self.messages = self
        self.agents = []

    def create(self, system, **kw):
        agent = next(a for a in OUTPUTS if f"You are the {a}" in system or
                     (a == "risk" and "risk manager" in system))
        self.agents.append(agent)
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", id="t", input=OUTPUTS[agent])],
                               usage=SimpleNamespace(input_tokens=10, output_tokens=5))


@pytest.fixture
def tracer(tmp_path, monkeypatch):
    import src.tracing as tr
    monkeypatch.setattr(tr, "ROOT", tmp_path)
    return Tracer("t")


def test_debate_runs_in_order_and_sizes_in_code(tracer):
    fund = lambda t: {"ticker": t, "company": t, "ratios": {"revenue_growth": 0.1},
                      "metrics": {"cash": {"values": [{"value": 5}], "stale": False}}}
    research = {"reports": {}, "sources": {
        "fundamentals_AAA": fund("AAA"), "fundamentals_BBB": fund("BBB"),
        "market": {"as_of": "2026-12-21", "stocks": {"AAA": {}, "BBB": {}},
                   "pair": {"correlation": 0.6, "spread_volatility_annual": 0.30}}}}
    client = FakeClient()
    out = run_debate(research, tracer, client)
    assert client.agents == ["bull", "bear", "risk"]
    rd = out["risk_decision"]
    assert rd.approved and rd.long == "AAA" and rd.long_usd == 500_000   # 1M x 0.5
