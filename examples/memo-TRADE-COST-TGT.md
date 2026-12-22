# Long COST / short TGT: double-digit grower against a shrinking retailer, sized small

**Decision: TRADE**  |  conviction 6/10  |  fact check: all numbers verified  |  run `20261222-105550-6f4413`

| | Ticker | Size | 
|---|---|---|
| Long | COST | $390,000 |
| Short | TGT | $390,000 |

Net $0  |  stop 7.0% on the spread  |  max loss $27,300

## Thesis
COST is growing sales, profit and cash flow at double-digit rates. TGT's sales, profit and operating cash flow are all falling, and its 12-month rally has faded recently. Valuation is the borderline item, since COST costs far more. The fundamental gap is wide, the entry isn't stretched, and risk sized it small, so I take it at moderate conviction.

## Why
- Fundamental gap is clear: COST revenue grew 10.14% and net income grew 13.92%. TGT revenue fell 1.68% and net income fell 9.44%.
- Cash flow diverges: COST operating cash flow grew 18.61%. TGT's fell 10.93% while its capex rose 28.92%.
- Entry is not stretched: spread z-score is 0.75 and the spread sits in the 36th percentile of its 12-month range.
- Risk approved: $390,000 per leg, net exposure zero, 7% stop, max loss $27,300. Walmart's raised outlook adds competitive pressure on TGT.

## The bear's view (thesis weak, 6/10)
COST's 49.6x P/E de-rates, or the market keeps rewarding TGT's cheap multiple and recovery hopes. Either would extend the 12-month spread loss. The loose hedge (0.384 correlation) would amplify the move.

**PM response:** The bear's strongest point is valuation: COST at 49.6x earnings against TGT at 19.5x, with about half the FCF yield. I count this as borderline, not disqualifying. COST's growth gap is large, covering revenue, earnings and cash flow, and its balance sheet is conservative. That justifies a premium, though maybe not this big. Momentum has also hurt the trade, with the spread down 32.95% over 12 months. But TGT's 3-month gain is only 0.81% while COST's is 17.97%, so the trend has turned. The loose hedge (correlation 0.384) is real, and risk has already handled it with small size and a 7% stop. I need conviction of at least 6 to take a borderline valuation, and I have exactly that.

## Risks
- COST's 49.6x P/E de-rates, which hurts the long even if fundamentals stay strong.
- The market keeps rewarding TGT's cheap multiple and recovery hopes (Roundel ads, value rotation), which extends the 12-month spread loss.
- Loose hedge: correlation is 0.384 and spread volatility is 30.7%, so market moves can swamp the fundamental gap.
- COST's tariff-refund price cuts and faster capex growth could squeeze already thin margins.

## Exit plan
Honor the 7% stop (max loss $27,300). Review at the 6-month horizon. Take profit if the spread reverts and TGT's rally unwinds. Cut early if TGT's operating cash flow and earnings stabilize or recover, or if COST's growth slows and its multiple compresses.

## Risk checks (enforced in code)
- PASS: spread volatility within limit (30.7% vs max 45%)
- PASS: risk agent did not veto (no veto)
- PASS: hedge quality (correlation 0.38 is acceptable)
- PASS: position big enough to matter ($390,000 per leg vs min $250,000)
- PASS: fits the team's gross limit in the fund book (Consumer gross $29,614,741 + $780,000 = $30,394,741 vs limit $40,000,000 (book 2026-12-18))
- PASS: net exposure within limit (net $0 vs max $50,000)

## Key numbers
| Number | Value | Source |
|---|---|---|
| COST revenue growth | 10.14% | `COST.ratios.revenue_growth` |
| TGT revenue growth | -1.68% | `TGT.ratios.revenue_growth` |
| COST net income growth | 13.92% | `COST.ratios.net_income_growth` |
| TGT net income growth | -9.44% | `TGT.ratios.net_income_growth` |
| COST operating cash flow growth | 18.61% | `COST.ratios.operating_cash_flow_growth` |
| TGT operating cash flow growth | -10.93% | `TGT.ratios.operating_cash_flow_growth` |
| COST P/E | 49.6x | `COST.valuation.pe_ratio` |
| TGT P/E | 19.5x | `TGT.valuation.pe_ratio` |

## Fact check: 20/20 cited numbers verified

---
*9 agent calls, 81,766 tokens, 59.92s. Data: SEC EDGAR 10-Ks, Yahoo Finance. Research demo with public data; not investment advice.*