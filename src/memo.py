# Turns the final result into a one-page markdown memo.

def _pct(x):
    return f"{x:.1%}" if isinstance(x, (int, float)) else str(x)


PERCENT_WORDS = ("growth", "return", "margin", "volatility", "drawdown", "pct", "yield", "percentile",
                 "revision", "surprise", "vs_consensus", "change")


def pretty(value: float, path: str) -> str:
    """Show ratios the way a PM reads them: 0.0523 -> 5.23%, 164.7e9 -> $164.68B."""
    name = path.rsplit(".", 1)[-1]
    if "percentile" in name:
        n = round(value * 100)
        suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        return f"{n}{suffix} percentile"
    if any(w in name for w in PERCENT_WORDS):
        return f"{value * 100:.2f}%"
    if name in ("pe_ratio", "price_to_sales"):
        return f"{value:.1f}x"
    if abs(value) >= 1e9:
        return f"${value / 1e9:,.2f}B"
    if abs(value) >= 1e6:
        return f"${value / 1e6:,.2f}M"
    return f"{value:,.4g}"


def expectations(sheet: dict, long: str, short: str) -> list[str]:
    """The pod's forecast against consensus, from code, so the memo carries it
    whatever the PM chose to write."""
    rows = []
    for side, t in (("long", long), ("short", short)):
        f = (sheet.get(t) or {}).get("forecast") or {}
        cons = ((sheet.get(t) or {}).get("street") or {}).get("consensus") or {}
        if "base" not in f or not cons.get("eps_current_year") or f["base"].get("eps") is None:
            continue
        p = lambda v: f"{v:+.1%}" if isinstance(v, (int, float)) else "n/a"
        rows.append(f"| {t}, {side} | ${f['base']['eps']:.2f} | ${cons['eps_current_year']:.2f} | "
                    f"{p(f.get('eps_vs_consensus'))} | {p(f.get('revenue_vs_consensus'))} | "
                    f"{p(cons.get('eps_revision_90d'))} |")
    if not rows:
        return []
    return ["## Against expectations",
            "| | Pod EPS | Consensus EPS | EPS gap | Revenue gap | Consensus change, 90 days |",
            "|---|---|---|---|---|---|", *rows, "",
            "Pod EPS is GAAP, built from the 10-Qs; consensus is usually adjusted. See the Expectations view.", ""]


def render_memo(r: dict) -> str:
    pm, rd, fc, bear = r["pm"], r["risk_decision"], r["fact_check"], r["bear"]
    trade = pm.decision == "trade"
    status = {"pass": "all numbers verified", "warn": "verified, with text warnings",
              "fail": "FAILED: see issues"}[fc.status]
    lines = [
        f"# {pm.title}",
        "",
        f"**Decision: {'TRADE' if trade else 'PASS'}**  |  conviction {pm.conviction}/10  |  "
        f"fact check: {status}  |  run `{r['run_id']}`",
        "",
    ]
    if trade:
        lines += [
            "| | Ticker | Size | ",
            "|---|---|---|",
            f"| Long | {rd.long} | ${rd.long_usd:,.0f} |",
            f"| Short | {rd.short} | ${rd.short_usd:,.0f} |",
            "",
            f"Net ${rd.net_usd:,.0f}  |  stop {_pct(rd.stop_loss_pct)} on the spread  |  "
            f"max loss ${rd.max_loss_usd:,.0f}",
            "",
        ]
    lines += ["## Thesis", pm.thesis, "", "## Why", *[f"- {x}" for x in pm.reasons], "",
              f"## The bear's view ({bear.verdict.replace('_', ' ')}, {bear.conviction_against}/10)",
              bear.biggest_risk, "", f"**PM response:** {pm.bear_response}", "",
              "## Risks", *[f"- {x}" for x in pm.risks], "",
              "## Exit plan", pm.exit_plan, "",
              *expectations(r.get("fact_sheet") or {}, rd.long, rd.short),
              "## Risk checks (enforced in code)",
              *[f"- {'PASS' if c.passed else 'FAIL'}: {c.rule} ({c.detail})" for c in rd.checks], "",
              "## Key numbers",
              "| Number | Value | Source |", "|---|---|---|",
              *[f"| {n.label} | {pretty(n.value, n.path)} | `{n.path}` |" for n in pm.key_numbers], "",
              f"## Fact check: {fc.verified}/{fc.checked} cited numbers verified"]
    lines += [f"- FAILED {i.where}: {i.detail}" for i in fc.failed]
    lines += [f"- warning {i.where}: {i.detail}" for i in fc.unverified_text]
    t = r["totals"]
    lines += ["", "---",
              f"*{t['agent_calls']} agent calls, {t['input_tokens'] + t['output_tokens']:,} tokens, "
              f"{r['seconds']}s. Data: SEC EDGAR 10-Ks, Yahoo Finance. "
              "Research demo with public data; not investment advice.*"]
    return "\n".join(lines)
