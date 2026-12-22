# Long CVX / short XOM: 8.55% FCF yield against 2.95% on equal 12.6x vs 12.8x forward earnings

**Decision: TRADE**  |  conviction 6/10  |  fact check: all numbers verified  |  run `20261222-141200-543ddb`

| | Ticker | Size | 
|---|---|---|
| Long | CVX | $600,000 |
| Short | XOM | $600,000 |

Net $0  |  stop 5.0% on the spread  |  max loss $30,000

## Thesis
CVX's freshest filing (9M 2026) shows a real earnings and cash-flow turnaround, while XOM's latest filing (Q1 2026) shows falling profit and cash flow. CVX pays a far higher cash yield and trades at about the same forward multiple, so the long has the better fundamentals at no valuation penalty. The edge is moderate because XOM's weak quarter is partly timing noise and CVX's recovery is already in consensus.

## Why
- Fundamentals (recent 10-Q basis): CVX 9M net income grew 154% and TTM net margin is 11.95%. XOM Q1 net income fell 45.77% and its TTM margin is 7.57%. XOM operating cash flow fell 32.8% while CVX's rose 77.8%. Bar item 1 is met, with the caveat that the periods are not aligned.
- Valuation: CVX trailing P/E is 14.8x against 25.1x for XOM, and FCF yield is 8.55% against 2.95%. Forward P/Es are about equal at 12.6x and 12.8x. The long is not richer, so bar item 2 is met.
- Expectations: CVX beat in 4 of 4 quarters. XOM's 30-day EPS revision is negative at -1.56%, while CVX's is only slightly negative at -0.37%. XOM's FY2026 consensus of $13.49 against FY2025 EPS of $6.99 looks demanding next to its trailing earnings.
- Entry and risk: the spread z-score of -1.16 is under the +1.5 limit, and risk approved at $600,000 per leg with a 5% stop. Bar items 3 and 4 are met, though the entry is at the unfavorable end of the 12-month range.

## The bear's view (thesis weak, 5/10)
XOM's trough Q1 earnings and timing losses reverse as oil and Middle East disruptions normalize. The spread, already at the 4th percentile, snaps back toward XOM, and the short XOM leg loses while CVX's priced-in peak earnings roll over.

**PM response:** The bear's strongest point is that XOM's trough Q1 includes $3.9B of unfavorable timing effects that should unwind, and that forward P/Es are equal. I accept both. That is why I don't lean on the 25.1x trailing P/E or on the pod's EPS forecast, which is badly below consensus for XOM and likely distorted by annualizing Q1. The trade rests on cash yield, revenue momentum, and estimate revisions. CVX's current-year consensus sits above next-year's, so its peak is partly priced, and I size and exit with that in mind. The risk manager already cut the size and set the stop, so I won't pass again on the same concerns.

## Risks
- XOM's $3.9B of timing losses reverse and its earnings catch up, so the spread (XOM cheap at the 4th percentile of its 12-month range) snaps back against the trade.
- CVX's recovery is already in consensus (current-year EPS above next year), and an oil price drop hurts the higher-beta earnings recovery more.
- CVX's long-term debt roughly doubled and its adjusted FCF was inflated by a one-off $1B loan repayment.
- The XOM and CVX filing periods differ (Q1 against 9M), so the growth gap is overstated.

## Exit plan
Stop at the risk-set 5% loss on the pair (max loss $30,000). Review in about 6 months or at XOM's next results. If the Q1 timing losses reverse and XOM's ex-timing earnings clearly outgrow CVX's, or the spread z-score moves further against the trade, cut it. Take profit if CVX's valuation premium to XOM's cash yield closes or the forward multiples diverge.

## Against expectations
| | Pod EPS | Consensus EPS | EPS gap | Revenue gap | Consensus change, 90 days |
|---|---|---|---|---|---|
| CVX, long | $16.38 | $18.27 | -10.3% | -4.0% | +12.7% |
| XOM, short | $4.03 | $13.49 | -70.1% | -22.0% | +14.9% |

Pod EPS is GAAP, built from the 10-Qs; consensus is usually adjusted. See the Expectations view.

## Risk checks (enforced in code)
- PASS: spread volatility within limit (13.6% vs max 45%)
- PASS: risk agent did not veto (no veto)
- PASS: hedge quality (correlation 0.88 is acceptable)
- PASS: short leg not crowded (1.2% of the float is sold short vs 15% limit)
- PASS: position big enough to matter ($600,000 per leg vs min $250,000)
- PASS: fits the team's gross limit in the fund book (Consumer gross $29,614,741 + $1,200,000 = $30,814,741 vs limit $40,000,000 (book 2026-12-18))
- PASS: net exposure within limit (net $0 vs max $50,000)

## Key numbers
| Number | Value | Source |
|---|---|---|
| CVX net income YTD growth | 154.02% | `CVX.recent.net_income_ytd_growth` |
| XOM net income YTD growth | -45.77% | `XOM.recent.net_income_ytd_growth` |
| CVX FCF yield | 8.55% | `CVX.valuation.fcf_yield` |
| XOM FCF yield | 2.95% | `XOM.valuation.fcf_yield` |
| CVX forward P/E | 12.6 | `CVX.street.analysts.forward_pe` |
| XOM forward P/E | 12.8 | `XOM.street.analysts.forward_pe` |
| Spread z-score 60d | -1.16 | `market.pair.spread_zscore_60d` |
| XOM trailing P/E | 25.1x | `XOM.valuation.pe_ratio` |

## Fact check: 20/20 cited numbers verified

---
*9 agent calls, 129,134 tokens, 72.33s. Data: SEC EDGAR 10-Ks, Yahoo Finance. Research demo with public data; not investment advice.*