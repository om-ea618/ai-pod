# The AI Pod "trading floor".
#   streamlit run app.py
# Type two tickers, run the pod, and watch each agent work. Past runs can be
# reopened from the sidebar. Everything shown comes from the run's trace.

import json
import threading
import time

import pandas as pd
import streamlit as st

from src.config import ROOT
from src.orchestrator import run_pod
from src.tracing import Tracer

st.set_page_config(page_title="AI Pod", layout="wide")
RUNS = ROOT / "runs"

RESEARCH = ["fundamentals_A", "fundamentals_B", "market", "news"]
SEQUENCE = ["bull", "bear", "risk", "risk_code", "pm", "fact_check"]
TITLES = {"market": "Market analyst", "news": "News analyst", "bull": "Bull",
          "bear": "Bear", "risk": "Risk manager", "risk_code": "Risk limits (code)",
          "pm": "Portfolio manager", "fact_check": "Fact-checker (code)"}


# ---------- reading the trace ----------
def card_states(records: list[dict], a: str, b: str) -> dict:
    """Latest output and status per card, built from trace records."""
    states = {}
    for r in records:
        ev = r.get("event")
        if ev == "agent_call":
            agent, out = r["agent"], r.get("output") or {}
            if agent == "fundamentals":
                key = "fundamentals_A" if out.get("ticker", "").upper() == a else "fundamentals_B"
            else:
                key = agent
            s = states.setdefault(key, {"attempts": 0})
            s["attempts"] += 1
            if r.get("valid"):
                s.update(done=True, out=out, seconds=r.get("seconds"))
            else:
                s["retrying"] = True
        elif ev == "risk_decision":
            states["risk_code"] = {"done": True, "out": r}
        elif ev == "fact_check":
            states["fact_check"] = {"done": True, "out": r}
    return states


def status_of(key: str, states: dict) -> str:
    if states.get(key, {}).get("done"):
        return "done"
    if key in RESEARCH:
        return "working"
    if all(states.get(k, {}).get("done") for k in RESEARCH):
        nxt = next((k for k in SEQUENCE if not states.get(k, {}).get("done")), None)
        return "working" if key == nxt else "waiting"
    return "waiting"


def summary_line(key: str, out: dict) -> str:
    if key.startswith("fundamentals"):
        return f"**{out.get('ticker')}** quality {out.get('quality_score')}/10. {out.get('summary', '')}"
    return {
        "market": lambda o: o.get("relative_strength", ""),
        "news": lambda o: o.get("summary", ""),
        "bull": lambda o: f"**Long {o.get('long')} / short {o.get('short')}**, conviction "
                          f"{o.get('conviction')}/10. {o.get('thesis', '')}",
        "bear": lambda o: f"**{str(o.get('verdict', '')).replace('_', ' ')}**, "
                          f"{o.get('conviction_against')}/10. {o.get('biggest_risk', '')}",
        "risk": lambda o: f"{o.get('risk_level')} risk, size x{o.get('size_multiplier')}, "
                          f"stop {o.get('stop_loss_pct', 0):.0%}, veto={o.get('veto')}",
        "risk_code": lambda o: (f"**{'APPROVED' if o.get('approved') else 'REJECTED'}**: "
                                f"${o.get('long_usd', 0):,.0f} per side, stop {o.get('stop_loss_pct', 0):.0%}"),
        "pm": lambda o: f"**{str(o.get('decision', '')).upper()}**, conviction "
                        f"{o.get('conviction')}/10. {o.get('title', '')}",
        "fact_check": lambda o: f"**{o.get('status', '').upper()}**: {o.get('verified')}/"
                                f"{o.get('checked')} cited numbers verified",
    }[key](out)


def render_floor(states: dict, a: str, b: str):
    def card(key, col):
        with col.container(border=True):
            title = (f"Fundamentals: {a if key == 'fundamentals_A' else b}"
                     if key.startswith("fundamentals") else TITLES[key])
            s = states.get(key, {})
            st_ = status_of(key, states)
            badge = {"done": "done", "working": "working...", "waiting": "waiting"}[st_]
            extra = " (fixed after a validation retry)" if s.get("retrying") and s.get("done") else ""
            st.markdown(f"**{title}**  \n`{badge}`{extra}")
            if s.get("done"):
                st.caption(summary_line(key, s["out"])[:400])

    st.markdown("##### 1. Research (in parallel)")
    for key, col in zip(RESEARCH, st.columns(4)):
        card(key, col)
    st.markdown("##### 2. Debate, risk and decision (in order)")
    for key, col in zip(SEQUENCE, st.columns(6)):
        card(key, col)


