# Pass on long COST / short TGT: 47.0x against 14.7x earnings, and TGT profit growth is the stronger

**Decision: PASS**  |  conviction 3/10  |  fact check: all numbers verified  |  run `20261222-135441-93b75a`

## Thesis
The bar isn't met. COST wins on sales growth, but TGT leads on operating profit growth and estimate revisions. COST's 47.0x trailing P/E against 14.7x for TGT is far more than the sales gap justifies. Risk approved the trade, but I see no real edge.

## Why
- Fundamental gap is borderline. I used the recent 10-Q figures. COST leads on revenue growth (12.57% vs 6.35%), but TGT leads on operating income growth (43.62% vs 18.55%), even after discounting its tariff refunds.
- Valuation is strongly against the long. COST trades at 47.0x trailing earnings against 14.7x for TGT, and the sales-growth lead doesn't justify a gap that large.
- Expectations favor the short. TGT's 90-day EPS revision is +6.44%, it beat in four of four quarters, and it raised guidance. Costco's revisions are flat.
- Entry is fine (z-score 0.75) and risk approved, but that doesn't create an edge. The spread is down 32.95% over 12 months, and correlation is only 0.384.

## The bear's view (thesis weak, 6/10)
Costco's multiple, at 47x trailing earnings, compresses or its comps fade as gas and FX tailwinds end. Meanwhile Target keeps beating and its estimates keep rising, so the long loses on both legs. The 0.384 correlation means the short will not offset this.

**PM response:** The bear's strongest point is that valuation and revisions both run against the long, and I agree. The bull concedes the valuation gap and rests the case on a revenue beat. The pod's revenue forecast is above consensus for COST, but TGT's profit rebound has real momentum behind it. The expected fall in TGT's EPS next year is a 2027 story, not a near-term catalyst.

## Risks
- If I'm wrong, COST's comps stay strong and TGT's refund-driven profit fades. Next-year consensus EPS for TGT is below this year's, and the spread could finally turn in favor of the long.
- Passing means giving up a neutral-entry pair (z-score 0.75) with a small capped loss; the stop is 6%.

## Exit plan
No position. I would revisit if TGT's estimate revisions turn negative as the tariff-refund boost fades, or if COST's multiple falls well below 47.0x with growth intact.

## Against expectations
| | Pod EPS | Consensus EPS | EPS gap | Revenue gap | Consensus change, 90 days |
|---|---|---|---|---|---|
| COST, long | $25.52 | $22.86 | +11.6% | +3.0% | +0.8% |
| TGT, short | $12.05 | $11.10 | +8.5% | +0.3% | +6.4% |

Pod EPS is GAAP, built from the 10-Qs; consensus is usually adjusted. See the Expectations view.

## Risk checks (enforced in code)
- PASS: spread volatility within limit (30.7% vs max 45%)
- PASS: risk agent did not veto (no veto)
- PASS: hedge quality (correlation 0.38 is acceptable)
- PASS: short leg not crowded (3.5% of the float is sold short vs 15% limit)
- PASS: position big enough to matter ($340,000 per leg vs min $250,000)
- PASS: fits the team's gross limit in the fund book (Consumer gross $29,614,741 + $680,000 = $30,294,741 vs limit $40,000,000 (book 2026-12-18))
- PASS: net exposure within limit (net $0 vs max $50,000)

## Key numbers
| Number | Value | Source |
|---|---|---|
| COST trailing P/E | 47.0x | `COST.valuation.pe_ratio` |
| TGT trailing P/E | 14.7x | `TGT.valuation.pe_ratio` |
| COST revenue YTD growth | 12.57% | `COST.recent.revenue_ytd_growth` |
| TGT revenue YTD growth | 6.35% | `TGT.recent.revenue_ytd_growth` |
| COST operating income YTD growth | 18.55% | `COST.recent.operating_income_ytd_growth` |
| TGT operating income YTD growth | 43.62% | `TGT.recent.operating_income_ytd_growth` |
| TGT EPS revision 90d | 6.44% | `TGT.street.consensus.eps_revision_90d` |
| Spread z-score | 0.75 | `market.pair.spread_zscore_60d` |

## Fact check: 20/20 cited numbers verified

---
*9 agent calls, 118,310 tokens, 52.18s. Data: SEC EDGAR 10-Ks, Yahoo Finance. Research demo with public data; not investment advice.*