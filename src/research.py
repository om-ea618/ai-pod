# Research phase: four independent agent calls run at the same time.
# fundamentals(A), fundamentals(B), market(A,B) and news(A,B) don't depend on
# each other, so there's no reason to wait for one before starting the next.

import logging
from concurrent.futures import ThreadPoolExecutor

from src.agents import fundamentals, market, news
from src.tracing import Timer, Tracer

log = logging.getLogger(__name__)


def run_research(a: str, b: str, tracer: Tracer, client=None) -> dict:
    a, b = a.upper(), b.upper()
    jobs = {
        f"fundamentals_{a}": lambda: fundamentals.run(a, tracer, client),
        f"fundamentals_{b}": lambda: fundamentals.run(b, tracer, client),
        "market": lambda: market.run(a, b, tracer, client),
        "news": lambda: news.run(a, b, tracer, client),
    }
    with Timer() as t, ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = {name: pool.submit(fn) for name, fn in jobs.items()}
        results = {name: f.result() for name, f in futures.items()}  # re-raises any failure

    tracer.log(event="phase", phase="research", seconds=t.seconds)
    reports = {name: r[0] for name, r in results.items()}
    sources = {name: r[1] for name, r in results.items()}  # raw data, kept for the fact-checker
    return {"reports": reports, "sources": sources, "seconds": t.seconds}
