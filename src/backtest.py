# Runs the pod as of a past date and scores the calls against what happened.
#
#   python -m src.backtest --date 2026-06-22                 (default pairs)
#   python -m src.backtest --date 2026-06-22 COST:TGT KO:PEP
#
# On that date the pod sees only what existed then: SEC filings made on or
# before it, prices up to it, share counts from filings known that day. It
# reads no news (there is no archive of headlines as they stood) and doesn't
# touch the fund book. Then the code looks at what the spread did next.
#
# One leak can't be closed from here: the model itself. If its training data
# runs past the test date, it may remember what happened. So only dates after
# the models' training cutoff are a clean test. Set models.training_cutoff in
# config.yaml (it's on the provider's model page) and the report says which
# side of the line the test date falls on.

import argparse
import json
import sys
import uuid
from datetime import date, timedelta

import pandas as pd

from src.config import ROOT, load_config
from src.engine import AccountError
from src.orchestrator import run_pod
from src.scan import DEFAULT_PAIRS
from src.tools.market import _download_closes
from src.tracing import Tracer


def forward_spread(closes: pd.DataFrame, long: str, short: str, stop: float) -> dict:
    """What $1 long and $1 short did over the window, and whether the stop was hit.
    closes starts on the decision date. Pure function."""
    px = closes[[long, short]].dropna()
    path = (px[long] / px[long].iloc[0] - 1) - (px[short] / px[short].iloc[0] - 1)
    hit = path[path <= -stop]
    final = float(path.iloc[-1])
    return {"spread_return": round(final, 4),
            "stopped": not hit.empty,
            "return_with_stop": round(-stop if not hit.empty else final, 4),
            "worst_point": round(float(path.min()), 4),
            "from": str(px.index[0].date()), "to": str(px.index[-1].date()), "days": int(len(px) - 1)}


def summarize(rows: list[dict]) -> dict:
    """Trades against passes, in the direction the bull chose each time."""
    scored = [r for r in rows if r.get("spread_return") is not None]
    trades = [r for r in scored if r["decision"] == "trade"]
    passes = [r for r in scored if r["decision"] == "pass"]
    mean = lambda xs: round(sum(xs) / len(xs), 4) if xs else None
    return {
        "pairs": len(rows), "scored": len(scored), "trades": len(trades), "passes": len(passes),
        "trades_that_made_money": sum(r["return_with_stop"] > 0 for r in trades),
        "avg_trade_return": mean([r["return_with_stop"] for r in trades]),
        "avg_pass_return": mean([r["spread_return"] for r in passes]),
        "avg_all_pairs": mean([r["spread_return"] for r in scored]),
        "trade_pnl_usd": round(sum(r["leg_usd"] * r["return_with_stop"] for r in trades), 0),
    }


def cutoff_note(as_of: str) -> str:
    cutoff = load_config()["models"].get("training_cutoff")
    if not cutoff:
        return ("Training cutoff not set in config.yaml. If the models were trained on data after "
                f"{as_of}, they may remember the outcome, and this is not a clean test.")
    if as_of > str(cutoff):
        return f"Test date {as_of} is after the models' training cutoff ({cutoff}): the models can't know the outcome."
    return (f"Test date {as_of} is on or before the models' training cutoff ({cutoff}): the models may "
            "remember what happened. Treat this as a test of the plumbing, not of judgment.")


def run(as_of: str, pairs: list[str], horizon_days: int, client=None) -> dict:
    end = str(min(date.fromisoformat(as_of) + timedelta(days=horizon_days), date.today()))
    rows = []
    for p in pairs:
        a, b = p.upper().split(":")
        print(f"{as_of}  {a} / {b} ...", flush=True)
        row = {"pair": f"{a}/{b}"}
        try:
            tracer = Tracer(f"bt-{as_of.replace('-', '')}-{a}-{b}-{uuid.uuid4().hex[:4]}")
            r = run_pod(a, b, tracer, client, as_of=as_of)
            pm, rd = r["pm"], r["risk_decision"]
            row.update(run_id=r["run_id"], long=rd.long, short=rd.short, decision=pm.decision,
                       conviction=pm.conviction, leg_usd=rd.long_usd if pm.decision == "trade" else 0.0,
                       risk_approved=rd.approved, title=pm.title)
            closes = _download_closes([rd.long, rd.short], "1y", end)
            closes = closes[closes.index >= pd.Timestamp(as_of)]
            row.update(forward_spread(closes, rd.long, rd.short, rd.stop_loss_pct or 0.10))
        except AccountError as e:                   # no credit: stop rather than fail every pair
            row.update(decision="error", title=str(e)[:120])
            rows.append(row)
            print(f"\n{e}")
            break
        except Exception as e:                      # one bad pair shouldn't end the test
            row.update(decision="error", title=str(e)[:120])
        rows.append(row)

    report = {"as_of": as_of, "scored_to": end, "note": cutoff_note(as_of),
              "summary": summarize(rows), "rows": rows}
    out = ROOT / "runs" / f"backtest-{as_of}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=2, default=str))
    return report


def as_text(report: dict) -> str:
    s = report["summary"]
    pct = lambda v: "n/a" if v is None else f"{v:+.2%}"
    lines = [f"Backtest as of {report['as_of']}, scored to {report['scored_to']}", report["note"], "",
             f"{s['pairs']} pairs: {s['trades']} trades, {s['passes']} passes",
             f"Trades that made money: {s['trades_that_made_money']} of {s['trades']}",
             f"Average spread return, trades (with stop): {pct(s['avg_trade_return'])}",
             f"Average spread return, passes:             {pct(s['avg_pass_return'])}",
             f"Average spread return, every pair:         {pct(s['avg_all_pairs'])}",
             f"Paper P&L on trades: ${s['trade_pnl_usd']:,.0f}", ""]
    for r in report["rows"]:
        if r["decision"] == "error":
            lines.append(f"  {r['pair']:10} error: {r['title']}")
        else:
            lines.append(f"  long {r['long']:5} short {r['short']:5} {r['decision']:5} {r['conviction']}/10  "
                         f"spread {pct(r.get('spread_return'))}" + ("  (stop hit)" if r.get("stopped") else ""))
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Run the pod as of a past date and score the calls.")
    ap.add_argument("--date", required=True, help="decision date, YYYY-MM-DD")
    ap.add_argument("--horizon-days", type=int, default=182, help="calendar days to score over (default 182)")
    ap.add_argument("pairs", nargs="*", help="LONG:SHORT pairs; default is the scan list")
    args = ap.parse_args()
    if args.date >= str(date.today()):
        sys.exit("The date must be in the past.")
    result = run(args.date, args.pairs or DEFAULT_PAIRS, args.horizon_days)
    print("\n" + as_text(result) + f"\n\nsaved: runs/backtest-{args.date}.json")
