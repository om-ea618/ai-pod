# Checks a pair before any model call is made, so a typo or an unsupported
# ticker costs nothing and gets a plain explanation instead of a stack trace.

import re

from src.tools.sec import get_fundamentals

TICKER = re.compile(r"^[A-Z]{1,5}([.-][A-Z])?$")


class PodInputError(ValueError):
    """The pair can't be run as given. The message says what to change."""


def check_pair(a: str, b: str, fundamentals=get_fundamentals) -> None:
    a, b = a.strip().upper(), b.strip().upper()
    for t in (a, b):
        if not TICKER.match(t):
            raise PodInputError(f"'{t}' doesn't look like a US ticker. Use symbols like COST or BRK.B.")
    if a == b:
        raise PodInputError("A pair needs two different tickers.")

    for t in (a, b):
        try:
            f = fundamentals(t)
        except ValueError as e:
            raise PodInputError(f"{t} isn't in the SEC's company list. Check the symbol.") from e
        revenue = f["metrics"].get("revenue", {})
        if not revenue.get("values") or revenue.get("stale"):
            raise PodInputError(
                f"{t} is registered with the SEC as {f.get('company', t)}, which has no recent 10-K revenue. "
                "ETFs, funds and foreign companies that file a 20-F aren't supported. If the company recently "
                "re-registered under a new holding company, add its old CIK under sec.cik_overrides in config.yaml.")