# ---------- showing a finished run ----------
def load_run(run_id: str) -> dict:
    d = RUNS / run_id
    result = json.loads((d / "result.json").read_text())
    result["memo"] = (d / "memo.md").read_text()
    result["trace"] = [json.loads(l) for l in (d / "trace.jsonl").read_text().splitlines()]
    return result


def render_result(r: dict):
    pm, rd, t = r["pm"], r["risk_decision"], r["totals"]
    c = st.columns(5)
    c[0].metric("Decision", pm["decision"].upper(), f"conviction {pm['conviction']}/10", delta_color="off")
    c[1].metric("Long", rd["long"], f"${rd['long_usd']:,.0f}" if pm["decision"] == "trade" else "no position",
                delta_color="off")
    c[2].metric("Short", rd["short"], f"${rd['short_usd']:,.0f}" if pm["decision"] == "trade" else "no position",
                delta_color="off")
    fc = r["fact_check"]
    fc_status = "PASS" if not fc.get("failed") and not fc.get("unverified_text") else \
        ("FAIL" if fc.get("failed") else "WARN")
    c[3].metric("Fact check", fc_status, f"{fc['verified']}/{fc['checked']} verified", delta_color="off")
    c[4].metric("Run", f"{r['seconds']}s", f"{t['agent_calls']} agent calls", delta_color="off")

    memo, debate, research, trace = st.tabs(["Memo", "Debate", "Research", "Audit trail"])
    with memo:
        st.markdown(r["memo"])
    with debate:
        left, right = st.columns(2)
        with left:
            b = r["bull"]
            st.subheader(f"Bull: long {b['long']} / short {b['short']} ({b['conviction']}/10)")
            st.write(b["thesis"])
            for arg in b["arguments"]:
                st.markdown(f"- **{arg['point']}**: {arg['evidence']}")
            st.caption("What would prove it wrong: " + "; ".join(b["what_would_prove_me_wrong"]))
        with right:
            be = r["bear"]
            st.subheader(f"Bear: {be['verdict'].replace('_', ' ')} ({be['conviction_against']}/10)")
            st.write(be["biggest_risk"])
            for arg in be["counter_arguments"]:
                st.markdown(f"- **{arg['point']}**: {arg['evidence']}")
        ra = r["risk_assessment"]
        st.info(f"Risk manager: {ra['risk_level']} risk, size x{ra['size_multiplier']}, "
                f"stop {ra['stop_loss_pct']:.0%}. " + "; ".join(ra["risks"]))
    with research:
        for name, rep in r["research"].items():
            with st.expander(name, expanded=False):
                st.json(rep)
    with trace:
        calls = [x for x in r.get("trace", []) if x.get("event") == "agent_call"]
        if calls:
            df = pd.DataFrame(calls)[["agent", "model", "attempt", "valid", "input_tokens",
                                      "output_tokens", "seconds"]]
            st.dataframe(df, hide_index=True, width="stretch")
        st.caption(f"Run {r['run_id']}: {t['input_tokens']:,} input + {t['output_tokens']:,} output tokens. "
                   f"Full trace in runs/{r['run_id']}/trace.jsonl")


# ---------- page ----------
st.title("AI Pod")
st.caption("A team of AI agents that researches two competitors, debates a pair trade, sizes it "
           "within hard risk limits, and fact-checks every number. Public data; not investment advice.")

with st.sidebar:
    st.header("New run")
    a = st.text_input("Long candidate", "COST").strip().upper()
    b = st.text_input("Short candidate", "TGT").strip().upper()
    go = st.button("Run the pod", type="primary", disabled=not (a and b) or a == b)
    st.divider()
    past = sorted((p.name for p in RUNS.glob("*") if (p / "result.json").exists()), reverse=True) \
        if RUNS.exists() else []
    picked = st.selectbox("Past runs", ["(none)"] + past)

if go:
    tracer = Tracer()
    box = {}

    def work():
        try:
            box["result"] = run_pod(a, b, tracer)
        except Exception as e:          # show the error instead of a frozen page
            box["error"] = e

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    floor = st.empty()
    while worker.is_alive():
        with floor.container():
            render_floor(card_states(list(tracer.records), a, b), a, b)
        time.sleep(0.7)
    with floor.container():
        render_floor(card_states(list(tracer.records), a, b), a, b)

    if "error" in box:
        st.error(f"Run failed: {box['error']}")
    else:
        st.success(f"Done in {box['result']['seconds']}s")
        render_result(load_run(tracer.run_id))
elif picked != "(none)":
    r = load_run(picked)
    render_floor(card_states(r["trace"], *[x.upper() for x in r["pair"]]), *r["pair"])
    render_result(r)
else:
    st.info("Pick two competitors in the sidebar and press **Run the pod**, or open a past run.")
