# AI Pod dashboard.
#   streamlit run app.py
#
# Home shows every past run and the ideas waiting for review. Opening a run
# (or starting one from the sidebar) shows the ticket, each step of the
# pipeline, and the memo, debate, comparison and audit trail behind it.
# Everything on screen is read from the run's own files in runs/<run_id>/.

import json
import threading
import time
from datetime import datetime
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from src.book import list_proposals, team_exposure
from src.config import ROOT, load_config
from src.evidence import cited_numbers, typical_swing, valuation_lines
from src.followup import ask, history
from src.model_xlsx import build as build_xlsx
from src.memo import pretty
from src.orchestrator import run_pod
from src.preflight import PodInputError, check_pair
from src.track import last_prices, mark
from src.tracing import Tracer

st.set_page_config(page_title="AI Pod", layout="wide")
RUNS = ROOT / "runs"

INK, MUTED, RULE, ACCENT = "#15181D", "#5C6570", "#D9DDE2", "#1D3F6E"
SERIES = ["#257de0", "#f47230"]          # long, short

st.markdown(f"""<style>
.block-container {{ padding-top: 2.2rem; max-width: 1280px; }}
.pod-head {{ display:flex; justify-content:space-between; align-items:baseline;
            border-bottom:2px solid {INK}; padding-bottom:.45rem; margin-bottom:1.1rem; }}
.pod-head .name {{ font-weight:600; font-size:1.05rem; }}
.pod-head .book {{ color:{MUTED}; font-size:.87rem; font-variant-numeric:tabular-nums; }}
.ticket .top {{ display:flex; justify-content:space-between; align-items:center; gap:1rem; }}
.ticket .pair {{ font-size:2.1rem; font-weight:600; letter-spacing:-.01em; line-height:1.15; }}
.ticket .pair span {{ color:{MUTED}; font-weight:400; }}
.stamp {{ font-size:1.05rem; font-weight:600; padding:.3rem .95rem; border:2px solid {INK}; white-space:nowrap; }}
.stamp.trade {{ background:{ACCENT}; border-color:{ACCENT}; color:#fff; }}
.stamp.running {{ border-color:{RULE}; color:{MUTED}; }}
.ticket .headline {{ margin:.35rem 0 .9rem; font-size:1.02rem; max-width:62rem; }}
table.pod {{ width:100%; border-collapse:collapse; font-size:.88rem; font-variant-numeric:tabular-nums; }}
table.pod th {{ text-align:left; font-weight:500; color:{MUTED}; padding:.3rem .7rem .3rem 0;
               border:none; border-bottom:1px solid {INK}; white-space:nowrap; }}
table.pod td {{ padding:.34rem .7rem .34rem 0; border:none; border-bottom:1px solid {RULE}; vertical-align:top; }}
table.pod td.num, table.pod th.num {{ text-align:right; padding-right:1.4rem; }}
table.pod tr.group td {{ font-weight:600; padding-top:.8rem; border-bottom:1px solid {INK}; }}
table.facts td {{ font-size:1.02rem; font-weight:500; border-bottom:none; padding-top:.15rem; }}
table.facts th {{ border-bottom:none; padding-bottom:0; }}
table.steps {{ table-layout:fixed; }}
table.steps td.result {{ overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
.dot {{ display:inline-block; width:.55rem; height:.55rem; margin-right:.45rem; background:{INK}; }}
.dot.working {{ background:{ACCENT}; animation:blink 1s steps(2) infinite; }}
.dot.waiting {{ background:#fff; border:1px solid {MUTED}; }}
.dot.failed {{ background:#dc3c3d; }}
@keyframes blink {{ 50% {{ opacity:.25; }} }}
@media (prefers-reduced-motion: reduce) {{ .dot.working {{ animation:none; }} }}
.fail {{ color:#B3261E; font-weight:600; }}
.note {{ color:{MUTED}; font-size:.87rem; }}
.ticket .scale {{ color:{MUTED}; font-size:.84rem; margin:.5rem 0 1rem; max-width:62rem; }}
.st-key-memo p, .st-key-memo li {{ font-family:"IBM Plex Serif", Georgia, serif; font-size:1.02rem;
                                  line-height:1.62; max-width:43rem; }}
.st-key-memo h2 {{ margin-top:.6rem; }}
.st-key-memo table {{ font-variant-numeric:tabular-nums; font-size:.88rem; }}
.st-key-evidence p {{ max-width:46rem; }}
table.pod a {{ color:{ACCENT}; }}
table.cmp td:first-child {{ white-space:nowrap; }}
</style>""", unsafe_allow_html=True)


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def money(x: float) -> str:
    if abs(x) >= 1e9:
        return f"${x / 1e9:,.1f}B"
    return f"${x / 1e6:,.1f}M" if abs(x) >= 1e6 else f"${x:,.0f}"


# ---------- reading runs ----------
def run_time(run_id: str) -> str:
    try:
        return datetime.strptime(run_id[:15], "%Y%m%d-%H%M%S").strftime("%d %b %H:%M")
    except ValueError:
        return run_id


def load_run(run_id: str) -> dict:
    d = RUNS / run_id
    r = json.loads((d / "result.json").read_text())
    r["memo"] = (d / "memo.md").read_text() if (d / "memo.md").exists() else ""
    r["trace"] = [json.loads(line) for line in (d / "trace.jsonl").read_text().splitlines() if line]
    r["history"] = json.loads((d / "history.json").read_text()) if (d / "history.json").exists() else None
    return r


@st.cache_data(ttl=900, show_spinner=False)
def current_prices(tickers: tuple[str, ...]) -> dict:
    """Latest closes for the track record. Empty if Yahoo can't be reached."""
    try:
        return last_prices(tickers)
    except Exception:
        return {}


