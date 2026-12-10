from __future__ import annotations

import fcntl
import json
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Generator

from code2doc.schemas import GateRecord, GateStatus, Phase, SessionState


class SessionManager:
    def __init__(self, sessions_dir: Path):
        self.sessions_dir = sessions_dir
        self.sessions_dir.mkdir(parents=True, exist_ok=True)

    def create_session(self, session_id: str) -> SessionState:
        session_dir = self.sessions_dir / session_id
        session_dir.mkdir(parents=True, exist_ok=True)
        state = SessionState(session_id=session_id)
        self._save_state(session_dir, state)
        return state

    def load_session(self, session_id: str) -> SessionState:
        session_dir = self.sessions_dir / session_id
        state_path = session_dir / "state.json"
        if not state_path.exists():
            raise FileNotFoundError(f"Session not found: {session_id}")
        with open(state_path, encoding="utf-8") as f:
            data = json.load(f)
        return SessionState(**data)

    def _save_state(self, session_dir: Path, state: SessionState):
        state_path = session_dir / "state.json"
        state.updated_at = datetime.now()
        temp_path = state_path.with_suffix(".tmp")
        with open(temp_path, "w", encoding="utf-8") as f:
            f.write(state.model_dump_json(indent=2))
        temp_path.replace(state_path)

    @contextmanager
    def locked_session(self, session_id: str) -> Generator[SessionState, None, None]:
        session_dir = self.sessions_dir / session_id
        lock_path = session_dir / ".lock"

        with open(lock_path, "w") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                state = self.load_session(session_id)
                yield state
                self._save_state(session_dir, state)
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

    def transition_phase(self, session_id: str, new_phase: Phase) -> SessionState:
        with self.locked_session(session_id) as state:
            state.phase = new_phase
        return self.load_session(session_id)

    def set_gate(
        self,
        session_id: str,
        gate_id: str,
        status: GateStatus,
        note: str = "",
    ) -> SessionState:
        with self.locked_session(session_id) as state:
            gate = state.gates.get(gate_id, GateRecord())
            gate.status = status
            gate.note = note
            gate.decided_at = datetime.now()
            state.gates[gate_id] = gate
            if status == GateStatus.APPROVED:
                if state.phase == Phase.PAUSED_GATE:
                    if gate_id == "GATE1":
                        state.phase = Phase.UI_JUDGE
                    elif gate_id == "GATE2":
                        state.phase = Phase.ARCHIVE
        return self.load_session(session_id)

    def list_sessions(self) -> list[str]:
        return [
            d.name
            for d in self.sessions_dir.iterdir()
            if d.is_dir() and (d / "state.json").exists()
        ]
