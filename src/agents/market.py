from src.engine import run_agent
from src.schemas import MarketReport
from src.tools.market import get_pair_market_data
from src.tools.sec import get_fundamentals
from src.tracing import Tracer


def run(long_t: str, short_t: str, tracer: Tracer, client=None,
        as_of: str | None = None) -> tuple[MarketReport, dict]:
    shares = None
    if as_of:       # a backtest values each company with the share count known on that date
        shares = {t.upper(): get_fundamentals(t, as_of=as_of)["shares_outstanding"] for t in (long_t, short_t)}
    payload = get_pair_market_data(long_t, short_t, as_of, shares)
    return run_agent("market", payload, MarketReport, tracer, client), payload
