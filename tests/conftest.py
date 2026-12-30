import pytest

from app import hardcover


@pytest.fixture(autouse=True)
def offline_hardcover(monkeypatch):
    """Keep tests off the network and start each one with an empty cache."""
    monkeypatch.setattr(hardcover, "HARDCOVER_API_KEY", "")
    monkeypatch.setattr(hardcover, "_cache", None)
