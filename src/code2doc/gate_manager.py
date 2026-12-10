from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from code2doc.schemas import SyncReport


class GateManager:
    def __init__(self, session_dir: Path):
        self.session_dir = session_dir
        self.gate_dir = session_dir / "gate"
        self.gate_dir.mkdir(parents=True, exist_ok=True)

    def create_gate(self, gate_id: str, materials: dict[str, Any]) -> Path:
        """Create a gate with materials for review."""
        gate_file = self.gate_dir / f"{gate_id}.json"
        gate_data = {
            "gate_id": gate_id,
            "status": "pending",
            "materials": materials,
            "created_at": datetime.now().isoformat(),
            "decided_at": None,
            "note": "",
        }
        gate_file.write_text(json.dumps(gate_data, indent=2, ensure_ascii=False))
        return gate_file

    def list_gates(self) -> list[dict]:
        """List all gates and their status."""
        gates = []
        for gate_file in self.gate_dir.glob("*.json"):
            with open(gate_file, encoding="utf-8") as f:
                gate_data = json.load(f)
            gates.append(gate_data)
        return gates

    def approve_gate(self, gate_id: str, note: str = "") -> bool:
        """Approve a gate."""
        gate_file = self.gate_dir / f"{gate_id}.json"
        if not gate_file.exists():
            return False

        with open(gate_file, encoding="utf-8") as f:
            gate_data = json.load(f)

        gate_data["status"] = "approved"
        gate_data["decided_at"] = datetime.now().isoformat()
        gate_data["note"] = note

        gate_file.write_text(json.dumps(gate_data, indent=2, ensure_ascii=False))
        return True

    def reject_gate(self, gate_id: str, note: str = "") -> bool:
        """Reject a gate with a note."""
        gate_file = self.gate_dir / f"{gate_id}.json"
        if not gate_file.exists():
            return False

        with open(gate_file, encoding="utf-8") as f:
            gate_data = json.load(f)

        gate_data["status"] = "rejected"
        gate_data["decided_at"] = datetime.now().isoformat()
        gate_data["note"] = note

        gate_file.write_text(json.dumps(gate_data, indent=2, ensure_ascii=False))
        return True

    def get_gate(self, gate_id: str) -> dict | None:
        """Get gate details."""
        gate_file = self.gate_dir / f"{gate_id}.json"
        if not gate_file.exists():
            return None

        with open(gate_file, encoding="utf-8") as f:
            return json.load(f)

    def prompt_tty(self, gate_id: str, summary: str) -> tuple[bool, str]:
        """Prompt user in TTY mode for gate decision."""
        print(f"\n{'=' * 60}")
        print(f"GATE: {gate_id}")
        print(f"{'=' * 60}")
        print(summary)
        print(f"{'=' * 60}")

        while True:
            choice = input("Approve? [y/n + note]: ").strip()
            if choice.lower().startswith("y"):
                note = input("Note (optional): ").strip()
                self.approve_gate(gate_id, note)
                return True, note
            elif choice.lower().startswith("n"):
                note = input("Rejection reason: ").strip()
                self.reject_gate(gate_id, note)
                return False, note
            else:
                print("Please enter 'y' or 'n'")


def prepare_gate1_materials(
    sync_report: SyncReport,
    prd_diff: str,
    pending_confirm: list[str],
    high_risk: list[str],
) -> dict[str, Any]:
    """Prepare materials for GATE1 (PRD confirmation)."""
    return {
        "sync_report": sync_report.model_dump(),
        "prd_diff": prd_diff,
        "pending_confirm": pending_confirm,
        "high_risk": high_risk,
        "summary": {
            "clusters": len(sync_report.clusters),
            "pending": len(pending_confirm),
            "high_risk": len(high_risk),
        },
    }


def prepare_gate2_materials(
    qa_report: dict,
    compliance_report: dict,
    pdf_preview_pages: list[str],
    manifest_draft: dict,
    figure_requests_status: dict,
) -> dict[str, Any]:
    """Prepare materials for GATE2 (manual release confirmation)."""
    return {
        "qa_report": qa_report,
        "compliance_report": compliance_report,
        "pdf_preview_pages": pdf_preview_pages,
        "manifest_draft": manifest_draft,
        "figure_requests_status": figure_requests_status,
        "summary": {
            "qa_passed": qa_report.get("passed", False),
            "critical_issues": len(
                [i for i in qa_report.get("items", []) if i.get("severity") == "critical"]
            ),
            "figure_requests": figure_requests_status,
        },
    }


def render_gate_summary(gate_data: dict) -> str:
    """Render a human-readable summary of gate materials."""
    gate_id = gate_data["gate_id"]
    materials = gate_data["materials"]
    summary = materials.get("summary", {})

    lines = [
        f"Gate: {gate_id}",
        f"Status: {gate_data['status']}",
        f"Created: {gate_data['created_at']}",
    ]

    if gate_data.get("decided_at"):
        lines.append(f"Decided: {gate_data['decided_at']}")
        lines.append(f"Note: {gate_data.get('note', '')}")

    lines.append("\nSummary:")
    for key, value in summary.items():
        lines.append(f"  - {key}: {value}")

    return "\n".join(lines)
