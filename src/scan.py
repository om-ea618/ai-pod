# Run the pod over a list of pairs and rank the results.
#   python -m src.scan                      (the default list below)
#   python -m src.scan COST:TGT KO:PEP      (your own pairs, long:short)
#
# Each pair is a full pod run (8-10 agent calls), so a scan of 8 pairs
# takes several minutes. Pairs run one after another to stay well inside
# API rate limits.

import sys

from src.config import ROOT
from src.engine import AccountError
from src.orchestrator import run_pod

DEFAULT_PAIRS = ["COST:TGT", "HD:LOW", "KO:PEP", "WMT:TGT",
                 "V:MA", "MSFT:ORCL", "UNH:CVS", "XOM:CVX"]


def main(pairs: list[str]) -> None:
    rows = []
    for p in pairs:
        a, b = p.upper().split(":")
        print(f"running {a} / {b} ...", flush=True)
        try:
            r = run_pod(a, b)
            pm, rd = r["pm"], r["risk_decision"]
            rows.append((pm.decision.upper(), pm.conviction, f"{a}/{b}",
                         f"${rd.long_usd:,.0f}" if pm.decision == "trade" else "-",
                         pm.title, r["run_id"]))
        except AccountError as e:          # no credit: every pair after this would fail too
            rows.append(("ERROR", 0, f"{a}/{b}", "-", str(e)[:80], "-"))
            rows += [("NOT RUN", 0, p.upper().replace(":", "/"), "-", "stopped: account error", "-")
                     for p in pairs[pairs.index(p) + 1:]]
            print(f"\n{e}")
            break
        except Exception as e:             # one bad pair shouldn't stop the scan
            rows.append(("ERROR", 0, f"{a}/{b}", "-", str(e)[:80], "-"))

    rows.sort(key=lambda r: (r[0] != "TRADE", -r[1]))
    lines = ["| Decision | Conviction | Pair | Per leg | Title | Run |", "|---|---|---|---|---|---|"]
    lines += [f"| {d} | {c}/10 | {p} | {s} | {t} | `{rid}` |" for d, c, p, s, t, rid in rows]
    table = "\n".join(lines)
    from datetime import datetime
    out = ROOT / "runs" / f"scan-{datetime.now():%Y%m%d-%H%M}.md"      # earlier scans are kept
    out.parent.mkdir(exist_ok=True)
    out.write_text("# Pair scan\n\n" + table + "\n")
    (ROOT / "runs" / "scan.md").write_text(out.read_text())               # latest, for convenience
    print("\n" + table + f"\n\nsaved: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main(sys.argv[1:] or DEFAULT_PAIRS)
