# AI Pod

A team of AI agents that works like a small long/short equity pod. You give it two competing stocks. It researches both, argues the pair trade from both sides, sizes it inside hard risk limits, checks it against the fund's book, and writes a one-page memo where every number is verified against the source data.

```
python -m src.run_pod COST TGT      # one pair, memo in the terminal
streamlit run app.py                # the dashboard: watch each agent work
python -m src.scan                  # run a list of pairs and rank them
```

## How it works

```
                 ┌── Fundamentals (stock A) ──┐
  SEC EDGAR  ───►├── Fundamentals (stock B) ──┤
  Yahoo      ───►├── Market analyst ──────────┤──► fact sheet
                 └── News analyst ────────────┘      │
                         (in parallel)               ▼
                                     Bull ──► Bear ──► Risk manager
                                                          │
                                         risk limits + fund book (code)
                                                          │
                                                          ▼
                                     Portfolio manager ──► fact-checker (code)
                                            ▲                    │
                                            └── wrong numbers ───┘  (one revision)
                                                          │
                                                          ▼
                                        memo.md, result.json, trace.jsonl
                                        + pod_proposals table if TRADE
```

| Agent | Model | Job |
|---|---|---|
| Fundamentals (x2) | Haiku | Reads the 10-K data for one company: growth, margins, cash flow, balance sheet |
| Market analyst | Haiku | Returns, volatility, correlation, spread behavior, how stretched the pair is |
| News analyst | Haiku | Sorts recent headlines into what matters for the pair and what's noise |
| Bull | Sonnet | Pitches the pair and says what would prove it wrong |
| Bear | Sonnet | Attacks the bull's case and gives a verdict |
| Risk manager | Sonnet | Rates the risk, can shrink the size or veto |
| Portfolio manager | Sonnet | Makes the call: trade or pass, and why |

The cheap model does the reading, and the stronger model does the judgment.

## Design decisions

**The model proposes, the code decides.** Position size, the stop and every limit live in `src/risk.py`, not in a prompt. The risk agent can make a trade smaller or veto it. Nothing an agent says can make a trade bigger than the rules allow. If risk rejects a trade and the PM still says "trade", the code changes it to "pass" and logs the override.

**Numbers are computed in code, never by the model.** Margins, growth rates, P/E, FCF yield, correlation and the spread z-score are all calculated in Python. Agents only quote them, and every quoted number carries a path back to its source (for example `COST.ratios.revenue_growth`).

**A fact-checker that can't be talked out of it.** `src/fact_check.py` is plain code. It resolves every cited path and also scans the memo's text for numbers. A number has to round exactly to the source: 12.54% may be written as 12.5%, but 12.6% is flagged. If the PM's memo has a bad number, it goes back to the PM with the exact errors, once. I used code instead of a second model because a model can be argued into accepting a wrong number.

**Structured output with validation.** Every agent answers through a tool call whose schema comes from a Pydantic model. Bad output is retried with the validation error fed back.

**Connected to the fund's book.** Before approving, the risk code reads the Morning Risk & Recon database (my other project) and checks that the pair fits the team's real gross limit, given its current positions. The pod never touches positions. An approved idea goes into a `pod_proposals` table with status "pending review", so a person signs off.

**Everything is traceable.** Each run writes `runs/<run_id>/trace.jsonl` with every agent call: model, attempt, tokens, time, whether it passed validation, and the raw output. The dashboard's Audit trail tab shows the same thing.

## Problems I hit and what I changed

- **Mismatched fiscal years.** My first gross margin for Costco came out at 5.4%, because revenue and gross profit came from different years in the SEC data. Ratios now only use numbers from the same fiscal year, and old values are flagged as stale.
- **The model doing its own math.** An early memo said operating income rose 12.6% when the data said 12.54%. Growth rates are now computed in code, and the fact-checker's text scan catches this exact case (there's a test for it).
- **Small-model format slips.** Haiku sometimes sent too many items, sent a list as a string, or put its whole answer inside one field. The engine now repairs those specific patterns before validating. If the small model still fails, the last attempt switches to Sonnet with a clean conversation.
- **Sonnet rejected forced tool use.** The engine falls back to `tool_choice=auto` for that model and remembers it.
- **The agents told me what data was missing.** After a few runs, every PM memo passed for the same reason: no valuation data and no way to tell if the spread was stretched. So I added P/E, price-to-sales, FCF yield and a 60-day spread z-score, all computed in code.

