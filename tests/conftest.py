import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from clinica.tools import agenda_db  # noqa: E402

# Quarta-feira, 02/12/2026 10:00 — relógio fixo para testes determinísticos.
AGORA_FIXO = datetime(2026, 12, 2, 10, 0)


class ContextoFalso:
    """Imita o ToolContext do ADK (só precisamos do .state)."""

    def __init__(self, estado=None):
        self.state = dict(estado or {})


@pytest.fixture(autouse=True)
def agenda_isolada(tmp_path, monkeypatch):
    monkeypatch.setenv("CLINICA_DB_PATH", str(tmp_path / "agenda.json"))
    monkeypatch.setattr(agenda_db, "agora", lambda: AGORA_FIXO)
    agenda_db.resetar_agenda()
    yield tmp_path / "agenda.json"


@pytest.fixture
def ctx():
    return ContextoFalso()