@st.cache_data(ttl=5, show_spinner=False)
def all_runs() -> pd.DataFrame:
    rows, results = [], []
    for path in sorted(RUNS.glob("*/result.json"), reverse=True) if RUNS.exists() else []:
        if path.parent.name.startswith("bt-"):
            continue                                  # historical test runs are listed under Backtest
        try:
            r = json.loads(path.read_text())
            pm, rd, fc = r["pm"], r["risk_decision"], r["fact_check"]
        except (ValueError, KeyError):
            continue                                  # a half-written or older run
        trade = pm["decision"] == "trade"
        results.append(r)
        rows.append({
            "run_id": r["run_id"], "Run": run_time(r["run_id"]),
            "Long": rd["long"], "Short": rd["short"],
            "Decision": "Trade" if trade else "Pass",
            "Conviction": pm["conviction"],
            "Per leg": f"${rd['long_usd']:,.0f}" if trade else "",
            "Risk": "approved" if rd["approved"] else "rejected",
            "Numbers verified": f"{fc['verified']}/{fc['checked']}",
            "Headline": pm["title"],
            "leg": rd["long_usd"] if trade else 0.0,
        })
    tickers = tuple(sorted({t for r in results for t in (r["risk_decision"]["long"], r["risk_decision"]["short"])}))
    prices = current_prices(tickers) if tickers else {}
    for row, r in zip(rows, results):
        row["since"] = mark(r, prices)
    return pd.DataFrame(rows)


# ---------- the pipeline table ----------
STEPS = [("research", "Research, five agents at once"), "fundamentals_A", "fundamentals_B", "market", "news",
         "earnings",
         ("decision", "Debate and decision, in order"), "bull", "bear", "risk", "risk_code", "pm", "fact_check"]
RESEARCH = ["fundamentals_A", "fundamentals_B", "market", "news", "earnings"]
ORDERED = ["bull", "bear", "risk", "risk_code", "pm", "fact_check"]
NAMES = {"market": "Market analyst", "news": "News analyst", "earnings": "Earnings release reader", "bull": "Bull", "bear": "Bear",
         "risk": "Risk manager", "risk_code": "Risk limits and fund book", "pm": "Portfolio manager",
         "fact_check": "Fact check"}


def step_states(records: list[dict], a: str) -> dict:
    states: dict = {}
    for r in records:
        ev = r.get("event")
        if ev == "agent_call":
            out = r.get("output") or {}
            key = r["agent"]
            if key == "fundamentals":
                key = "fundamentals_A" if str(out.get("ticker", "")).upper() == a else "fundamentals_B"
            s = states.setdefault(key, {"tries": 0, "seconds": 0.0})
            s["tries"] += 1
            s["seconds"] += r.get("seconds") or 0
            s["model"] = r.get("model", "")
            if r.get("valid"):
                s.update(done=True, out=out)
        elif ev == "degraded":
            states[r["agent"]] = {"done": True, "skipped": True, "out": {}}
        elif ev == "risk_decision":
            states["risk_code"] = {"done": True, "out": r, "model": "code"}
        elif ev == "fact_check":
            states["fact_check"] = {"done": True, "out": r, "model": "code", "tries": r.get("attempt", 1)}
        elif ev == "run_failed":
            states["_failed"] = r.get("error", "")
    return states


def status_of(key: str, states: dict) -> str:
    s = states.get(key, {})
    if s.get("skipped"):
        return "skipped"
    if s.get("done"):
        return "done"
    research_done = all(states.get(k, {}).get("done") for k in RESEARCH)
    working = key in RESEARCH or (research_done and key == next(
        (k for k in ORDERED if not states.get(k, {}).get("done")), None))
    if working:
        return "failed" if "_failed" in states else "working"
    return "waiting"


def result_line(key: str, o: dict) -> str:
    if key.startswith("fundamentals"):
        return f"Quality {o.get('quality_score')}/10. {o.get('summary', '')}"
    if key == "market":
        return o.get("relative_strength", "")
    if key == "news":
        return o.get("summary", "") or "No news read for this run."
    if key == "earnings":
        return o.get("comparison", "") or "No earnings release read for this run."
    if key == "bull":
        return f"Long {o.get('long')} / short {o.get('short')}, conviction {o.get('conviction')}/10. {o.get('thesis', '')}"
    if key == "bear":
        return (f"{str(o.get('verdict', '')).replace('_', ' ').capitalize()}, "
                f"{o.get('conviction_against')}/10 against. {o.get('biggest_risk', '')}")
    if key == "risk":
        veto = "vetoed" if o.get("veto") else "no veto"
        return (f"{str(o.get('risk_level', '')).capitalize()} risk, size x{o.get('size_multiplier')}, "
                f"stop {o.get('stop_loss_pct', 0):.0%}, {veto}")
    if key == "risk_code":
        failed = [f"{c['rule']} ({c['detail']})" for c in o.get("checks", []) if not c["passed"]]
        if not o.get("approved"):
            return "Rejected. Failed: " + "; ".join(failed)
        return f"Approved at {money(o.get('long_usd', 0))} per leg, stop {o.get('stop_loss_pct', 0):.0%}"
    if key == "pm":
        return f"{str(o.get('decision', '')).capitalize()}, conviction {o.get('conviction')}/10. {o.get('title', '')}"
    if key == "fact_check":
        issues = len(o.get("failed", [])) + len(o.get("unverified_text", []))
        tail = f", {issues} sent back to the PM" if issues else ""
        return f"{o.get('verified')} of {o.get('checked')} cited numbers match the data{tail}"
    return ""


def steps_table(states: dict, a: str, b: str) -> str:
    rows = []
    for step in STEPS:
        if isinstance(step, tuple):
            rows.append(f'<tr class="group"><td colspan="5">{step[1]}</td></tr>')
            continue
        s, status = states.get(step, {}), status_of(step, states)
        name = (f"Fundamentals, {a if step == 'fundamentals_A' else b}"
                if step.startswith("fundamentals") else NAMES[step])
        label = status + (f", {s['tries']} tries" if status == "done" and s.get("tries", 1) > 1 else "")
        model = s.get("model", "").replace("claude-", "").split("-")[0] if s.get("model") else ""
        secs = f"{s['seconds']:.0f}s" if s.get("seconds") else ""
        line = escape(result_line(step, s["out"])) if s.get("done") else ""
        rows.append(f'<tr><td>{escape(name)}</td><td><span class="dot {status}"></span>{label}</td>'
                    f'<td>{model}</td><td class="num">{secs}</td>'
                    f'<td class="result" title="{line}">{line}</td></tr>')
    return ('<table class="pod steps"><colgroup><col style="width:17%"><col style="width:11%">'
            '<col style="width:7%"><col style="width:6%"><col></colgroup>'
            '<tr><th>Step</th><th>Status</th><th>Model</th>'
            '<th class="num">Time</th><th>Result</th></tr>' + "".join(rows) + "</table>")


