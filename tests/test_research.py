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

    start = time.perf_counter()
    out = research.run_research("cost", "tgt", tracer)
    elapsed = time.perf_counter() - start

    assert set(out["reports"]) == {"fundamentals_COST", "fundamentals_TGT", "market", "news"}
    assert out["sources"]["market"] == {"src": "market"}
    assert elapsed < 0.9          # 4 x 0.3s one by one would be 1.2s+


def test_one_failure_fails_the_phase(tracer, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("SEC down")
    monkeypatch.setattr(research.fundamentals, "run", boom)
    monkeypatch.setattr(research.market, "run", slow("market", 0))
    monkeypatch.setattr(research.news, "run", slow("news", 0))
    with pytest.raises(RuntimeError, match="SEC down"):
        research.run_research("cost", "tgt", tracer)
