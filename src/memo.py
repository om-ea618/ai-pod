# Turns the final result into a one-page markdown memo.

def _pct(x):
    return f"{x:.1%}" if isinstance(x, (int, float)) else str(x)


PERCENT_WORDS = ("growth", "return", "margin", "volatility", "drawdown", "pct", "yield", "percentile")


def pretty(value: float, path: str) -> str:
    """Show ratios the way a PM reads them: 0.0523 -> 5.23%, 164.7e9 -> $164.68B."""
    name = path.rsplit(".", 1)[-1]
    if "percentile" in name:
        return f"{value * 100:.0f}th percentile"
    if any(w in name for w in PERCENT_WORDS):
        return f"{value * 100:.2f}%"
    if name in ("pe_ratio", "price_to_sales"):
        return f"{value:.1f}x"
    if abs(value) >= 1e9:
        return f"${value / 1e9:,.2f}B"
    if abs(value) >= 1e6:
        return f"${value / 1e6:,.2f}M"
    return f"{value:,.4g}"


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
