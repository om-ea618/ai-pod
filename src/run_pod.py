# Run the whole AI pod on a pair and print the memo.
#   python -m src.run_pod COST TGT

import logging
import sys

from src.orchestrator import run_pod

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpx2").setLevel(logging.WARNING)


def main():
    a, b = (sys.argv[1:3] if len(sys.argv) >= 3 else ["COST", "TGT"])
    r = run_pod(a, b)
    print("\n" + r["memo"])
    print(f"\nsaved: runs/{r['run_id']}/memo.md and result.json")


if __name__ == "__main__":
    main()
