from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class TraceWriter:
    def __init__(self, session_dir: Path):
        self.session_dir = session_dir
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self.trace_path = session_dir / "trace.jsonl"
        self._file = None

    def __enter__(self):
        self._file = open(self.trace_path, "a", encoding="utf-8")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._file:
            self._file.close()
            self._file = None

    def _write(self, event_type: str, data: dict[str, Any]):
        if not self._file:
            raise RuntimeError("TraceWriter not in context manager")
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event_type,
            **data,
        }
        self._file.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._file.flush()

    def phase_enter(self, phase: str, **kwargs):
        self._write("phase_enter", {"phase": phase, **kwargs})

    def phase_exit(self, phase: str, status: str = "ok", **kwargs):
        self._write("phase_exit", {"phase": phase, "status": status, **kwargs})

    def tool_call(self, tool: str, exit_code: int, duration_s: float, **kwargs):
        self._write(
            "tool_call",
            {"tool": tool, "exit_code": exit_code, "duration_s": duration_s, **kwargs},
        )

    def llm_call(
        self,
        model: str,
        tokens_in: int,
        tokens_out: int,
        latency_s: float,
        retry: int = 0,
        **kwargs,
    ):
        self._write(
            "llm_call",
            {
                "model": model,
                "tokens_in": tokens_in,
                "tokens_out": tokens_out,
                "latency_s": latency_s,
                "retry": retry,
                **kwargs,
            },
        )

    def gate(self, gate_id: str, decision: str, note: str = "", **kwargs):
        self._write(
            "gate",
            {"gate_id": gate_id, "decision": decision, "note": note, **kwargs},
        )

    def degrade(self, reason: str, **kwargs):
        self._write("degrade", {"reason": reason, **kwargs})
