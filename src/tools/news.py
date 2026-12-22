# Recent headlines from Yahoo Finance. Headlines only: the agent summarizes
# them, it doesn't get to invent articles.

import logging
from datetime import datetime, timezone

import yfinance as yf

from src.tools.cache import cached

log = logging.getLogger(__name__)


def normalize_item(item: dict) -> dict | None:
    # yfinance has returned two different shapes over time; handle both
    c = item.get("content", item)
    title = c.get("title")
    if not title:
        return None
    provider = c.get("provider") or {}
    url = (c.get("canonicalUrl") or {}).get("url") or c.get("link")
    when = c.get("pubDate")
    if not when and c.get("providerPublishTime"):
        when = datetime.fromtimestamp(c["providerPublishTime"], tz=timezone.utc).isoformat()
    return {
        "title": title,
        "publisher": provider.get("displayName") or c.get("publisher"),
        "published": when,
        "url": url,
    }


@cached("news")
def get_news(ticker: str, limit: int = 10) -> list[dict]:
    try:
        raw = yf.Ticker(ticker).news or []
    except Exception as e:  # news is nice-to-have; never crash a run over it
        log.warning("news fetch failed for %s: %s", ticker, e)
        return []
    items = [n for n in (normalize_item(i) for i in raw) if n]
    return items[:limit]
