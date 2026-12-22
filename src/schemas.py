# The contract for every agent's output. If the model's answer doesn't match,
# the engine rejects it and asks again, so downstream code can trust the shape.

from typing import Literal

from pydantic import BaseModel, Field


class KeyNumber(BaseModel):
    label: str = Field(description="Short name, e.g. 'Gross margin FY2026'")
    value: float = Field(description="The number exactly as it appears in the input data")
    unit: Literal["USD", "ratio", "percent", "multiple"]
    source_field: str = Field(description="Where in the input it came from, e.g. 'ratios.gross_margin' or 'metrics.revenue.values[0]'")


class FundamentalsReport(BaseModel):
    ticker: str
    company: str
    fiscal_year_end: str
    summary: str = Field(description="2-3 sentences on the business's financial health")
    strengths: list[str] = Field(min_length=1, max_length=4)
    weaknesses: list[str] = Field(min_length=1, max_length=4)
    key_numbers: list[KeyNumber] = Field(min_length=3, max_length=8)
    quality_score: int = Field(ge=1, le=10, description="Overall financial quality, 10 = best")
    confidence: Literal["low", "medium", "high"]
    data_gaps: list[str] = Field(default_factory=list, description="Anything missing or stale in the data")


class StockMarketView(BaseModel):
    ticker: str
    trend: Literal["strong_up", "up", "flat", "down", "strong_down"]
    comment: str = Field(description="1-2 sentences on price action and risk")


class MarketReport(BaseModel):
    as_of: str
    stocks: list[StockMarketView] = Field(min_length=2, max_length=2)
    relative_strength: str = Field(description="Which stock has been stronger and how clearly")
    pair_behavior: str = Field(description="What correlation and spread volatility mean for a long/short pair")
    risk_flags: list[str] = Field(default_factory=list)
    key_numbers: list[KeyNumber] = Field(min_length=3, max_length=8)
    confidence: Literal["low", "medium", "high"]
    data_gaps: list[str] = Field(default_factory=list)


class Headline(BaseModel):
    ticker: str
    title: str = Field(description="Copied exactly from the input")
    publisher: str | None = None
    impact: Literal["positive", "negative", "neutral"]
    why_it_matters: str


class NewsReport(BaseModel):
    relevant_headlines: list[Headline] = Field(max_length=8)
    ignored_count: int = Field(ge=0, description="Headlines dropped as not really about either company")
    catalysts: list[str] = Field(default_factory=list, description="Upcoming events that could move either stock")
    summary: str = Field(description="2-3 sentences: what the news flow says about the pair")
    confidence: Literal["low", "medium", "high"]
    data_gaps: list[str] = Field(default_factory=list)


class Argument(BaseModel):
    point: str
    evidence: str = Field(description="The fact behind it, citing fact-sheet numbers")


class CitedNumber(BaseModel):
    label: str
    value: float = Field(description="Exactly as in the fact sheet")
    path: str = Field(description="Fact-sheet path, e.g. 'COST.ratios.revenue_growth' or 'market.pair.correlation'")


class BullCase(BaseModel):
    long: str = Field(description="Ticker to buy")
    short: str = Field(description="Ticker to short")
    thesis: str = Field(description="One or two sentences: why this pair, why now")
    arguments: list[Argument] = Field(min_length=2, max_length=5)
    key_numbers: list[CitedNumber] = Field(min_length=2, max_length=6)
    horizon_months: int = Field(ge=1, le=12)
    what_would_prove_me_wrong: list[str] = Field(min_length=1, max_length=3)
    conviction: int = Field(ge=1, le=10)


class BearCase(BaseModel):
    verdict: Literal["thesis_holds", "thesis_weak", "thesis_wrong"]
    counter_arguments: list[Argument] = Field(min_length=2, max_length=5)
    biggest_risk: str
    key_numbers: list[CitedNumber] = Field(min_length=1, max_length=6)
    conviction_against: int = Field(ge=1, le=10)


class RiskAssessment(BaseModel):
    risks: list[str] = Field(min_length=1, max_length=5)
    risk_level: Literal["low", "medium", "high"]
    size_multiplier: float = Field(ge=0, le=1, description="1 = full model size, 0.5 = half, 0 = don't trade")
    stop_loss_pct: float = Field(gt=0, le=0.25, description="Loss on the spread at which to exit, e.g. 0.06")
    veto: bool
    veto_reason: str | None = None


class PMDecision(BaseModel):
    decision: Literal["trade", "pass"]
    long: str
    short: str
    conviction: int = Field(ge=1, le=10)
    title: str = Field(description="One-line memo headline")
    thesis: str = Field(description="2-3 sentences: the trade and why")
    reasons: list[str] = Field(min_length=2, max_length=5)
    bear_response: str = Field(description="How the bear's strongest points are answered, or why they're accepted")
    risks: list[str] = Field(min_length=1, max_length=4)
    exit_plan: str = Field(description="When to take profit or cut: stop, horizon, what would change your mind")
    key_numbers: list[CitedNumber] = Field(min_length=3, max_length=8)


class ReleaseRead(BaseModel):
    ticker: str
    period: str = Field(description="The quarter or year the release reports, as the release names it")
    filed: str = Field(description="Filing date, copied from the input")
    results: str = Field(description="2-3 sentences: what the company reported, in its own terms")
    guidance: Literal["raised", "maintained", "lowered", "introduced", "withdrawn", "none given", "unclear"]
    guidance_detail: str = Field(description="What the outlook says, or that there is none")
    one_offs: list[str] = Field(default_factory=list, max_length=8,
                                description="Items that inflate or depress reported (GAAP) results this year")
    watch: list[str] = Field(default_factory=list, max_length=6,
                             description="What to check in the next report, at most 4")


class EarningsReport(BaseModel):
    companies: list[ReleaseRead] = Field(min_length=1, max_length=2)
    comparison: str = Field(description="2-3 sentences: what the two releases say about the pair")
    confidence: Literal["low", "medium", "high"]
    data_gaps: list[str] = Field(default_factory=list)


class FollowUpAnswer(BaseModel):
    answer: str = Field(description="The answer in plain prose, 1-3 short paragraphs")
    numbers_used: list[CitedNumber] = Field(default_factory=list, max_length=8)
    changes_the_call: bool = Field(description="True if the honest answer weakens or reverses the decision")
