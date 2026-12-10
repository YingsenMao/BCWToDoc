from __future__ import annotations

from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from code2doc.schemas import QAReport, SyncReport, UIVerdict


class ReportRenderer:
    def __init__(self, templates_dir: Path | None = None):
        if templates_dir is None:
            templates_dir = Path(__file__).parent / "templates"
        self.env = Environment(
            loader=FileSystemLoader(str(templates_dir)),
            autoescape=select_autoescape(["html", "xml"]),
        )

    def render_sync_report(self, report: SyncReport, output_path: Path):
        template = self.env.get_template("sync_report.md.j2")
        content = template.render(report=report, generated_at=datetime.now())
        output_path.write_text(content, encoding="utf-8")

    def render_ui_report(self, verdicts: list[UIVerdict], output_path: Path):
        template = self.env.get_template("ui_report.md.j2")
        content = template.render(verdicts=verdicts, generated_at=datetime.now())
        output_path.write_text(content, encoding="utf-8")

    def render_qa_report(self, report: QAReport, output_path: Path):
        template = self.env.get_template("qa_report.md.j2")
        content = template.render(report=report, generated_at=datetime.now())
        output_path.write_text(content, encoding="utf-8")

    def render_terminal_summary(
        self,
        session_id: str,
        phase: str,
        duration_s: float,
        token_usage: dict,
        gate_status: str,
        critical_count: int,
        todo_count: int,
        archive_version: str | None,
    ) -> str:
        lines = [
            "=== code2doc Session Summary ===",
            f"Session: {session_id}",
            f"Phase: {phase}",
            f"Duration: {duration_s:.1f}s",
            f"Tokens: {token_usage.get('total', 0):,}",
            f"Gate: {gate_status}",
            f"Critical issues: {critical_count}",
            f"Todo items: {todo_count}",
        ]
        if archive_version:
            lines.append(f"Archive: {archive_version}")
        lines.append("=" * 32)
        return "\n".join(lines)
