import pytest

from code2doc.gate_manager import (
    GateManager,
    prepare_gate1_materials,
    prepare_gate2_materials,
    render_gate_summary,
)
from code2doc.schemas import BaselineInfo, SyncReport


@pytest.fixture
def gate_workspace(tmp_path):
    session_dir = tmp_path / "session"
    session_dir.mkdir()
    return GateManager(session_dir), session_dir


def test_create_gate(gate_workspace):
    manager, session_dir = gate_workspace

    materials = {"test": "data"}
    gate_file = manager.create_gate("GATE1", materials)

    assert gate_file.exists()
    assert gate_file.name == "GATE1.json"


def test_list_gates(gate_workspace):
    manager, session_dir = gate_workspace

    manager.create_gate("GATE1", {"test": "data1"})
    manager.create_gate("GATE2", {"test": "data2"})

    gates = manager.list_gates()
    assert len(gates) == 2
    gate_ids = {g["gate_id"] for g in gates}
    assert gate_ids == {"GATE1", "GATE2"}


def test_approve_gate(gate_workspace):
    manager, session_dir = gate_workspace

    manager.create_gate("GATE1", {"test": "data"})
    success = manager.approve_gate("GATE1", note="Looks good")

    assert success is True

    gate_data = manager.get_gate("GATE1")
    assert gate_data["status"] == "approved"
    assert gate_data["note"] == "Looks good"
    assert gate_data["decided_at"] is not None


def test_reject_gate(gate_workspace):
    manager, session_dir = gate_workspace

    manager.create_gate("GATE1", {"test": "data"})
    success = manager.reject_gate("GATE1", note="Needs work")

    assert success is True

    gate_data = manager.get_gate("GATE1")
    assert gate_data["status"] == "rejected"
    assert gate_data["note"] == "Needs work"


def test_get_gate_not_found(gate_workspace):
    manager, session_dir = gate_workspace

    gate_data = manager.get_gate("NONEXISTENT")
    assert gate_data is None


def test_approve_gate_not_found(gate_workspace):
    manager, session_dir = gate_workspace

    success = manager.approve_gate("NONEXISTENT")
    assert success is False


def test_prepare_gate1_materials():
    sync_report = SyncReport(
        baseline=BaselineInfo(
            date="2026-12-09",
            backend_sha="abc123",
            web_sha="def456",
            admin_sha="ghi789",
        ),
        commit_counts={"backend": 10, "web": 5},
        clusters=[],
    )

    materials = prepare_gate1_materials(
        sync_report=sync_report,
        prd_diff="--- a/PRD.md\n+++ b/PRD.md\n@@ -1,3 +1,3 @@",
        pending_confirm=["Permission matrix unclear"],
        high_risk=["Dead code detected"],
    )

    assert "sync_report" in materials
    assert "prd_diff" in materials
    assert "pending_confirm" in materials
    assert "high_risk" in materials
    assert materials["summary"]["clusters"] == 0
    assert materials["summary"]["pending"] == 1
    assert materials["summary"]["high_risk"] == 1


def test_prepare_gate2_materials():
    qa_report = {
        "passed": False,
        "items": [
            {"id": "qa-001", "severity": "critical", "description": "Missing figure width"},
        ],
    }

    materials = prepare_gate2_materials(
        qa_report=qa_report,
        compliance_report={"status": "review"},
        pdf_preview_pages=["page_1.png", "page_2.png"],
        manifest_draft={"version": "V2.1.18.0"},
        figure_requests_status={"new": 2, "update": 1, "delete": 0},
    )

    assert "qa_report" in materials
    assert "compliance_report" in materials
    assert materials["summary"]["qa_passed"] is False
    assert materials["summary"]["critical_issues"] == 1


def test_render_gate_summary(gate_workspace):
    manager, session_dir = gate_workspace

    manager.create_gate("GATE1", {"summary": {"clusters": 5, "pending": 2}})
    gate_data = manager.get_gate("GATE1")

    summary = render_gate_summary(gate_data)
    assert "GATE1" in summary
    assert "pending" in summary
    assert "clusters: 5" in summary
