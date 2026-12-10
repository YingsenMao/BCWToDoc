import pytest

from code2doc.report import ReportRenderer
from code2doc.schemas import (
    BaselineInfo,
    EvidenceItem,
    EvidenceKind,
    FeatureCluster,
    QAItem,
    QALayer,
    QAReport,
    Severity,
    SyncReport,
    UIVerdict,
)


@pytest.fixture
def renderer():
    return ReportRenderer()


def test_render_sync_report(renderer, tmp_path):
    report = SyncReport(
        baseline=BaselineInfo(
            date="2026-12-09",
            backend_sha="abc123def456",
            web_sha="def456abc123",
            admin_sha="",
            migrate_versions=["V2.1.15", "V2.1.16"],
        ),
        commit_counts={"backend": 10, "web": 5, "admin": 0},
        clusters=[
            FeatureCluster(
                id="feat_patient",
                title="feat(patient)",
                repo="backend",
                apis=["/patient/list"],
                components=["PatientController"],
            )
        ],
        reverted=["abc1234"],
        pending_confirm=["Permission matrix needs review"],
        high_risk=["Dead code detected"],
    )

    output_path = tmp_path / "sync_report.md"
    renderer.render_sync_report(report, output_path)

    content = output_path.read_text()
    assert "Sync Report" in content
    assert "2026-12-09" in content
    assert "abc123de" in content
    assert "feat_patient" in content
    assert "Permission matrix" in content


def test_render_ui_report(renderer, tmp_path):
    verdicts = [
        UIVerdict(
            cluster_id="feat_patient",
            is_ui_change=True,
            confidence=0.95,
            evidence=[
                EvidenceItem(
                    file="src/views/patient/List.vue",
                    kind=EvidenceKind.VIEW,
                    summary="Added filter component",
                )
            ],
            affected_manual_sections=["3.3"],
            model="qwen-plus",
        ),
        UIVerdict(
            cluster_id="fix_device",
            is_ui_change=False,
            confidence=0.85,
            evidence=[],
            affected_manual_sections=[],
            model="qwen-plus",
        ),
    ]

    output_path = tmp_path / "ui_report.md"
    renderer.render_ui_report(verdicts, output_path)

    content = output_path.read_text()
    assert "UI Change Report" in content
    assert "UI changes detected: 1" in content
    assert "No UI changes: 1" in content
    assert "feat_patient" in content
    assert "95.0%" in content


def test_render_qa_report(renderer, tmp_path):
    report = QAReport(
        layer=QALayer.RENDER,
        items=[
            QAItem(
                id="qa-001",
                severity=Severity.CRITICAL,
                section="3.3",
                description="Missing figure width attribute",
                evidence="Line 42: ![](img/fig-001.png)",
                fix_hint='Add {width="4in"} to image',
            ),
            QAItem(
                id="qa-002",
                severity=Severity.MINOR,
                section="3.4",
                description="Table column count mismatch",
                evidence="Header has 3 columns, body has 4",
                fix_hint="",
            ),
        ],
        passed=False,
        iteration=1,
    )

    output_path = tmp_path / "qa_report.md"
    renderer.render_qa_report(report, output_path)

    content = output_path.read_text()
    assert "QA Report" in content
    assert "**Passed**: No" in content
    assert "**Critical**: 1" in content
    assert "**Minor**: 1" in content
    assert "Missing figure width" in content


def test_render_terminal_summary(renderer):
    summary = renderer.render_terminal_summary(
        session_id="sess-20261209-01",
        phase="gate_prd",
        duration_s=125.5,
        token_usage={"total": 150000, "input": 120000, "output": 30000},
        gate_status="pending",
        critical_count=0,
        todo_count=3,
        archive_version="V2.1.18.0-r1",
    )

    assert "sess-20261209-01" in summary
    assert "gate_prd" in summary
    assert "125.5s" in summary
    assert "150,000" in summary
    assert "pending" in summary
    assert "3" in summary
    assert "V2.1.18.0-r1" in summary
