# Marks past calls to market: what the long/short spread has done since the
# pod made its decision. For a trade that is paper P&L; for a pass it is
# what the pod stayed out of. A few days of this proves nothing about skill,
# but it means every call is on the record and gets scored.

import logging

import yfinance as yf

from src.tools.cache import cached

log = logging.getLogger(__name__)


def spread_since(entry_long: float, entry_short: float, now_long: float, now_short: float) -> float:
    """Return of $1 long and $1 short since entry: long's return minus short's."""
    return (now_long / entry_long - 1) - (now_short / entry_short - 1)


@cached("prices")
def last_prices(tickers: tuple[str, ...]) -> dict:
    closes = yf.download(list(tickers), period="5d", auto_adjust=True, progress=False)["Close"]
    if hasattr(closes, "columns"):
        return {t: round(float(closes[t].dropna().iloc[-1]), 2) for t in closes.columns}
    return {tickers[0]: round(float(closes.dropna().iloc[-1]), 2)}


def mark(result: dict, prices: dict) -> float | None:
    """Spread return since the run, or None if either price is missing."""
    rd, market = result["risk_decision"], result["fact_sheet"].get("market", {})
    try:
        return round(spread_since(market[rd["long"]]["last_price"], market[rd["short"]]["last_price"],
                                  prices[rd["long"]], prices[rd["short"]]), 4)
    except (KeyError, TypeError, ZeroDivisionError):
        return None