- **It passed on everything.** My first scan of 8 pairs came back 8 PASS. The PM prompt treated passing as free, the PM passed again for risks the risk manager had already sized for, and limits that apply to every pair (one year of prices, no borrow data) were treated as objections to each trade. I gave the PM an explicit four-part decision rule and a conviction scale. The rerun gave 4 TRADE and 4 PASS, with MSFT/ORCL still blocked by the risk code. All four trades landed at exactly 6/10, right at the threshold, so the model is clearly anchoring on the rule. Testing that properly needs a backtest, which is the next thing I'd build.

## Example output

`examples/` has real output from a scan of 8 pairs on 2026-12-22: the ranked table (`scan.md`) and full memos for one TRADE and one PASS.

| Decision | Pair | Why, in the PM's words |
|---|---|---|
| TRADE 6/10 | COST / TGT | double-digit grower against a shrinking retailer, sized small |
| TRADE 6/10 | LOW / HD | same earnings trend, cheaper multiple, better cash flow |
| TRADE 6/10 | KO / PEP | earnings divergence is real, KO's premium is the price of admission |
| TRADE 6/10 | UNH / CVS | cheaper earnings and a margin-recovery story, sized small |
| PASS 5/10 | WMT / TGT | right fundamentals, wrong price for the long |
| PASS 3/10 | V / MA | entry stretched, fundamental gap unproven |
| PASS 3/10 | MSFT / ORCL | risk code rejected it: spread too volatile |
| PASS 3/10 | XOM / CVX | long leg has no fundamental or valuation support |

## Data

- **SEC EDGAR companyfacts** (XBRL from 10-K filings) for fundamentals. Free, and the source of record.
- **Yahoo Finance** via `yfinance` for prices, market cap and headlines.
- Responses are cached on disk (`.cache/`) with a time limit for each source, and HTTP calls retry with backoff.

## Setup

```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then fill in ANTHROPIC_API_KEY and SEC_USER_AGENT
python -m pytest -q
```

`SEC_USER_AGENT` is your name and email. The SEC asks automated requests to identify themselves. `.env` is in `.gitignore`.

Settings (models, risk limits, fund-book path, cache times) are in `config.yaml`.

## Tests

`python -m pytest -q` runs the suite with fake model clients and no network, so it costs nothing. It covers the SEC parsing, ratio math, pair statistics and z-score, the validation retry and repair logic, model escalation, the risk sizing rules, the fact-checker, the PM revision loop and override, and the fund-book check on a temporary copy of the Recon schema.

## Project layout

```
app.py              Streamlit dashboard
config.yaml         models, risk limits, fund book
prompts/            one instruction file per agent
src/engine.py       model calls, structured output, retries, repair, escalation
src/schemas.py      Pydantic models for every agent's output
src/tools/          SEC, Yahoo prices, news, HTTP and cache helpers
src/agents/         the three research agents
src/research.py     runs research in parallel
src/facts.py        builds the fact sheet and valuation
src/debate.py       bull, bear, risk agent, then risk code
src/risk.py         sizing and hard limits
src/book.py         link to the Risk & Recon database
src/fact_check.py   the code fact-checker
src/orchestrator.py the full pod, with the revision loop and override
src/memo.py         renders the memo
src/scan.py         runs many pairs and ranks them
src/show_errors.py  prints failed agent calls from a run
tests/              offline test suite
```

## Limits

- One year of daily prices, so beta and the z-score are noisy. The agents are told to treat odd betas as a caveat.
- Valuation uses the latest 10-K, not forward estimates.
- Headlines only, not full articles or earnings call transcripts.
- No borrow cost or short availability data.
- No backtest yet. The next step would be a point-in-time "time machine": run the pod as of past dates, using only data available then, and score the calls.
- It's a research tool. It doesn't place trades, and the output isn't investment advice.

I built this with Claude as a coding assistant. The design decisions, debugging and testing were done step by step and are documented above.
