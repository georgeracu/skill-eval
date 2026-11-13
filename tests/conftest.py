import pytest

from skill_eval import judge


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch):
    """Judge retries back off between attempts; no test waits for one."""
    waits = []
    monkeypatch.setattr(judge, "sleep", waits.append)
    return waits
