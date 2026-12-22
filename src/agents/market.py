from src.engine import run_agent
from src.schemas import MarketReport
from src.tools.market import get_pair_market_data
from src.tracing import Tracer


def run(long_t: str, short_t: str, tracer: Tracer, client=None) -> tuple[MarketReport, dict]:
    payload = get_pair_market_data(long_t, short_t)
    return run_agent("market", payload, MarketReport, tracer, client), payload
