from src.engine import run_agent
from src.schemas import NewsReport
from src.tools.news import get_news
from src.tracing import Tracer


def run(a: str, b: str, tracer: Tracer, client=None) -> tuple[NewsReport, dict]:
    payload = {"headlines": {a.upper(): get_news(a), b.upper(): get_news(b)}}
    return run_agent("news", payload, NewsReport, tracer, client), payload
