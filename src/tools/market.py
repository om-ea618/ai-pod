# Price-based stats for a pair of stocks, from Yahoo Finance via yfinance.

import logging

import numpy as np
import pandas as pd
import yfinance as yf
from tenacity import retry, stop_after_attempt, wait_exponential

from src.config import load_config
from src.tools.cache import cached

log = logging.getLogger(__name__)
TRADING_DAYS = 252


@retry(wait=wait_exponential(min=1, max=10), stop=stop_after_attempt(3), reraise=True)
def _download_closes(tickers: list[str], period: str, as_of: str | None = None,
                     adjusted: bool = True) -> pd.DataFrame:
    """Daily closes. With as_of, the window ends on that date, so nothing
    after it can leak into a backtest."""
    if as_of:
        end = pd.Timestamp(as_of)
        years = int(period.rstrip("y")) if period.endswith("y") else 1
        df = yf.download(tickers, start=end - pd.DateOffset(years=years), end=end + pd.Timedelta(days=1),
                         auto_adjust=adjusted, progress=False)
    else:
        df = yf.download(tickers, period=period, auto_adjust=adjusted, progress=False)
    closes = df["Close"]
    if isinstance(closes, pd.Series):
        closes = closes.to_frame(tickers[0])
    closes = closes.dropna(how="all")
    missing = [t for t in tickers if t not in closes.columns or closes[t].isna().all()]
    if missing:
        raise ValueError(f"No price data for {missing}")
    return closes


def _max_drawdown(prices: pd.Series) -> float:
    return float((prices / prices.cummax() - 1).min())


def compute_pair_stats(closes: pd.DataFrame, a: str, b: str, bench: str) -> dict:
    """Pure function: daily closes -> stats. Testable without the internet."""
    rets = closes.pct_change().dropna()
    var_b = rets[bench].var()

    def stock_stats(t):
        p = closes[t].dropna()

        def ret(days):
            return round(float(p.iloc[-1] / p.iloc[-days - 1] - 1), 4) if len(p) > days else None

        return {
            "last_price": round(float(p.iloc[-1]), 2),
            "return_1m": ret(21),
            "return_3m": ret(63),
            "return_6m": ret(126),
            "return_12m": round(float(p.iloc[-1] / p.iloc[0] - 1), 4),
            "volatility_annual": round(float(rets[t].std() * np.sqrt(TRADING_DAYS)), 4),
            "beta": round(float(rets[t].cov(rets[bench]) / var_b), 3) if var_b else None,
            "max_drawdown": round(_max_drawdown(p), 4),
        }

    spread = rets[a] - rets[b]  # daily return of long a / short b, $1 each side
    ratio = np.log(closes[a] / closes[b]).dropna()   # the pair's relative price
    window = ratio.tail(60)
    z = (ratio.iloc[-1] - window.mean()) / window.std() if window.std() > 0 else None
    pct = float((ratio <= ratio.iloc[-1]).mean())
    return {
        "as_of": str(closes.index[-1].date()),
        "benchmark": bench,
        "observations": int(len(rets)),
        "stocks": {a: stock_stats(a), b: stock_stats(b)},
        "pair": {
            "long": a,
            "short": b,
            "correlation": round(float(rets[a].corr(rets[b])), 3),
            "spread_volatility_annual": round(float(spread.std() * np.sqrt(TRADING_DAYS)), 4),
            "spread_return_12m": round(float((1 + spread).prod() - 1), 4),
            # how stretched the pair is now: + means the long is rich vs. the short
            "spread_zscore_60d": round(float(z), 2) if z is not None else None,
            "spread_percentile_12m": round(pct, 2),
        },
        "source": "Yahoo Finance daily adjusted closes",
    }


def pair_history(closes: pd.DataFrame, a: str, b: str, window: int = 60) -> dict:
    """Daily series for the charts: both stocks indexed to 100, and the rolling
    z-score of the pair's relative price. Pure function, same data as the stats."""
    px = closes[[a, b]].dropna()
    ratio = np.log(px[a] / px[b])
    z = (ratio - ratio.rolling(window).mean()) / ratio.rolling(window).std()
    return {
        "dates": [str(d.date()) for d in px.index],
        a: [round(float(v), 2) for v in px[a] / px[a].iloc[0] * 100],
        b: [round(float(v), 2) for v in px[b] / px[b].iloc[0] * 100],
        "zscore": [None if pd.isna(v) else round(float(v), 2) for v in z],
        "window": window,
    }


@cached("prices")
def get_pair_history(a: str, b: str) -> dict:
    cfg = load_config()["market"]
    a, b = a.upper(), b.upper()
    return pair_history(_download_closes([a, b], cfg["lookback"]), a, b)


def _market_cap(ticker: str) -> float | None:
    """Market cap from Yahoo. Valuation is optional: on any error, return None."""
    try:
        cap = yf.Ticker(ticker).info.get("marketCap")
        return float(cap) if cap and cap > 0 else None
    except Exception as e:
        log.warning("no market cap for %s: %s", ticker, e)
        return None


@cached("prices")
def get_pair_market_data(a: str, b: str, as_of: str | None = None, shares: dict | None = None) -> dict:
    """Live: market value from Yahoo. With as_of: share count from the SEC
    filing known that day times that day's unadjusted close."""
    cfg = load_config()["market"]
    a, b = a.upper(), b.upper()
    closes = _download_closes([a, b, cfg["benchmark"]], cfg["lookback"], as_of)
    stats = compute_pair_stats(closes, a, b, cfg["benchmark"])
    if as_of:
        raw = _download_closes([a, b], "1y", as_of, adjusted=False)
        for t in (a, b):
            n = (shares or {}).get(t)
            stats["stocks"][t]["market_cap"] = round(n * float(raw[t].dropna().iloc[-1]), 0) if n else None
        stats["source"] += f", window ending {as_of}"
    else:
        for t in (a, b):
            stats["stocks"][t]["market_cap"] = _market_cap(t)
    return stats
