# The fund-book link, tested on a small temporary copy of the Recon schema.
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.book import pretrade_check, record_proposal

SCHEMA = (Path(__file__).parent / "recon_schema.sql").read_text()


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "fund.db"
    with sqlite3.connect(path) as c:
        c.executescript(SCHEMA)
        c.execute("INSERT INTO teams VALUES (3, 'Consumer', 'D. Haddad', 40000000, 7000000, 800000)")
        c.execute("INSERT INTO securities VALUES ('KO', 'Coca-Cola', 'Consumer')")
        c.execute("INSERT INTO securities VALUES ('PEP', 'PepsiCo', 'Consumer')")
        c.execute("INSERT INTO prices VALUES ('2026-12-21', 'KO', 70.0)")
        c.execute("INSERT INTO prices VALUES ('2026-12-21', 'PEP', 140.0)")
        # long $35M of KO, short $3.5M of PEP -> gross $38.5M
        c.execute("INSERT INTO our_positions VALUES ('2026-12-21', 3, 'KO', 500000)")
        c.execute("INSERT INTO our_positions VALUES ('2026-12-21', 3, 'PEP', -25000)")
    return path


def test_pair_that_fits_passes(db):
    ok, detail = pretrade_check(500_000, "Consumer", db)
    assert ok and "$38,500,000" in detail


def test_pair_that_breaks_the_gross_limit_is_rejected(db):
    ok, detail = pretrade_check(1_000_000, "Consumer", db)
    assert not ok and "only $1,500,000 of room" in detail


def test_no_book_means_check_is_skipped():
    ok, detail = pretrade_check(1_000_000, "Consumer", None)
    assert ok and "skipped" in detail


def test_only_trades_are_recorded_for_review(db):
    rd = SimpleNamespace(long="KO", short="PEP", long_usd=500_000, stop_loss_pct=0.07)
    trade = SimpleNamespace(decision="trade", conviction=6, title="Long KO / short PEP")
    assert record_proposal("run1", rd, trade, "Consumer", db)
    assert not record_proposal("run2", rd, SimpleNamespace(decision="pass"), "Consumer", db)
    with sqlite3.connect(db) as c:
        rows = c.execute("SELECT run_id, status FROM pod_proposals").fetchall()
    assert rows == [("run1", "pending review")]
