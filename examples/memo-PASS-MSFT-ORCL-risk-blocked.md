# Pass on long MSFT / short ORCL: risk rejected it, spread volatility 55.17% against a 45% limit

**Decision: PASS**  |  conviction 3/10  |  fact check: all numbers verified  |  run `20261222-140438-b98bd9`

## Thesis
MSFT funds its AI capex from cash flow and ORCL does not. That gap is real, but risk rejected the trade, so I must pass. Spread volatility is well above the limit. ORCL's growth is accelerating and its estimates are rising, so the edge is thin.

## Why
- Risk did not approve the trade. Spread volatility of 55.17% is over the 45% limit, and the position was below the minimum size. A rejected trade must be a pass.
- The fundamental gap favors MSFT on cash flow and on how much growth reaches net income. I used the recent 10-Q figures: net income growth of 32.01% against 7.24% for ORCL.
- ORCL's revenue growth is faster at 33.73%, its estimates are rising and guidance is maintained. The 12-month spread has already moved a lot, and the spread sits at the 82nd percentile, so the edge is thin.

## The bear's view (thesis weak, 5/10)
A renewed AI-trade rally lifts high-beta ORCL (beta 2.165) while MSFT lags. ORCL is already bouncing, its estimates are rising, and it trades on 11.1x forward earnings. Because MSFT is the pricier stock and the pair's correlation is only 0.466, the short could be squeezed without the hedge offsetting it.

**PM response:** The bear's points are fair. MSFT is the pricier stock on P/E, ORCL's revisions are better, and ORCL's 1-month bounce and high beta threaten the short. I don't need to settle that, because the risk rejection already decides it.

## Risks
- ORCL's beta of 2.165 means an AI-trade rally could squeeze the short.
- Correlation of 0.466 leaves the hedge weak.

## Exit plan
No position. Revisit if spread volatility falls inside the risk limit and the spread pulls back from the high end of its 12-month range.

## Against expectations
| | Pod EPS | Consensus EPS | EPS gap | Revenue gap | Consensus change, 90 days |
|---|---|---|---|---|---|
| MSFT, long | $21.07 | $20.08 | +4.9% | -0.5% | +1.6% |
| ORCL, short | $6.73 | $8.20 | -17.9% | -1.2% | +0.7% |

Pod EPS is GAAP, built from the 10-Qs; consensus is usually adjusted. See the Expectations view.

## Risk checks (enforced in code)
- FAIL: spread volatility within limit (55.2% vs max 45%)
- PASS: risk agent did not veto (no veto)
- PASS: hedge quality (correlation 0.47 is acceptable)
- PASS: short leg not crowded (2.6% of the float is sold short vs 15% limit)
- FAIL: position big enough to matter ($220,000 per leg vs min $250,000)
- PASS: net exposure within limit (net $0 vs max $50,000)

## Key numbers
| Number | Value | Source |
|---|---|---|
| Spread volatility annual | 55.17% | `market.pair.spread_volatility_annual` |
| MSFT YTD net income growth | 32.01% | `MSFT.recent.net_income_ytd_growth` |
| ORCL YTD net income growth | 7.24% | `ORCL.recent.net_income_ytd_growth` |
| ORCL YTD revenue growth | 33.73% | `ORCL.recent.revenue_ytd_growth` |
| Spread percentile 12m | 82nd percentile | `market.pair.spread_percentile_12m` |
| Pair correlation | 0.466 | `market.pair.correlation` |
| ORCL TTM free cash flow | $-43.17B | `ORCL.recent.free_cash_flow_ttm` |
| MSFT TTM free cash flow | $59.96B | `MSFT.recent.free_cash_flow_ttm` |

## Fact check: 20/20 cited numbers verified

---
*10 agent calls, 139,305 tokens, 63.05s. Data: SEC EDGAR 10-Ks, Yahoo Finance. Research demo with public data; not investment advice.*