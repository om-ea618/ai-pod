import pytest


@pytest.fixture(autouse=True)
def no_real_fund_book(monkeypatch):
    """Tests never read or write the real Risk & Recon database."""
    monkeypatch.setattr("src.book._db_path", lambda: None)


@pytest.fixture(autouse=True)
def no_network_in_orchestrator(monkeypatch):
    """The pod's pre-flight check and chart history both need the internet."""
    monkeypatch.setattr("src.orchestrator.check_pair", lambda a, b: None)
    monkeypatch.setattr("src.orchestrator.get_pair_history", lambda a, b: None)