# ---------- one run ----------
def ticket(r: dict) -> str:
    pm, rd, fc, t = r["pm"], r["risk_decision"], r["fact_check"], r["totals"]
    trade = pm["decision"] == "trade"
    months = r["bull"].get("horizon_months", 6)
    vol = r["fact_sheet"].get("market", {}).get("pair", {}).get("spread_volatility_annual")
    swing = money(typical_swing(rd["long_usd"], vol, months)) if trade and vol else "n/a"
    facts = [("Conviction", f"{pm['conviction']} of 10"),
             ("Per leg", money(rd["long_usd"]) if trade else "No position"),
             ("Stop on the spread", f"{rd['stop_loss_pct']:.0%}" if trade else "n/a"),
             ("Loss at the stop", money(rd["max_loss_usd"]) if trade else "n/a"),
             (f"Typical {months}-month swing", f"+/- {swing}" if trade and vol else "n/a"),
             ("Risk limits", "Approved" if rd["approved"] else '<span class="fail">Rejected</span>'),
             ("Cited numbers matching data", f"{fc['verified']} of {fc['checked']}")]
    return (f'<div class="ticket"><div class="top">'
            f'<div class="pair"><span>Long</span> {escape(rd["long"])} <span>/ short</span> {escape(rd["short"])}</div>'
            f'<div class="stamp {"trade" if trade else ""}">{"Trade" if trade else "Pass"}</div></div>'
            f'<p class="headline">{escape(pm["title"])}</p>'
            + (f'<p class="scale">Historical test: run as of {escape(str(r["as_of"]))} on the filings and prices '
               f'available that day. No news was read and nothing was written to the fund book.</p>'
               if r.get("as_of") else "")
            +
            '<table class="pod facts"><tr>' + "".join(f"<th>{k}</th>" for k, _ in facts) + "</tr><tr>"
            + "".join(f"<td>{v}</td>" for _, v in facts) + "</tr></table>"
            '<p class="scale">Conviction is the portfolio manager agent\'s judgment on a fixed scale, not a '
            'probability: 1 to 3 no real edge, 4 to 5 an edge with one clear problem, 6 to 7 an edge with '
            'manageable risks, 8 to 10 everything lines up. Size, stop and limits are set in code. '
            'The typical swing is one standard deviation of the spread over the bull\'s horizon.</p></div>')


COMPARE = [("Latest fiscal year", None),
           ("Revenue", "{t}.latest.revenue"), ("Revenue growth", "{t}.ratios.revenue_growth"),
           ("Gross margin", "{t}.ratios.gross_margin"), ("Operating margin", "{t}.ratios.operating_margin"),
           ("Operating income growth", "{t}.ratios.operating_income_growth"),
           ("Cash flow growth", "{t}.ratios.operating_cash_flow_growth"),
           ("Free cash flow", "{t}.ratios.free_cash_flow"), ("Debt to equity", "{t}.ratios.debt_to_equity"),
           ("Since the last 10-K", "recent"),
           ("Revenue growth, YTD", "{t}.recent.revenue_ytd_growth"),
           ("Operating income growth, YTD", "{t}.recent.operating_income_ytd_growth"),
           ("Net income growth, YTD", "{t}.recent.net_income_ytd_growth"),
           ("Revenue, last 12 months", "{t}.recent.revenue_ttm"),
           ("Net income, last 12 months", "{t}.recent.net_income_ttm"),
           ("Operating margin, last 12 months", "{t}.recent.operating_margin_ttm"),
           ("Valuation today", None),
           ("P/E", "{t}.valuation.pe_ratio"), ("Price to sales", "{t}.valuation.price_to_sales"),
           ("Free cash flow yield", "{t}.valuation.fcf_yield"),
           ("Price, last 12 months", None),
           ("Return, 12 months", "market.{t}.return_12m"), ("Return, 3 months", "market.{t}.return_3m"),
           ("Volatility, annual", "market.{t}.volatility_annual"), ("Largest drawdown", "market.{t}.max_drawdown")]


def lookup(sheet: dict, path: str):
    node = sheet
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def comparison_table(sheet: dict, long: str, short: str) -> str:
    rows = []
    has_recent = any(sheet.get(t, {}).get("recent") for t in (long, short))
    for label, path in COMPARE:
        if path == "recent":                       # group header with the period each 10-Q covers
            if has_recent:
                spans = []
                for t in (long, short):
                    r = sheet.get(t, {}).get("recent")
                    spans.append(f"{r['months']} months to {r['period_end']}" if r else "10-K is the latest")
                rows.append(f'<tr class="group"><td>{label}</td><td class="num">{spans[0]}</td>'
                            f'<td class="num">{spans[1]}</td></tr>')
            continue
        if path and ".recent." in path and not has_recent:
            continue
        if path is None:
            rows.append(f'<tr class="group"><td colspan="3">{label}</td></tr>')
            continue
        cells = []
        for t in (long, short):
            v = lookup(sheet, path.format(t=t))
            cells.append(pretty(v, path) if isinstance(v, (int, float)) else "not available")
        rows.append(f'<tr><td>{label}</td><td class="num">{cells[0]}</td><td class="num">{cells[1]}</td></tr>')
    pair = sheet.get("market", {}).get("pair", {})
    rows.append(f'<tr class="group"><td colspan="3">The pair, measured as long {escape(str(pair.get("long", long)))}'
                f' / short {escape(str(pair.get("short", short)))}</td></tr>')
    for label, key in [("Correlation of daily returns", "correlation"),
                       ("Spread volatility, annual", "spread_volatility_annual"),
                       ("Spread return, 12 months", "spread_return_12m"),
                       ("Relative price z-score, 60 days", "spread_zscore_60d"),
                       ("Position in its 12-month range", "spread_percentile_12m")]:
        v = pair.get(key)
        shown = pretty(v, f"market.pair.{key}") if isinstance(v, (int, float)) else "not available"
        rows.append(f'<tr><td>{label}</td><td class="num" colspan="2">{shown}</td></tr>')
    return (f'<table class="pod cmp"><tr><th></th><th class="num">{escape(long)}, long</th>'
            f'<th class="num">{escape(short)}, short</th></tr>' + "".join(rows) + "</table>")


