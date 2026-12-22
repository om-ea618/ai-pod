# Whole pod end to end with a fake Claude and fake data: checks the order of
# agents, the fact-check revision loop, and that code overrides the PM.

from types import SimpleNamespace

import pytest

import src.orchestrator as orch
from tests.test_debate import OUTPUTS as DEBATE

PM_BAD = {"decision": "trade", "long": "AAA", "short": "BBB", "conviction": 6,
          "title": "Long AAA / short BBB", "thesis": "AAA revenue grew 99%.",
          "reasons": ["growth", "cash"], "bear_response": "accepted", "risks": ["momentum"],
          "exit_plan": "stop at the risk limit",
          "key_numbers": [{"label": "g", "value": 0.1, "path": "AAA.ratios.revenue_growth"},
                          {"label": "c", "value": 0.6, "path": "market.pair.correlation"},
                          {"label": "cash", "value": 5, "path": "AAA.latest.cash"}]}
PM_GOOD = {**PM_BAD, "thesis": "AAA revenue grew 10%."}


class FakeClient:
    def __init__(self, pm_outputs):
        self.messages = self
        self.pm_outputs = list(pm_outputs)
        self.agents = []

    def create(self, system, **kw):
        if "portfolio manager" in system:
            agent, out = "pm", self.pm_outputs.pop(0)
        else:
            agent = next(a for a in DEBATE if f"You are the {a}" in system or
                         (a == "risk" and "risk manager" in system))
            out = DEBATE[agent]
        self.agents.append(agent)
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", id="t", input=out)],
                               usage=SimpleNamespace(input_tokens=10, output_tokens=5))


def fake_research(a, b, tracer, client=None, as_of=None):
    fund = lambda t: {"ticker": t, "company": t, "ratios": {"revenue_growth": 0.1},
                      "metrics": {"cash": {"values": [{"value": 5}], "stale": False}}}
    return {"reports": {}, "seconds": 0.1, "sources": {
        "fundamentals_AAA": fund("AAA"), "fundamentals_BBB": fund("BBB"),
        "market": {"as_of": "2026-12-21", "stocks": {"AAA": {}, "BBB": {}},
                   "pair": {"correlation": 0.6, "spread_volatility_annual": 0.30}}}}


@pytest.fixture
def tracer(tmp_path, monkeypatch):
    import src.tracing as tr
    monkeypatch.setattr(tr, "ROOT", tmp_path)
    monkeypatch.setattr(orch, "run_research", fake_research)
    return tr.Tracer("t")


def test_pm_gets_sent_back_when_text_has_a_wrong_number(tracer):
    client = FakeClient([PM_BAD, PM_GOOD])
    r = orch.run_pod("AAA", "BBB", tracer, client)
    assert client.agents == ["bull", "bear", "risk", "pm", "pm"]
    assert r["fact_check"].status == "pass"
    assert r["pm"].decision == "trade"
    assert "Long AAA" in r["memo"] and (tracer.dir / "memo.md").exists()


def test_code_overrides_pm_when_risk_rejected(tracer, monkeypatch):
    vetoed = {**DEBATE["risk"], "veto": True, "veto_reason": "too crowded"}
    monkeypatch.setitem(DEBATE, "risk", vetoed)
    r = orch.run_pod("AAA", "BBB", tracer, FakeClient([PM_GOOD]))
    assert r["risk_decision"].approved is False
    assert r["pm"].decision == "pass"


def test_bad_pairs_are_stopped_before_any_model_call():
    from src.preflight import PodInputError, check_pair

    def fundamentals(t):
        if t == "ZZZZ":
            raise ValueError("not found")
        return {"metrics": {"revenue": {"values": [{"value": 1}] if t != "SPY" else []}}}

    for a, b, words in [("COST", "COST", "two different"), ("C0ST!", "TGT", "doesn't look like"),
                        ("ZZZZ", "TGT", "SEC's company list"), ("COST", "SPY", "no recent 10-K")]:
        with pytest.raises(PodInputError, match=words):
            check_pair(a, b, fundamentals)
    check_pair("cost", " tgt ", fundamentals)      # tidy input is fine


def test_failed_run_is_written_to_the_trace(tracer):
    class Broken:
        messages = property(lambda self: self)
        def create(self, **kw):
            raise RuntimeError("api down")
    with pytest.raises(RuntimeError):
        orch.run_pod("AAA", "BBB", tracer, Broken())
    assert any(r.get("event") == "run_failed" for r in tracer.records)
