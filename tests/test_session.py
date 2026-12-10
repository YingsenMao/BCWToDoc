import pytest

from code2doc.schemas import GateStatus, Phase
from code2doc.session import SessionManager


def test_create_and_load_session(tmp_path):
    manager = SessionManager(tmp_path / "sessions")
    state = manager.create_session("test-001")
    assert state.session_id == "test-001"
    assert state.phase == Phase.BASELINE

    loaded = manager.load_session("test-001")
    assert loaded.session_id == "test-001"


def test_transition_phase(tmp_path):
    manager = SessionManager(tmp_path / "sessions")
    manager.create_session("test-001")
    manager.transition_phase("test-001", Phase.INVENTORY)

    loaded = manager.load_session("test-001")
    assert loaded.phase == Phase.INVENTORY


def test_set_gate_approve(tmp_path):
    manager = SessionManager(tmp_path / "sessions")
    manager.create_session("test-001")
    manager.transition_phase("test-001", Phase.PAUSED_GATE)

    manager.set_gate("test-001", "GATE1", GateStatus.APPROVED, note="looks good")

    loaded = manager.load_session("test-001")
    assert loaded.gates["GATE1"].status == GateStatus.APPROVED
    assert loaded.gates["GATE1"].note == "looks good"
    assert loaded.phase == Phase.UI_JUDGE


def test_set_gate_reject(tmp_path):
    manager = SessionManager(tmp_path / "sessions")
    manager.create_session("test-001")
    manager.transition_phase("test-001", Phase.PAUSED_GATE)

    manager.set_gate("test-001", "GATE1", GateStatus.REJECTED, note="needs work")

    loaded = manager.load_session("test-001")
    assert loaded.gates["GATE1"].status == GateStatus.REJECTED
    assert loaded.phase == Phase.PAUSED_GATE


def test_locked_session(tmp_path):
    manager = SessionManager(tmp_path / "sessions")
    manager.create_session("test-001")

    with manager.locked_session("test-001") as state:
        state.iteration = 5
        state.artifacts["prd"] = "PRD.md"

    loaded = manager.load_session("test-001")
    assert loaded.iteration == 5
    assert loaded.artifacts["prd"] == "PRD.md"


def test_list_sessions(tmp_path):
    manager = SessionManager(tmp_path / "sessions")
    manager.create_session("test-001")
    manager.create_session("test-002")

    sessions = manager.list_sessions()
    assert sorted(sessions) == ["test-001", "test-002"]


def test_load_nonexistent_session(tmp_path):
    manager = SessionManager(tmp_path / "sessions")
    with pytest.raises(FileNotFoundError):
        manager.load_session("nonexistent")