def _axis() -> dict:
    return dict(labelColor="#666666", titleColor="#666666", gridColor="#e7e7e7", domainColor="#c2c2c2",
                tickColor="#c2c2c2", labelFontSize=12, titleFontSize=12, labelFont="IBM Plex Sans",
                titleFont="IBM Plex Sans", titleFontWeight="normal")


def price_chart(h: dict, long: str, short: str) -> alt.LayerChart:
    df = pd.DataFrame({"date": pd.to_datetime(h["dates"]), long: h[long], short: h[short]})
    tidy = df.melt("date", var_name="Stock", value_name="Indexed price")
    hover = alt.selection_point(fields=["date"], nearest=True, on="pointerover", empty=False)
    color = alt.Color("Stock:N", scale=alt.Scale(domain=[long, short], range=SERIES), legend=None)
    x = alt.X("date:T", title=None, axis=alt.Axis(format="%b %y", grid=False, tickCount=6, **_axis()))
    y = alt.Y("Indexed price:Q", title="Start of period = 100", scale=alt.Scale(zero=False),
              axis=alt.Axis(**_axis()))
    lines = alt.Chart(tidy).mark_line(strokeWidth=2, strokeJoin="round").encode(x=x, y=y, color=color)
    last = tidy[tidy["date"] == tidy["date"].max()].copy()
    last["label"] = last["Stock"] + "  " + last["Indexed price"].round().astype(int).astype(str)
    ends = alt.Chart(last).mark_text(align="left", dx=9, fontSize=12, color="#191919",
                                     font="IBM Plex Sans").encode(x="date:T", y="Indexed price:Q", text="label:N")
    dots = alt.Chart(last).mark_point(filled=True, size=70, opacity=1, stroke="#ffffff", strokeWidth=2).encode(
        x="date:T", y="Indexed price:Q", color=color)
    rule = alt.Chart(df).mark_rule(color="#c2c2c2").encode(
        x="date:T", opacity=alt.condition(hover, alt.value(1), alt.value(0)),
        tooltip=[alt.Tooltip("date:T", title="Date", format="%d %b %Y"),
                 alt.Tooltip(f"{long}:Q", format=".1f"), alt.Tooltip(f"{short}:Q", format=".1f")],
    ).add_params(hover)
    return alt.layer(lines, rule, dots, ends).properties(height=260, width="container")


