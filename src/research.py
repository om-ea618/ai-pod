# Research phase: five independent agent calls run at the same time.
# fundamentals(A), fundamentals(B), market(A,B) and news(A,B) don't depend on
# each other, so there's no reason to wait for one before starting the next.

import logging
from concurrent.futures import ThreadPoolExecutor

from src.agents import earnings, fundamentals, market, news
from src.engine import AccountError
from src.schemas import EarningsReport, NewsReport, ReleaseRead
from src.tracing import Timer, Tracer

log = logging.getLogger(__name__)


def _optional(name: str, fn, empty, tracer: Tracer):
    """News and the earnings release are inputs the pod can do without. If one
    fails, carry on with an empty report that says so, instead of losing the run."""
    try:
        return fn()
    except AccountError:
        raise                       # no credit: stop now, don't carry on and fail later
    except Exception as e:
        log.warning("%s unavailable, continuing without it: %s", name, e)
        tracer.log(event="degraded", agent=name, error=str(e)[:300])
        return empty(str(e)[:120]), {"unavailable": True}


def _no_news(why: str) -> NewsReport:
    return NewsReport(relevant_headlines=[], ignored_count=0, catalysts=[],
                      summary="News was unavailable for this run.", confidence="low",
                      data_gaps=[f"no headlines were read: {why}"])


def _no_release(why: str) -> EarningsReport:
    return EarningsReport(companies=[ReleaseRead(ticker="n/a", period="n/a", filed="n/a",
                                                 results="No earnings release was read.", guidance="unclear",
                                                 guidance_detail="unknown")],
                          comparison="Earnings releases were unavailable for this run.", confidence="low",
                          data_gaps=[f"no earnings release was read: {why}"])


def _news(a, b, tracer, client, as_of):
    if as_of:
        raise LookupError(f"no archive of headlines as they stood on {as_of}")
    return news.run(a, b, tracer, client)


def run_research(a: str, b: str, tracer: Tracer, client=None, as_of: str | None = None) -> dict:
    a, b = a.upper(), b.upper()
    jobs = {
        f"fundamentals_{a}": lambda: fundamentals.run(a, tracer, client, as_of),
        f"fundamentals_{b}": lambda: fundamentals.run(b, tracer, client, as_of),
        "market": lambda: market.run(a, b, tracer, client, as_of),
        "news": lambda: _optional("news", lambda: _news(a, b, tracer, client, as_of), _no_news, tracer),
        "earnings": lambda: _optional("earnings", lambda: earnings.run(a, b, tracer, client, as_of),
                                      _no_release, tracer),
    }
    with Timer() as t, ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = {name: pool.submit(fn) for name, fn in jobs.items()}
        results = {name: f.result() for name, f in futures.items()}  # re-raises any failure

    tracer.log(event="phase", phase="research", seconds=t.seconds)
    reports = {name: r[0] for name, r in results.items()}
    sources = {name: r[1] for name, r in results.items()}  # raw data, kept for the fact-checker
    return {"reports": reports, "sources": sources, "seconds": t.seconds}
