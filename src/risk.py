# Risk limits enforced in code. The risk agent can make a trade SMALLER or
# veto it, but nothing it says can make a trade bigger or looser than these
# rules allow: the model proposes, the code decides.

from pydantic import BaseModel

from src.book import pretrade_check
from src.config import load_config
from src.schemas import RiskAssessment


class Check(BaseModel):
    rule: str
    passed: bool
    detail: str


class RiskDecision(BaseModel):
    approved: bool
    long: str
    short: str
    long_usd: float
    short_usd: float
    gross_usd: float
    net_usd: float
    stop_loss_pct: float
    max_loss_usd: float
    checks: list[Check]


def size_pair(long: str, short: str, spread_vol: float, correlation: float,
              assessment: RiskAssessment, limits: dict | None = None,
              book_check=pretrade_check, short_interest: float | None = None) -> RiskDecision:
    lim = limits or load_config()["risk"]
    checks = []

    def check(rule, passed, detail):
        checks.append(Check(rule=rule, passed=passed, detail=detail))
        return passed

    ok = check("spread volatility within limit", spread_vol <= lim["max_spread_vol"],
               f"{spread_vol:.1%} vs max {lim['max_spread_vol']:.0%}")
    ok &= check("risk agent did not veto", not assessment.veto,
                assessment.veto_reason or "no veto")

    # volatility targeting: noisier spread -> smaller legs
    base = min(lim["max_leg_usd"], lim["target_annual_risk_usd"] / max(spread_vol, 1e-6))
    size = base * assessment.size_multiplier
    weak = correlation < lim["weak_hedge_correlation"]
    if weak:
        size *= 0.5
    check("hedge quality", not weak,
          f"correlation {correlation:.2f}" + (" is weak, size halved" if weak else " is acceptable"))

    crowded_at = lim.get("crowded_short_pct_float", 0.15)
    if short_interest is not None:
        crowded = short_interest > crowded_at
        if crowded:
            size *= 0.5
        check("short leg not crowded", not crowded,
              f"{short_interest:.1%} of the float is sold short vs {crowded_at:.0%} limit"
              + (", size halved" if crowded else ""))

    size = round(min(size, lim["max_leg_usd"]) / 10_000) * 10_000   # round to $10k
    ok &= check("position big enough to matter", size >= lim["min_leg_usd"],
                f"${size:,.0f} per leg vs min ${lim['min_leg_usd']:,.0f}")

    if ok:
        fits, detail = book_check(size)
        ok &= check("fits the team's gross limit in the fund book", fits, detail)

    if not ok:
        size = 0
    stop = min(assessment.stop_loss_pct, lim["max_stop_loss_pct"])
    net = 0.0  # equal dollars each side
    check("net exposure within limit", abs(net) <= lim["max_net_usd"],
          f"net ${net:,.0f} vs max ${lim['max_net_usd']:,.0f}")

    return RiskDecision(approved=ok, long=long, short=short,
                        long_usd=size, short_usd=size, gross_usd=2 * size, net_usd=net,
                        stop_loss_pct=stop, max_loss_usd=round(size * stop, 2), checks=checks)
