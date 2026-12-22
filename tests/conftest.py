import pytest


@pytest.fixture(autouse=True)
def no_real_fund_book(monkeypatch):
    """Tests never read or write the real Risk & Recon database."""
    monkeypatch.setattr("src.book._db_path", lambda: None)
