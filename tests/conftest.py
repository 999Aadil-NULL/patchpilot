import pytest

from agent import events


@pytest.fixture(autouse=True)
def runs_in_tmp(monkeypatch, tmp_path_factory):
    """No test writes events, prompts or states into the real runs/ directory."""
    monkeypatch.setattr(events, "RUNS_DIR", tmp_path_factory.mktemp("runs"))
