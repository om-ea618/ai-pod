# MSFT / ORCL: pass because risk rejected the trade

**Decision: PASS**  |  conviction 3/10  |  fact check: verified, with text warnings  |  run `20261222-110119-78624b`

## Thesis
The fundamental case for long MSFT / short ORCL is real. MSFT funds its AI capex and ORCL does not. But risk rejected the trade, so I must pass. Spread volatility is above the limit, and the position is below the minimum size.

## Why
- Fundamental gap favors the long. MSFT free cash flow is positive. ORCL free cash flow is negative. MSFT's operating margin is much higher. Revenue growth is nearly the same at both companies.
- Valuation is not strongly against the long. MSFT trades at 25.5x earnings against 22.2x for ORCL, a small premium for better cash flow.
- The entry is not stretched. The spread z-score is -1.09, inside the roughly +1.5 limit. The spread sits at the 82nd percentile of its 12-month range.
- Risk did not approve. Spread volatility is 55.17% annualized against a 45% maximum. The position is also below the minimum size. The hard rule requires a pass.

## The bear's view (thesis holds, 5/10)
A sharp AI-trade rally or a funding or backlog update from ORCL could squeeze the 2.2-beta short. The 0.466 correlation means MSFT would not offset the loss.

**PM response:** The bear's strongest points are the ORCL short's squeeze risk and the weak hedge. ORCL beta is 2.165, ORCL rose 9.41% in the past month, and correlation is only 0.466. I accept these points. They match the risk manager's spread-volatility rejection. The bear's valuation point is weaker, since the P/E gap is small. Risk's rejection is final, so I am passing.

## Risks
- If we had traded, a rally in AI stocks could squeeze the high-beta ORCL short, and MSFT would offset little of the loss.
- ORCL's heavy capex could start producing revenue, which would hurt the short.
- MSFT's own capex growth and margin pressure could hurt the long in a market that wants proof of AI returns.

## Exit plan
No position is opened. I would revisit if spread volatility falls under the risk limit and the sizing check clears. I would also want the ORCL funding picture to be clearer.

## Risk checks (enforced in code)
- FAIL: spread volatility within limit (55.2% vs max 45%)
- PASS: risk agent did not veto (no veto)
- PASS: hedge quality (correlation 0.47 is acceptable)
- FAIL: position big enough to matter ($220,000 per leg vs min $250,000)
- PASS: net exposure within limit (net $0 vs max $50,000)

## Key numbers
| Number | Value | Source |
|---|---|---|
| Spread volatility annual | 55.17% | `market.pair.spread_volatility_annual` |
| Spread z-score 60d | -1.09 | `market.pair.spread_zscore_60d` |
| MSFT P/E | 25.5x | `MSFT.valuation.pe_ratio` |
| ORCL P/E | 22.2x | `ORCL.valuation.pe_ratio` |
| MSFT free cash flow | $66.99B | `MSFT.ratios.free_cash_flow` |
| ORCL free cash flow | $-23.69B | `ORCL.ratios.free_cash_flow` |
| Pair correlation | 0.466 | `market.pair.correlation` |
| ORCL beta | 2.165 | `market.ORCL.beta` |

## Fact check: 20/20 cited numbers verified
- warning pm.reasons[2]: '1.5' not found in the data
- warning pm.reasons[3]: '45%' not found in the data

---
*9 agent calls, 83,940 tokens, 52.43s. Data: SEC EDGAR 10-Ks, Yahoo Finance. Research demo with public data; not investment advice.*