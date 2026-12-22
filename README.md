# AI Pod

A team of AI agents that works like a small long/short equity pod. You give it two competing stocks. It researches both, argues the pair trade from both sides, sizes it inside hard risk limits, checks it against the fund's book, and writes a one-page memo where every number is verified against the source data.

```
python -m src.run_pod COST TGT      # one pair, memo in the terminal
streamlit run app.py                # the dashboard: watch each agent work
python -m src.scan                  # run a list of pairs and rank them
python -m src.backtest --date 2026-06-22   # run it as of a past date and score the calls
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
| Earnings release reader | Haiku | Reads each company's latest earnings press release from EDGAR: guidance, comparable sales, one-off items |
| Market analyst | Haiku | Returns, volatility, correlation, spread behavior, how stretched the pair is |
| News analyst | Haiku | Sorts recent headlines into what matters for the pair and what's noise |
| Bull | Sonnet | Pitches the pair and says what would prove it wrong |
| Bear | Sonnet | Attacks the bull's case and gives a verdict |
| Risk manager | Sonnet | Rates the risk, can shrink the size or veto |
| Portfolio manager | Sonnet | Makes the call: trade or pass, and why |

The cheap model does the reading, and the stronger model does the judgment.

## Against expectations

Stocks move on results against what the market expects, so the pod builds its own forecast and compares it with consensus.

- **A forecast model, in code.** For the fiscal year in progress: revenue reported so far, plus the rest of the year grown at the year-to-date rate, with net income at this year's margin. Bear and bull cases move the growth rate 5 points. The Expectations view has a download of the same model as an Excel workbook, with the filed figures as inputs and the growth rate as the one cell to change.
- **Consensus and its direction.** Consensus EPS and revenue, how the EPS estimate has moved over 30 and 90 days, and the last four earnings surprises, from Yahoo Finance.
- **The earnings release.** A fifth research agent reads each company's latest press release (8-K exhibit 99 on EDGAR) for guidance and the one-off items that make reported EPS differ from the adjusted EPS analysts forecast.
- **Positioning.** Short interest, days to cover and the largest institutional holders. The risk code halves the size when the short leg is crowded (above 15% of the float sold short by default).
- **Accountability.** Every call is marked to market on the home page and grouped by conviction, so it is visible whether a 7 does better than a 5. A reviewer can question any past call; the PM agent answers from that run's data, the answer's numbers are fact-checked, and the exchange is kept with the run.

What it still doesn't have, because the data is paid: earnings call transcripts, card-spending and web-traffic data, and borrow cost. Consensus and short interest are today's figures only, so the backtest runs without them.

## Design decisions

**The model proposes, the code decides.** Position size, the stop and every limit live in `src/risk.py`, not in a prompt. The risk agent can make a trade smaller or veto it. Nothing an agent says can make a trade bigger than the rules allow. If risk rejects a trade and the PM still says "trade", the code changes it to "pass" and logs the override.

**Numbers are computed in code, never by the model.** Margins, growth rates, P/E, FCF yield, correlation and the spread z-score are all calculated in Python. Agents only quote them, and every quoted number carries a path back to its source (for example `COST.ratios.revenue_growth`).

**A fact-checker that can't be talked out of it.** `src/fact_check.py` is plain code. It resolves every cited path and also scans the memo's text for numbers. A number has to round exactly to the source: 12.54% may be written as 12.5%, but 12.6% is flagged. If the PM's memo has a bad number, it goes back to the PM with the exact errors, once. I used code instead of a second model because a model can be argued into accepting a wrong number.

**Structured output with validation.** Every agent answers through a tool call whose schema comes from a Pydantic model. Bad output is retried with the validation error fed back.

**Connected to the fund's book.** Before approving, the risk code reads the Morning Risk & Recon database (my other project) and checks that the pair fits the team's real gross limit, given its current positions. The pod never touches positions. An approved idea goes into a `pod_proposals` table with status "pending review", so a person signs off.

**It fails cheaply and says why.** A pair is checked before any model call: a typo, the same ticker twice, or a company with no 10-K (ETFs, foreign filers) is rejected with a plain message and costs nothing. API rate limits and dropped connections are retried with backoff. News is the one input the pod can run without, so if the feed fails the run continues and the memo says no headlines were read. A failed run is written to the trace with the reason.

**Everything is traceable.** Each run writes `runs/<run_id>/trace.jsonl` with every agent call: model, attempt, tokens, time, whether it passed validation, and the raw output. The dashboard's Audit trail tab shows the same thing.

## The dashboard

`streamlit run app.py` opens on a list of every past run and the trades waiting for review in the fund book. Opening a run shows the ticket (direction, decision, size, stop, how many numbers were verified), then four views: the memo, the bull and bear side by side with the risk checks, a comparison table of the two companies with a 12-month price chart and the spread's z-score, the evidence, and the audit trail of every step and model call.

The Evidence view is there because "20 of 20 numbers verified" means little without it. It lists every number an agent cited next to the value in the data and the filing or price series it came from, writes out the arithmetic behind P/E and FCF yield, and links to the 10-K on EDGAR. It also says what the check does not cover: a number matching the filing says nothing about whether the argument built on it is right.

The home page marks every past call to market: what long minus short has returned since the decision. For a trade that is paper P&L, and for a pass it is what the pod avoided or missed. A few days of this proves nothing, but every call is on the record. Starting a run from the sidebar shows each step filling in as it finishes.

## Problems I hit and what I changed

- **Mismatched fiscal years.** My first gross margin for Costco came out at 5.4%, because revenue and gross profit came from different years in the SEC data. Ratios now only use numbers from the same fiscal year, and old values are flagged as stale.
- **The model doing its own math.** An early memo said operating income rose 12.6% when the data said 12.54%. Growth rates are now computed in code, and the fact-checker's text scan catches this exact case (there's a test for it).
- **Small-model format slips.** Haiku sometimes sent too many items, sent a list as a string, or put its whole answer inside one field. The engine now repairs those specific patterns before validating. If the small model still fails, the last attempt switches to Sonnet with a clean conversation.
- **Sonnet rejected forced tool use.** The engine falls back to `tool_choice=auto` for that model and remembers it.
- **The agents told me what data was missing.** After a few runs, every PM memo passed for the same reason: no valuation data and no way to tell if the spread was stretched. So I added P/E, price-to-sales, FCF yield and a 60-day spread z-score, all computed in code.

- **It passed on everything.** My first scan of 8 pairs came back 8 PASS. The PM prompt treated passing as free, the PM passed again for risks the risk manager had already sized for, and limits that apply to every pair (one year of prices, no borrow data) were treated as objections to each trade. I gave the PM an explicit four-part decision rule and a conviction scale. The rerun gave 4 TRADE and 4 PASS, with MSFT/ORCL still blocked by the risk code. All four trades landed at exactly 6/10, right at the threshold, so the model is clearly anchoring on the rule. (Those results were later replaced: see the next item.) Testing that properly is what the backtest is for.
- **It was trading on year-old numbers.** I tested the SEC parser against the real filings of all 15 companies in my scan. Three had revenue from 2018 or 2021, because the parser took the first XBRL tag it recognised and those companies had since moved to another. And Target looked like a shrinking retailer only because its last 10-K was almost a year old: revenue was down 1.7% in the annual figures and up 6.4% in the 10-Qs filed since. The parser now takes whichever tag has the newest figure, and the pod reads the 10-Qs: year-to-date growth and trailing-twelve-month figures, which the agents are told to prefer. Valuation uses trailing-twelve-month earnings.

## Example output

`examples/` has real output from a scan of 8 pairs on 2026-12-22, run after the data fixes below: the ranked table (`scan.md`), full memos for one trade, one pass and one pair the risk code blocked, and the Excel forecast model for the trade.

| Decision | Pair | Why, in the PM's words |
|---|---|---|
| TRADE 6/10 | Long TGT / short WMT | 14.7x against 46.1x trailing earnings, with TGT's year-to-date operating income up 43.62% |
| TRADE 6/10 | Long CVX / short XOM | 8.55% FCF yield against 2.95%, on about the same forward earnings multiple |
| PASS 4/10 | HD / LOW | 22.8x against 18.1x earnings for only a modest quality gap |
| PASS 4/10 | KO / PEP | KO's 27.3x against PEP's 17.1x isn't paid for by a margin lead that is partly priced in |
| PASS 4/10 | UNH / CVS | UNH's year-to-date growth and forecast beat offset CVS's 9.2x P/E |
| PASS 3/10 | COST / TGT | 47.0x against 14.7x earnings, and TGT's profit growth is the stronger |
| PASS 3/10 | MSFT / ORCL | the risk code rejected it: spread volatility 55.17% against a 45% limit |
| PASS 3/10 | V / MA | 60-day spread z-score of 1.67 and no real growth gap |

The bull chooses the direction, so the pair as typed isn't always the trade: WMT/TGT became long Target. And COST/TGT is the pair this project's first version traded, long Costco against "a shrinking retailer". On current data the pod passed on it, for the reasons in the memo.

Both trades came in at 6/10, the conviction the decision rule sets as the bar for a trade. The model is anchoring on the rule, and a small scan can't say whether that bar is in the right place.

## Backtest

`python -m src.backtest --date YYYY-MM-DD` runs the pod as it would have run on that date and then scores it. On that date it sees only SEC filings made on or before it, prices up to it, and market value from the share count known that day. It reads no news, because there is no archive of headlines as they stood, and it doesn't touch the fund book. The report compares what the spread did after trades with what it did after passes, with trades cut at the stop.

Two things limit what it proves. The model may remember: if its training data runs past the test date, it can know the outcome, and telling it not to look doesn't work. So only dates after the models' training cutoff are a clean test, which is why `models.training_cutoff` is in `config.yaml` and every report says which side of it the date falls on. And a handful of pairs over one window is an anecdote. The harness is there so the sample can grow.

## Data

- **SEC EDGAR companyfacts** (XBRL from 10-K and 10-Q filings) for fundamentals. Free, and the source of record.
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
.streamlit/         dashboard theme
static/             font files for the dashboard (IBM Plex Sans, OFL licence)
config.yaml         models, risk limits, fund book
prompts/            one instruction file per agent
src/engine.py       model calls, structured output, retries, repair, escalation
src/schemas.py      Pydantic models for every agent's output
src/tools/          SEC, Yahoo prices, news, HTTP and cache helpers
src/agents/         the research agents: fundamentals, market, news, earnings release
src/research.py     runs research in parallel
src/facts.py        builds the fact sheet and valuation
src/debate.py       bull, bear, risk agent, then risk code
src/risk.py         sizing and hard limits
src/book.py         link to the Risk & Recon database
src/preflight.py    checks a pair before any model call
src/evidence.py     cited numbers against the data, valuation arithmetic
src/forecast.py     the forecast for the year in progress, against consensus
src/model_xlsx.py   the same forecast as an Excel model
src/followup.py     questions to the PM on a past call
src/tools/street.py consensus, revisions, surprises, short interest, holders
src/tools/filings.py the latest earnings press release from EDGAR
src/track.py        marks past calls to market
src/fact_check.py   the code fact-checker
src/orchestrator.py the full pod, with the revision loop and override
src/memo.py         renders the memo
src/scan.py         runs many pairs and ranks them
src/backtest.py     runs the pod as of a past date and scores the calls
src/show_errors.py  prints failed agent calls from a run
tests/              offline test suite
```

## Limits

- One year of daily prices, so beta and the z-score are noisy. The agents are told to treat odd betas as a caveat.
- Valuation uses trailing-twelve-month earnings from filings, not forward estimates.
- Headlines only, not full articles or earnings call transcripts.
- No borrow cost or short availability data.
- Conviction is the PM agent's judgment on a written scale. It is not a probability and it is not calibrated against outcomes.
- The backtest is small and can't rule out the model remembering outcomes before its training cutoff.
- It's a research tool. It doesn't place trades, and the output isn't investment advice.

I built this with Claude as a coding assistant. The design decisions, debugging and testing were done step by step and are documented above.
