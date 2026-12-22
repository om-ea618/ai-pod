# Connects the pod to the fund's book: the Morning Risk & Recon database.
#
# Before a trade is approved, the pod checks it against the team's real
# gross limit, using that team's current positions. The pod never touches
# positions: an approved idea is written to its own table, pod_proposals,
# for a human to review.

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from src.config import ROOT, load_config

CURRENT_EXPOSURE = """
SELECT ROUND(SUM(ABS(o.quantity * p.close_price)), 0) AS gross,
       ROUND(SUM(o.quantity * p.close_price), 0)      AS net,
       t.max_gross_exposure, t.max_net_exposure, o.position_date
FROM our_positions o
JOIN prices p ON p.ticker = o.ticker AND p.price_date = o.position_date
JOIN teams  t ON t.team_id = o.team_id
WHERE t.team_name = :team
  AND o.position_date = (SELECT MAX(position_date) FROM our_positions)
GROUP BY t.team_id
"""

PROPOSALS = """
CREATE TABLE IF NOT EXISTS pod_proposals (
    run_id        TEXT PRIMARY KEY,
    created_at    TEXT NOT NULL,
    team_name     TEXT NOT NULL,
    long_ticker   TEXT NOT NULL,
    short_ticker  TEXT NOT NULL,
    leg_usd       REAL NOT NULL,
    stop_loss_pct REAL NOT NULL,
    conviction    INTEGER NOT NULL,
    title         TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'pending review'
)
"""


def _db_path() -> Path | None:
    cfg = load_config().get("book") or {}
    if not cfg.get("db_path"):
        return None
    path = (ROOT / cfg["db_path"]).resolve()
    return path if path.exists() else None


def team_exposure(team: str, db: Path | None = None) -> dict | None:
    db = db or _db_path()
    if db is None:
        return None
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(CURRENT_EXPOSURE, {"team": team}).fetchone()
    return dict(row) if row else None


def pretrade_check(leg_usd: float, team: str | None = None, db: Path | None = None) -> tuple[bool, str]:
    """(passed, detail). A dollar-neutral pair adds 2 x leg to gross and nothing to net."""
    team = team or (load_config().get("book") or {}).get("team", "")
    exp = team_exposure(team, db)
    if exp is None:
        return True, "book not connected, check skipped"
    new_gross = exp["gross"] + 2 * leg_usd
    room = exp["max_gross_exposure"] - exp["gross"]
    detail = (f"{team} gross ${exp['gross']:,.0f} + ${2 * leg_usd:,.0f} = ${new_gross:,.0f} "
              f"vs limit ${exp['max_gross_exposure']:,.0f} (book {exp['position_date']})")
    if new_gross > exp["max_gross_exposure"]:
        detail += f"; only ${max(room, 0):,.0f} of room"
        return False, detail
    return True, detail


def record_proposal(run_id: str, risk_decision, pm, team: str | None = None,
                    db: Path | None = None) -> bool:
    db = db or _db_path()
    if db is None or pm.decision != "trade":
        return False
    team = team or load_config()["book"]["team"]
    with sqlite3.connect(db) as conn:
        conn.execute(PROPOSALS)
        conn.execute(
            "INSERT OR REPLACE INTO pod_proposals (run_id, created_at, team_name, long_ticker, "
            "short_ticker, leg_usd, stop_loss_pct, conviction, title) VALUES (?,?,?,?,?,?,?,?,?)",
            (run_id, datetime.now(timezone.utc).isoformat(timespec="seconds"), team,
             risk_decision.long, risk_decision.short, risk_decision.long_usd,
             risk_decision.stop_loss_pct, pm.conviction, pm.title))
    return True


def list_proposals(db: Path | None = None) -> list[dict]:
    """Ideas the pod approved, newest first, for the review queue."""
    db = db or _db_path()
    if db is None:
        return []
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute(PROPOSALS)
        rows = conn.execute("SELECT * FROM pod_proposals ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]
