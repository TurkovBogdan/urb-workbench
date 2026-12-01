"""Fixtures shared by the core tests."""

from __future__ import annotations

import pytest

from src.core.update import transport


@pytest.fixture(autouse=True)
def _no_ssh_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """The machine's own `~/.ssh/config` must not decide which HTTPS twin an update test sees."""
    monkeypatch.setattr(transport, "_ssh_hostname", lambda host: host)