def zscore_chart(h: dict) -> alt.LayerChart:
    df = pd.DataFrame({"date": pd.to_datetime(h["dates"]), "z": h["zscore"]}).dropna()
    hover = alt.selection_point(fields=["date"], nearest=True, on="pointerover", empty=False)
    x = alt.X("date:T", title=None, axis=alt.Axis(format="%b %y", grid=False, tickCount=6, **_axis()))
    top = max(3.0, 1.5 * -(-max(abs(df["z"].min()), abs(df["z"].max())) // 1.5))     # next multiple of 1.5
    ticks = [v * 1.5 for v in range(-int(top / 1.5), int(top / 1.5) + 1)]
    y = alt.Y("z:Q", title="Standard deviations", scale=alt.Scale(domain=[-top, top]),
              axis=alt.Axis(values=ticks, format="+.1f", **_axis()))
    line = alt.Chart(df).mark_line(strokeWidth=2, strokeJoin="round", color=SERIES[0]).encode(x=x, y=y)
    limits = pd.DataFrame({"z": [1.5, -1.5]})
    refs = alt.Chart(limits).mark_rule(strokeDash=[6, 4], strokeWidth=1.5, color="#666666").encode(y="z:Q")
    last = df.tail(1)
    dot = alt.Chart(last).mark_point(filled=True, size=70, opacity=1, color=SERIES[0],
                                     stroke="#ffffff", strokeWidth=2).encode(x="date:T", y="z:Q")
    end = alt.Chart(last).mark_text(align="left", dx=9, fontSize=12, color="#191919", font="IBM Plex Sans").encode(
        x="date:T", y="z:Q", text=alt.Text("z:Q", format="+.2f"))
    rule = alt.Chart(df).mark_rule(color="#c2c2c2").encode(
        x="date:T", opacity=alt.condition(hover, alt.value(1), alt.value(0)),
        tooltip=[alt.Tooltip("date:T", title="Date", format="%d %b %Y"),
                 alt.Tooltip("z:Q", title="z-score", format="+.2f")]).add_params(hover)
    return alt.layer(refs, line, rule, dot, end).properties(height=260, width="container")


def show_chart(chart: alt.LayerChart) -> None:
    chart = chart.properties(padding={"left": 4, "right": 64, "top": 6, "bottom": 4})
    st.altair_chart(chart.configure_view(stroke=None).configure(background="#ffffff"),
                    theme=None, width="stretch")


def render_evidence(r: dict, long: str, short: str) -> None:
    sheet, fc = r["fact_sheet"], r["fact_check"]
    st.subheader("What was checked")
    st.write(
        f"The bull, the bear and the portfolio manager cited {fc['checked']} numbers, each with a path into "
        "the data this run pulled. Code compares the cited value with the value stored at that path, and "
        "scans the memo's sentences for any figure that doesn't round to one in the data. A match means "
        "the number is the one in the filing or the price history. It says nothing about whether the "
        "argument built on it is right.")
    rows = cited_numbers(r)
    if rows:
        body = "".join(
            f'<tr><td>{"Match" if x["ok"] else "<span class=fail>No match</span>"}</td>'
            f'<td>{x["by"].upper() if x["by"] == "pm" else x["by"].capitalize()}</td><td>{escape(str(x["label"]))}</td>'
            f'<td class="num">{x["cited"]:g}</td>'
            f'<td class="num">{pretty(x["in_data"], x["path"]) if isinstance(x["in_data"], (int, float)) else "not found"}</td>'
            f'<td>{escape(x["source"])}</td></tr>' for x in rows)
        html('<table class="pod"><tr><th>Check</th><th>Cited by</th><th>Number</th><th class="num">As cited</th>'
             '<th class="num">In the data</th><th>Source</th></tr>' + body + "</table>")
    issues = fc.get("failed", []) + fc.get("unverified_text", [])
    for i in issues:
        st.markdown(f"- Still open after revision, {i['where']}: {i['detail']}")

    st.subheader("How the valuation figures are calculated")
    lines = [(t, line) for t in (long, short) for line in valuation_lines(sheet, t)]
    if lines:
        html('<table class="pod">' + "".join(f"<tr><td>{t}</td><td>{escape(line)}</td></tr>" for t, line in lines)
             + "</table>")
        st.caption("Market value is today's, from Yahoo Finance. Net income, revenue and free cash flow are from "
                   "the latest 10-K, so these are trailing figures, not forward estimates.")
    else:
        st.caption("No market value was available for this run, so no valuation was calculated.")

    st.subheader("Sources")
    src_rows = []
    for t in (long, short):
        c = sheet.get(t, {})
        src = c.get("source", {})
        year = c.get("ratios", {}).get("fiscal_year_end") or src.get("fiscal_year_end") or "latest"
        name = f"{escape(str(c.get('company', t)))}, 10-K for fiscal year ending {year}"
        link = f'<a href="{escape(src["url"])}" target="_blank">Open the filing on SEC EDGAR</a>' if src.get("url") \
            else "SEC EDGAR companyfacts"
        filed = f"filed {src['filed']}" if src.get("filed") else ""
        src_rows.append(f"<tr><td>{name}</td><td>{filed}</td><td>{link}</td></tr>")
    as_of = sheet.get("market", {}).get("as_of", "")
    src_rows.append(f"<tr><td>Daily adjusted closes for {long}, {short} and SPY, one year</td>"
                    f"<td>to {as_of}</td><td>Yahoo Finance</td></tr>")
    for t in (long, short):
        rel = sheet.get(t, {}).get("earnings_release") or {}
        if rel.get("url"):
            src_rows.append(f'<tr><td>{t} earnings press release, 8-K exhibit 99</td><td>filed {rel["filed"]}</td>'
                            f'<td><a href="{escape(rel["url"])}" target="_blank">Open on SEC EDGAR</a></td></tr>')
    if any(sheet.get(t, {}).get("street") for t in (long, short)):
        src_rows.append("<tr><td>Consensus estimates, revisions, earnings surprises, short interest, 13F holders</td>"
                        "<td>at run time</td><td>Yahoo Finance</td></tr>")
    src_rows.append("<tr><td>Recent headlines for both companies</td><td>at run time</td><td>Yahoo Finance</td></tr>")
    html('<table class="pod">' + "".join(src_rows) + "</table>")
    st.caption("Not used: earnings call transcripts, card-spending and web-traffic data, borrow cost. These are "
               "paid sources. The memo's limits follow from that.")


def pct(v, signed=True) -> str:
    if not isinstance(v, (int, float)):
        return "n/a"
    return f"{v:+.1%}" if signed else f"{v:.1%}"


def render_expectations(r: dict, long: str, short: str) -> None:
    sheet = r["fact_sheet"]
    fcs = {t: (sheet.get(t, {}).get("forecast") or {}) for t in (long, short)}
    if not any("base" in f for f in fcs.values()):
        st.caption("This run was made before the forecast was added. New runs include it.")
        return
    st.subheader("Forecast for the fiscal year in progress, against consensus")
    st.write("The rest of the year grows at the year-to-date rate, from the 10-Qs; bear and bull move that rate "
             "5 points either way. Net income uses this year's net margin so far. Consensus is from Yahoo Finance.")

    def cell(t, fn):
        try:
            return fn(fcs[t], (sheet[t].get("street") or {}))
        except (KeyError, TypeError, ZeroDivisionError):
            return "n/a"

    rows = [
        ("Built from", lambda f, s: (f"{f['inputs']['months_reported']} months reported, to {f['inputs'].get('ytd_period_end')}"
                                     if f["inputs"]["months_reported"] else "last 10-K only")),
        ("Growth assumed, rest of year", lambda f, s: pct(f["base"]["growth_rest_of_year"])),
        ("Full-year revenue, base", lambda f, s: money(f["base"]["revenue"])),
        ("Revenue vs consensus", lambda f, s: pct(f.get("revenue_vs_consensus"))),
        ("EPS, bear / base / bull", lambda f, s: f"${f['bear']['eps']:.2f} / ${f['base']['eps']:.2f} / ${f['bull']['eps']:.2f}"),
        ("Consensus EPS", lambda f, s: f"${s['consensus']['eps_current_year']:.2f}, "
                                       f"{int(s['consensus'].get('eps_analysts') or 0)} analysts"),
        ("EPS vs consensus, base", lambda f, s: pct(f.get("eps_vs_consensus"))),
        ("Reported and consensus EPS last year", lambda f, s: (
            f"${f['basis_check']['filed_eps_last_year']:.2f} vs ${f['basis_check']['consensus_eps_last_year']:.2f}"
            + ("" if f["basis_check"]["comparable"] else ", different bases"))),
        ("Consensus EPS change, 90 days", lambda f, s: pct(s["consensus"].get("eps_revision_90d"))),
        ("Earnings beats, last 4 quarters", lambda f, s: f"{s['surprises']['beats']} of {s['surprises']['quarters']}, "
                                                         f"average surprise {pct(s['surprises']['avg_surprise'])}"),
    ]
    body = "".join(f'<tr><td>{label}</td><td class="num">{escape(str(cell(long, fn)))}</td>'
                   f'<td class="num">{escape(str(cell(short, fn)))}</td></tr>' for label, fn in rows)
    html(f'<table class="pod cmp"><tr><th></th><th class="num">{escape(long)}, long</th>'
         f'<th class="num">{escape(short)}, short</th></tr>{body}</table>')
    st.caption("Reported EPS is GAAP and consensus is usually adjusted, so one-off items can open a gap on their own. "
               "Revenue against consensus is the cleaner comparison. The earnings releases below name the one-offs.")
    try:
        st.download_button("Download the forecast model (Excel)", build_xlsx(r),
                           file_name=f"{long}-{short}-forecast-{r['run_id'][:8]}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    except Exception as e:
        st.caption(f"The Excel model couldn't be built for this run: {e}")

    st.subheader("Positioning")
    crowd = {t: (sheet.get(t, {}).get("street") or {}).get("crowding") or {} for t in (long, short)}
    prow = [("Short interest, share of float", lambda c: pct(c.get("short_pct_float"), signed=False)),
            ("Days to cover", lambda c: f"{c['days_to_cover']:.1f}" if c.get("days_to_cover") else "n/a"),
            ("Short interest change, 1 month", lambda c: pct(c.get("short_interest_change_1m"))),
            ("Held by institutions", lambda c: pct(c.get("institutional_pct"), signed=False)),
            ("Short interest as of", lambda c: c.get("short_interest_date", "n/a"))]
    body = "".join(f'<tr><td>{label}</td><td class="num">{escape(fn(crowd[long]))}</td>'
                   f'<td class="num">{escape(fn(crowd[short]))}</td></tr>' for label, fn in prow)
    html(f'<table class="pod cmp"><tr><th></th><th class="num">{escape(long)}</th><th class="num">{escape(short)}</th></tr>'
         f'{body}</table>')
    holders = crowd[short].get("top_holders") or []
    if holders:
        hb = "".join(f'<tr><td>{escape(h["holder"])}</td><td class="num">{pct(h.get("pct_held"), signed=False)}</td>'
                     f'<td class="num">{pct(h.get("change_last_quarter"))}</td></tr>' for h in holders)
        html(f'<table class="pod"><tr><th>Largest holders of {escape(short)}, 13F as of '
             f'{escape(crowd[short].get("holders_as_of", ""))}</th><th class="num">Owns</th>'
             f'<th class="num">Change last quarter</th></tr>{hb}</table>')
    st.caption("Borrow cost to short isn't available from free sources; short interest as a share of the float is "
               "the usual stand-in. The risk code halves the size when the short leg is above the crowding limit.")

    st.subheader("Earnings releases")
    rep_ = (r.get("research") or {}).get("earnings") or {}
    if not rep_.get("companies") or rep_["companies"][0].get("ticker") == "n/a":
        st.caption("No earnings release was read for this run.")
        return
    for c in rep_["companies"]:
        rel = sheet.get(c["ticker"], {}).get("earnings_release") or {}
        link = f' <a href="{escape(rel["url"])}" target="_blank">Read the release</a>' if rel.get("url") else ""
        html(f'<p><b>{escape(c["ticker"])}, {escape(c["period"])}</b>, filed {escape(c["filed"])}.{link}</p>')
        st.write(c["results"])
        st.markdown(f"**Guidance {c['guidance']}.** {c['guidance_detail']}")
        if c.get("one_offs"):
            st.markdown("**One-off items:** " + "; ".join(c["one_offs"]))
        if c.get("watch"):
            st.markdown("**Watch next quarter:** " + "; ".join(c["watch"]))
    st.write(rep_.get("comparison", ""))


def render_followups(r: dict) -> None:
    st.subheader("Questions on this call")
    for q in history(r["run_id"]):
        st.markdown(f"**{q['question']}**")
        st.write(q["answer"])
        if q.get("changes_the_call"):
            st.markdown('<span class="fail">The PM says this weakens the call.</span>', unsafe_allow_html=True)
        if q.get("issues"):
            st.caption("Numbers that didn't match the data: " + "; ".join(q["issues"]))
    with st.form(f"ask_{r['run_id']}", clear_on_submit=True, border=False):
        question = st.text_input("Ask the portfolio manager about this decision",
                                 placeholder="Why is the Target short safe when its earnings are beating?")
        sent = st.form_submit_button("Ask")
    if sent and question.strip():
        with st.spinner("The PM is answering from this run's data"):
            try:
                ask(r["run_id"], question.strip())
            except Exception as e:
                msg = str(e)
                st.error("The Anthropic account is out of credit." if "credit balance" in msg.lower()
                         else f"No answer: {msg}")
                return
        st.rerun()
    st.caption("The answer uses the same data as the decision, its numbers are checked the same way, "
               "and the question and answer are kept with the run.")


def render_run(r: dict) -> None:
    rd = r["risk_decision"]
    long, short = rd["long"], rd["short"]
    html(ticket(r))
    memo, debate, compare, expect, evidence, audit = st.tabs(
        ["Memo", "Debate", "Comparison", "Expectations", "Evidence", "Audit trail"])

    with memo, st.container(key="memo"):
        body = r["memo"]
        start = body.find("## ")                     # the ticket already shows the headline
        st.markdown(body[start:] if start > 0 else body)
    with memo:
        render_followups(r)

    with expect:
        render_expectations(r, long, short)

    with evidence, st.container(key="evidence"):
        render_evidence(r, long, short)

    with debate:
        left, right = st.columns(2, gap="large")
        bull, bear, ra = r["bull"], r["bear"], r["risk_assessment"]
        with left:
            st.subheader(f"Bull, conviction {bull['conviction']} of 10")
            st.write(bull["thesis"])
            for arg in bull["arguments"]:
                st.markdown(f"**{arg['point']}**  \n{arg['evidence']}")
            st.markdown("**What would prove it wrong**")
            for item in bull["what_would_prove_me_wrong"]:
                st.markdown(f"- {item}")
        with right:
            st.subheader(f"Bear, {bear['verdict'].replace('_', ' ')}, {bear['conviction_against']} of 10 against")
            st.write(bear["biggest_risk"])
            for arg in bear["counter_arguments"]:
                st.markdown(f"**{arg['point']}**  \n{arg['evidence']}")
        st.subheader(f"Risk manager, {ra['risk_level']} risk")
        for item in ra["risks"]:
            st.markdown(f"- {item}")
        checks = "".join(
            f'<tr><td>{"Pass" if c["passed"] else "<span class=fail>Fail</span>"}</td>'
            f'<td>{escape(c["rule"].capitalize())}</td><td>{escape(c["detail"])}</td></tr>' for c in rd["checks"])
        html('<table class="pod"><tr><th>Check</th><th>Rule, enforced in code</th><th>Detail</th></tr>'
             + checks + "</table>")

    with compare:
        table, charts = st.columns([5, 6], gap="large")
        with table:
            html(comparison_table(r["fact_sheet"], long, short))
            st.caption("Fundamentals from the latest 10-K and the 10-Qs since, in SEC EDGAR. YTD is the "
                       "fiscal year to date against the same months a year earlier. Prices from Yahoo "
                       "Finance. All ratios are computed in code.")
        with charts:
            h = r.get("history")
            if h and long in h and short in h:
                st.subheader("Price over the last 12 months")
                show_chart(price_chart(h, long, short))
                st.subheader(f"How stretched {long} is against {short}")
                sign = 1 if long == r["pair"][0] else -1          # history is stored in the order typed
                flipped = {**h, "zscore": [None if v is None else sign * v for v in h["zscore"]]}
                show_chart(zscore_chart(flipped))
                st.caption(f"Relative price of {long} to {short} against its own 60-day average. The dashed "
                           f"lines are +1.5 and -1.5. Above +1.5, {long} has already run ahead and the PM's "
                           "rule treats the entry as stretched.")
                with st.expander("Chart data as a table"):
                    st.dataframe(pd.DataFrame({"Date": h["dates"], long: h[long], short: h[short],
                                               "z-score": flipped["zscore"]}), hide_index=True, width="stretch")
            else:
                st.caption("No price history was saved with this run, so there are no charts. "
                           "New runs include them.")

    with audit:
        html(steps_table(step_states(r["trace"], r["pair"][0]), *r["pair"]))
        st.subheader("Every model call")
        calls = [x for x in r["trace"] if x.get("event") == "agent_call"]
        if calls:
            df = pd.DataFrame(calls).reindex(columns=["ts", "agent", "model", "attempt", "valid", "input_tokens",
                                                      "output_tokens", "seconds", "error"])
            df["ts"] = pd.to_datetime(df["ts"]).dt.strftime("%H:%M:%S")
            df["error"] = df["error"].fillna("")
            df.columns = ["Time (UTC)", "Agent", "Model", "Attempt", "Passed validation", "Tokens in",
                          "Tokens out", "Seconds", "Validation error"]
            st.dataframe(df, hide_index=True, width="stretch")
        for e in r["trace"]:
            if e.get("event") == "fact_check":
                issues = e.get("failed", []) + e.get("unverified_text", [])
                text = f"Fact check, pass {e.get('attempt')}: {e.get('verified')} of {e.get('checked')} verified"
                text += "".join(f"\n    - {i['where']}: {i['detail']}" for i in issues)
            elif e.get("event") == "degraded":
                text = f"{e['agent'].capitalize()} was unavailable and the run continued without it: {e.get('error')}"
            elif e.get("event") == "override":
                text = f"Code override: {e.get('reason')}"
            elif e.get("event") == "proposal_recorded":
                text = "Trade written to the fund book's pod_proposals table, pending review"
            else:
                continue
            st.markdown(f"- {text}")
        t = r["totals"]
        st.caption(f"Run {r['run_id']}. {t['input_tokens']:,} tokens in, {t['output_tokens']:,} out. "
                   f"Full record: runs/{r['run_id']}/trace.jsonl")


# ---------- home ----------
def book_line() -> str:
    team = (load_config().get("book") or {}).get("team", "")
    try:
        exp = team_exposure(team)
    except Exception:
        exp = None
    if not exp:
        return "Fund book not connected"
    return (f"{escape(team)} book: {money(exp['gross'])} gross of {money(exp['max_gross_exposure'])} limit, "
            f"positions as of {exp['position_date']}")


def summary_strip(runs: pd.DataFrame) -> str:
    trades = runs[runs["Decision"] == "Trade"]
    blocked = int((runs["Risk"] == "rejected").sum())
    proposed = float(trades["leg"].sum() * 2)
    marked = trades.dropna(subset=["since"])
    pnl = float((marked["leg"] * marked["since"]).sum())
    facts = [("Pairs researched", f"{len(runs)}"),
             ("Trades", f"{len(trades)}, {len(trades) / len(runs):.0%} of runs"),
             ("Passes", f"{len(runs) - len(trades)}"),
             ("Stopped by risk limits", f"{blocked}"),
             ("Gross proposed", money(proposed)),
             ("Paper P&L on trades", f"{'+' if pnl >= 0 else '-'}{money(abs(pnl))}" if len(marked) else "no prices yet")]
    try:
        exp = team_exposure((load_config().get("book") or {}).get("team", ""))
    except Exception:
        exp = None
    if exp:
        after = exp["gross"] + proposed
        facts.append(("Book if all are approved",
                      f"{money(after)}, {after / exp['max_gross_exposure']:.0%} of limit"))
    return ('<table class="pod facts"><tr>' + "".join(f"<th>{k}</th>" for k, _ in facts) + "</tr><tr>"
            + "".join(f"<td>{v}</td>" for _, v in facts) + "</tr></table>")


def render_track_record(runs: pd.DataFrame) -> None:
    """Every call grouped by decision and conviction, scored by what the spread
    did since. The point is accountability: is a 7 any better than a 5?"""
    scored = runs.dropna(subset=["since"])
    if scored.empty:
        return
    st.subheader("Track record by conviction")
    g = scored.groupby(["Decision", "Conviction"])["since"]
    table = pd.DataFrame({"Calls": g.size(), "Spread up since": g.apply(lambda x: f"{(x > 0).mean():.0%}"),
                          "Average spread since": g.mean().map(lambda v: f"{v:+.2%}")}).reset_index()
    table = table.sort_values(["Decision", "Conviction"], ascending=[False, False])
    st.dataframe(table, hide_index=True, width="stretch",
                 column_config={"Conviction": st.column_config.NumberColumn(format="%d / 10")})
    oldest = scored["Run"].iloc[-1]
    st.caption(f"Marked to the latest close; the oldest call here is from {oldest}. For a pass, a rising spread is a "
               "trade that was missed. Until there are dozens of calls over months, this shows the record is kept, "
               "not that the calls are good.")


def render_backtests() -> None:
    files = sorted(RUNS.glob("backtest-*.json"), reverse=True) if RUNS.exists() else []
    if not files:
        return
    st.subheader("Backtest")
    for f in files:
        try:
            rep_ = json.loads(f.read_text())
        except ValueError:
            continue
        s_, pct = rep_["summary"], (lambda v: "n/a" if v is None else f"{v:+.2%}")
        facts = [("Decided as of", rep_["as_of"]), ("Scored to", rep_["scored_to"]),
                 ("Trades", f"{s_['trades']} of {s_['pairs']} pairs"),
                 ("Trades that made money", f"{s_['trades_that_made_money']} of {s_['trades']}"),
                 ("Average return, trades", pct(s_["avg_trade_return"])),
                 ("Average return, passes", pct(s_["avg_pass_return"])),
                 ("Paper P&L on trades", f"{'+' if s_['trade_pnl_usd'] >= 0 else '-'}{money(abs(s_['trade_pnl_usd']))}")]
        html('<table class="pod facts"><tr>' + "".join(f"<th>{k}</th>" for k, _ in facts) + "</tr><tr>"
             + "".join(f"<td>{v}</td>" for _, v in facts) + "</tr></table>")
        st.caption(rep_["note"] + " Returns are long minus short from the decision date, in the direction the "
                   "bull chose; trades are cut at the stop. A handful of pairs over one window is an anecdote, "
                   "not a track record.")
        rows = [r for r in rep_["rows"] if r.get("decision") != "error"]
        if not rows:
            continue
        df = pd.DataFrame(rows)
        table = pd.DataFrame({
            "Long": df["long"], "Short": df["short"], "Decision": df["decision"].str.capitalize(),
            "Conviction": df["conviction"],
            "Per leg": df["leg_usd"].map(lambda v: f"${v:,.0f}" if v else ""),
            "Spread after": df["spread_return"].map(pct),
            "Stop hit": df["stopped"].map(lambda v: "yes" if v else ""),
            "Worst point": df["worst_point"].map(pct), "Headline": df["title"]})
        picked = st.dataframe(table, hide_index=True, width="stretch", on_select="rerun",
                              selection_mode="single-row", key=f"bt_{rep_['as_of']}",
                              column_config={"Conviction": st.column_config.NumberColumn(format="%d / 10"),
                                             "Headline": st.column_config.TextColumn(width="large")})
        if picked.selection.rows:
            st.session_state["open_run"] = df.iloc[picked.selection.rows[0]]["run_id"]
            st.rerun()


def render_home() -> None:
    runs = all_runs()
    st.subheader("Runs")
    if runs.empty:
        st.write("No runs yet. Enter two competing companies on the left and run the pair.")
        return
    html(summary_strip(runs))
    shown = runs.drop(columns=["run_id", "leg", "since"])
    shown.insert(7, "Spread since", runs["since"].map(lambda v: "" if pd.isna(v) else f"{v:+.2%}"))
    st.caption("Select a row to open it. Spread since is what long minus short has returned since the call: "
               "paper profit for a trade, and what was avoided or missed for a pass.")
    picked = st.dataframe(
        shown, hide_index=True, width="stretch", on_select="rerun",
        selection_mode="single-row", key="runs_table",
        column_config={"Conviction": st.column_config.NumberColumn(format="%d / 10"),
                       "Headline": st.column_config.TextColumn(width="large")})
    if picked.selection.rows:
        st.session_state["open_run"] = runs.iloc[picked.selection.rows[0]]["run_id"]
        st.rerun()

    render_track_record(runs)
    render_backtests()
    st.subheader("Waiting for review")
    try:
        queue = list_proposals()
    except Exception:
        queue = []
    if not queue:
        st.caption("Nothing in the queue. A trade the pod approves is written to the fund book's "
                   "pod_proposals table for a person to sign off. The pod never books a position.")
        return
    q = pd.DataFrame(queue)
    q["created_at"] = pd.to_datetime(q["created_at"]).dt.strftime("%d %b %H:%M")
    q["leg_usd"] = q["leg_usd"].map("${:,.0f}".format)
    q = q[["created_at", "team_name", "long_ticker", "short_ticker", "leg_usd", "stop_loss_pct", "conviction", "status"]]
    q.columns = ["Proposed (UTC)", "Team", "Long", "Short", "Per leg", "Stop", "Conviction", "Status"]
    st.caption("Trades the pod approved. They stay here until a person signs off. The pod never books a position.")
    st.dataframe(q, hide_index=True, width="stretch",
                 column_config={"Stop": st.column_config.NumberColumn(format="percent"),
                                "Conviction": st.column_config.NumberColumn(format="%d / 10")})


# ---------- a live run ----------
def run_live(a: str, b: str) -> None:
    tracer, box = Tracer(), {}

    def work():
        try:
            box["result"] = run_pod(a, b, tracer)
        except Exception as e:
            box["error"] = e

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    html(f'<div class="ticket"><div class="top"><div class="pair">{escape(a)} <span>against</span> {escape(b)}</div>'
         '<div class="stamp running">Running</div></div>'
         '<p class="headline note">About a minute. The bull decides which side to be long.</p></div>')
    table = st.empty()
    while True:
        alive = worker.is_alive()
        table.markdown(steps_table(step_states(list(tracer.records), a), a, b), unsafe_allow_html=True)
        if not alive:
            break
        time.sleep(0.6)

    if "error" in box and "credit balance" in str(box["error"]).lower():
        st.error("The Anthropic account is out of credit, so the run stopped. Add credit in the Claude Console "
                 "and run the pair again. Past runs still open from the list.")
        return
    if "error" in box:
        st.error(f"The run stopped: {box['error']}. No decision was made and nothing was written to the fund book. "
                 f"The trace is in runs/{tracer.run_id}/trace.jsonl, and `python -m src.show_errors` prints "
                 "any rejected model output.")
        return
    all_runs.clear()
    st.session_state["open_run"] = tracer.run_id
    st.rerun()


# ---------- page ----------
html(f'<div class="pod-head"><span class="name">AI Pod, pair research</span>'
     f'<span class="book">{book_line()}</span></div>')

with st.sidebar:
    st.subheader("New run")
    a = st.text_input("First company", "COST", max_chars=6).strip().upper()
    b = st.text_input("Its competitor", "TGT", max_chars=6).strip().upper()
    go = st.button("Run pair", type="primary", width="stretch")
    st.caption("Tickers of two US-listed competitors. A run takes about a minute.")
    if st.session_state.get("open_run"):
        st.divider()
        if st.button("All runs", width="stretch"):
            st.session_state.pop("open_run")
            for key in [k for k in st.session_state if k == "runs_table" or str(k).startswith("bt_")]:
                st.session_state.pop(key)
            st.rerun()

if go:
    st.session_state.pop("open_run", None)
    try:
        check_pair(a, b)
    except PodInputError as e:
        st.error(str(e))
    except Exception as e:
        st.error(f"Couldn't check the tickers with the SEC: {e}. Check the internet connection "
                 "and SEC_USER_AGENT in .env.")
    else:
        run_live(a, b)
elif st.session_state.get("open_run"):
    try:
        render_run(load_run(st.session_state["open_run"]))
    except FileNotFoundError:
        st.session_state.pop("open_run")
        st.error("That run's files are no longer in the runs folder.")
        render_home()
else:
    render_home()
