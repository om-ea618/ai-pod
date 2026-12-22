from src.facts import resolve
from src.risk import size_pair
from src.schemas import RiskAssessment

LIMITS = {"target_annual_risk_usd": 300_000, "max_leg_usd": 2_000_000, "min_leg_usd": 250_000,
          "max_net_usd": 50_000, "max_spread_vol": 0.45, "weak_hedge_correlation": 0.30,
          "max_stop_loss_pct": 0.10}


def ra(mult=1.0, stop=0.06, veto=False):
    return RiskAssessment(risks=["x"], risk_level="medium", size_multiplier=mult,
                          stop_loss_pct=stop, veto=veto, veto_reason="bad" if veto else None)


def test_volatility_targeting():
    d = size_pair("A", "B", 0.30, 0.6, ra(), LIMITS)       # 300k / 0.30 = 1.0M per leg
    assert d.approved and d.long_usd == 1_000_000 and d.short_usd == 1_000_000
    assert d.net_usd == 0 and d.max_loss_usd == 60_000


def test_cap_and_weak_hedge():
    assert size_pair("A", "B", 0.05, 0.6, ra(), LIMITS).long_usd == 2_000_000   # capped
    assert size_pair("A", "B", 0.30, 0.1, ra(), LIMITS).long_usd == 500_000     # halved


def test_model_cannot_loosen_the_stop():
    assert size_pair("A", "B", 0.30, 0.6, ra(stop=0.25), LIMITS).stop_loss_pct == 0.10


def test_rejections():
    assert not size_pair("A", "B", 0.60, 0.6, ra(), LIMITS).approved   # too volatile
    assert not size_pair("A", "B", 0.30, 0.6, ra(veto=True), LIMITS).approved
    tiny = size_pair("A", "B", 0.30, 0.6, ra(mult=0.1), LIMITS)       # 100k < min
    assert not tiny.approved and tiny.long_usd == 0


def test_fact_paths_resolve():
    sheet = {"COST": {"ratios": {"gross_margin": 0.1282}}, "market": {"pair": {"correlation": 0.38}}}
    assert resolve(sheet, "COST.ratios.gross_margin") == 0.1282
    assert resolve(sheet, "market.pair.correlation") == 0.38


def test_crowded_short_is_halved_not_rejected():
    calm = size_pair("A", "B", 0.30, 0.6, ra(), LIMITS, book_check=lambda s: (True, ""), short_interest=0.04)
    crowded = size_pair("A", "B", 0.30, 0.6, ra(), LIMITS, book_check=lambda s: (True, ""), short_interest=0.22)
    assert crowded.approved and crowded.long_usd == round(calm.long_usd / 2 / 10_000) * 10_000
    check = next(c for c in crowded.checks if c.rule == "short leg not crowded")
    assert not check.passed and "22.0% of the float" in check.detail
