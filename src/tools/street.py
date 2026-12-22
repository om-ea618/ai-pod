# What the market already expects and how crowded each stock is, from Yahoo
# Finance: consensus estimates, how they've moved, the record of earnings
# surprises, short interest and institutional ownership.
#
# These are today's numbers. Yahoo keeps no history of them, so a backtest
# runs without this section rather than use figures from after its date.

import logging
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf

from src.tools.cache import cached

log = logging.getLogger(__name__)


def _num(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(v) else v


def _row(df, period: str) -> dict:
    if df is None or getattr(df, "empty", True) or period not in df.index:
        return {}
    return {k: _num(v) for k, v in df.loc[period].items() if _num(v) is not None}


def consensus(estimates: pd.DataFrame | None, revenue: pd.DataFrame | None, trend: pd.DataFrame | None) -> dict:
    """Current fiscal year ("0y") consensus, plus how the EPS estimate has moved."""
    eps, rev, tr = _row(estimates, "0y"), _row(revenue, "0y"), _row(trend, "0y")
    out = {}
    if "avg" in eps:
        out.update(eps_current_year=round(eps["avg"], 2), eps_low=eps.get("low"), eps_high=eps.get("high"),
                   eps_analysts=eps.get("numberOfAnalysts"), eps_last_year=eps.get("yearAgoEps"))
    if "avg" in rev:
        out.update(revenue_current_year=rev["avg"], revenue_growth_expected=_round(rev.get("growth")))
    nxt = _row(estimates, "+1y")
    if "avg" in nxt:
        out["eps_next_year"] = round(nxt["avg"], 2)
    now, ago = tr.get("current"), tr.get("90daysAgo")
    if now and ago:
        out["eps_revision_90d"] = round(now / ago - 1, 4)    # + means analysts have been raising
    ago30 = tr.get("30daysAgo")
    if now and ago30:
        out["eps_revision_30d"] = round(now / ago30 - 1, 4)
    return {k: v for k, v in out.items() if v is not None}


def _round(v, n=4):
    return None if v is None else round(v, n)


def surprises(history: pd.DataFrame | None) -> dict:
    """The last four quarters of reported EPS against the estimate."""
    if history is None or getattr(history, "empty", True):
        return {}
    s = pd.to_numeric(history.get("surprisePercent"), errors="coerce").dropna().tail(4)
    if s.empty:
        return {}
    return {"quarters": int(len(s)), "beats": int((s > 0).sum()),
            "avg_surprise": round(float(s.mean()), 4), "last_surprise": round(float(s.iloc[-1]), 4)}


def crowding(info: dict, holders: pd.DataFrame | None) -> dict:
    """Short interest and who owns the stock. Borrow cost isn't available free;
    short interest as a share of the float is the usual stand-in."""
    out = {"short_pct_float": _round(_num(info.get("shortPercentOfFloat"))),
           "days_to_cover": _round(_num(info.get("shortRatio")), 2),
           "institutional_pct": _round(_num(info.get("heldPercentInstitutions")))}
    now, before = _num(info.get("sharesShort")), _num(info.get("sharesShortPriorMonth"))
    if now and before:
        out["short_interest_change_1m"] = round(now / before - 1, 4)
    stamp = _num(info.get("dateShortInterest"))
    if stamp:
        out["short_interest_date"] = datetime.fromtimestamp(stamp, timezone.utc).date().isoformat()
    if holders is not None and not getattr(holders, "empty", True):
        top = holders.head(5)
        out["top_holders"] = [{"holder": str(r.get("Holder")), "pct_held": _round(_num(r.get("pctHeld"))),
                               "change_last_quarter": _round(_num(r.get("pctChange")))}
                              for _, r in top.iterrows()]
        if "Date Reported" in top:
            out["holders_as_of"] = str(pd.to_datetime(top["Date Reported"]).max().date())
    return {k: v for k, v in out.items() if v is not None}


def _safe(fn, default):
    try:
        return fn()
    except Exception as e:                 # Yahoo drops fields without warning
        log.warning("street data: %s", e)
        return default


@cached("street")
def get_street(ticker: str) -> dict:
    t = yf.Ticker(ticker)
    info = _safe(lambda: t.info, {}) or {}
    out = {
        "consensus": consensus(_safe(lambda: t.earnings_estimate, None), _safe(lambda: t.revenue_estimate, None),
                               _safe(lambda: t.eps_trend, None)),
        "surprises": surprises(_safe(lambda: t.earnings_history, None)),
        "crowding": crowding(info, _safe(lambda: t.institutional_holders, None)),
        "shares_outstanding": _num(info.get("sharesOutstanding")),
        "analysts": {k: v for k, v in {"recommendation_mean": _round(_num(info.get("recommendationMean")), 2),
                                       "target_mean_price": _round(_num(info.get("targetMeanPrice")), 2),
                                       "forward_pe": _round(_num(info.get("forwardPE")), 1)}.items() if v is not None},
        "source": "Yahoo Finance consensus, short interest and 13F holdings",
    }
    return out
