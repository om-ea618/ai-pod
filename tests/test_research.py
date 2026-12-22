# The research phase should run its four agents in parallel and keep the
# raw source data next to each report.

import time

import pytest

import src.research as research
from src.tracing import Tracer


@pytest.fixture
def tracer(tmp_path, monkeypatch):
    import src.tracing as tr
    monkeypatch.setattr(tr, "ROOT", tmp_path)
    return Tracer("test-run")


def slow(name, delay=0.3):
    def run(*args, **kwargs):
        time.sleep(delay)
        return f"{name}-report", {"src": name}
    return run


def test_research_runs_in_parallel(tracer, monkeypatch):
    monkeypatch.setattr(research.fundamentals, "run", slow("fund"))
    monkeypatch.setattr(research.market, "run", slow("market"))
    monkeypatch.setattr(research.news, "run", slow("news"))
    monkeypatch.setattr(research.earnings, "run", slow("earnings"))

    start = time.perf_counter()
    out = research.run_research("cost", "tgt", tracer)
    elapsed = time.perf_counter() - start

    assert set(out["reports"]) == {"fundamentals_COST", "fundamentals_TGT", "market", "news", "earnings"}
    assert out["sources"]["market"] == {"src": "market"}
    assert elapsed < 0.9          # 5 x 0.3s one by one would be 1.5s+


def test_one_failure_fails_the_phase(tracer, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("SEC down")
    monkeypatch.setattr(research.fundamentals, "run", boom)
    monkeypatch.setattr(research.market, "run", slow("market", 0))
    monkeypatch.setattr(research.news, "run", slow("news", 0))
    with pytest.raises(RuntimeError, match="SEC down"):
        research.run_research("cost", "tgt", tracer)


def test_pod_carries_on_when_news_fails(monkeypatch, tmp_path):
    import src.research as research
    import src.tracing as tr
    monkeypatch.setattr(tr, "ROOT", tmp_path)
    monkeypatch.setattr(research.fundamentals, "run", lambda t, *rest: (f"report {t}", {"ticker": t}))
    monkeypatch.setattr(research.market, "run", lambda a, b, *rest: ("market report", {}))

    def broken(*args):
        raise ConnectionError("yahoo is down")
    monkeypatch.setattr(research.news, "run", broken)
    monkeypatch.setattr(research.earnings, "run", broken)

    tracer = tr.Tracer("t")
    out = research.run_research("AAA", "BBB", tracer)
    assert out["reports"]["news"].confidence == "low"
    assert out["reports"]["fundamentals_AAA"] == "report AAA"
    assert out["reports"]["earnings"].confidence == "low"
    assert {r["agent"] for r in tracer.records if r.get("event") == "degraded"} == {"news", "earnings"}
