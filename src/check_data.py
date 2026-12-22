# Quick live check of all three data tools for one pair.
#   python -m src.check_data COST TGT

import json
import logging
import sys

from src.tools.market import get_pair_market_data
from src.tools.news import get_news
from src.tools.sec import get_fundamentals

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def main():
    a, b = (sys.argv[1:3] if len(sys.argv) >= 3 else ["COST", "TGT"])

    for t in (a, b):
        f = get_fundamentals(t)
        rev = f["metrics"].get("revenue", {}).get("values", [{}])[0]
        print(f"\n{t}: {f['company']}")
        print(f"  latest revenue: ${rev.get('value', 0):,.0f} (FY ending {rev.get('period_end')})")
        print(f"  ratios: {json.dumps(f['ratios'])}")

    m = get_pair_market_data(a, b)
    print(f"\nmarket data as of {m['as_of']}")
    for t, s in m["stocks"].items():
        print(f"  {t}: 12m return {s['return_12m']:+.1%}, vol {s['volatility_annual']:.1%}, beta {s['beta']}")
    print(f"  pair correlation: {m['pair']['correlation']}")

    for t in (a, b):
        news = get_news(t, limit=3)
        print(f"\n{t} headlines ({len(news)} shown):")
        for n in news:
            print(f"  - {n['title']} ({n['publisher']})")


if __name__ == "__main__":
    main()
