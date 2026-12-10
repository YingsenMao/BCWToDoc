from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from code2doc.archive import create_archive
from code2doc.config import Settings
from code2doc.consistency import check_prd_l1
from code2doc.figures import (
    FigureRegistryManager,
    generate_figure_requests,
    render_figure_requests_md,
)
from code2doc.gate_manager import GateManager, prepare_gate1_materials, prepare_gate2_materials
from code2doc.git_recon import cluster_commits, detect_baseline, get_diff_summary, list_commits
from code2doc.llm_gateway import LLMGateway
from code2doc.manual_author import apply_patch, rewrite_chapters_parallel, split_source_by_chapters
from code2doc.manual_build import check_conventions, run_build
from code2doc.prd_editor import create_snapshot, update_version_header
from code2doc.prompt_assembler import PromptAssembler
from code2doc.report import ReportRenderer
from code2doc.research_worker import run_parallel_workers
from code2doc.review_agent import (
    run_regulatory_qa,
    run_render_qa,
)
from code2doc.schemas import Phase, SyncReport
from code2doc.session import SessionManager
from code2doc.trace import TraceWriter
from code2doc.ui_classifier import classify_ui_changes_parallel


class Orchestrator:
    def __init__(self, config: Settings, session_id: str):
        self.config = config
        self.session_id = session_id
        self.session_manager = SessionManager(Path(config.observability.sessions_dir))
        self.gate_manager = GateManager(self.session_manager.sessions_dir / session_id)
        self.trace_writer = TraceWriter(self.session_manager.sessions_dir / session_id)
        self.llm_gateway = LLMGateway(config.llm)
        self.prompt_assembler = PromptAssembler(Path("prompts"))
        self.report_renderer = ReportRenderer()

    async def run(self, baseline_date: str | None = None, skip_phases: list[str] | None = None):
        """Run the full pipeline."""
        skip_phases = skip_phases or []

        state = self.session_manager.create_session(self.session_id)
        session_dir = self.session_manager.sessions_dir / self.session_id
        session_dir.mkdir(parents=True, exist_ok=True)

        with self.trace_writer as trace:
            try:
                # S1-S2: Baseline and inventory
                if "baseline" not in skip_phases:
                    trace.phase_enter("baseline")
                    baseline = detect_baseline(
                        Path(self.config.repos.backend),
                        Path(self.config.repos.web),
                        Path(self.config.repos.admin),
                    )
                    state.baseline = baseline
                    self.session_manager.transition_phase(self.session_id, Phase.INVENTORY)

                    backend_commits = list_commits(
                        Path(self.config.repos.backend), since=baseline_date
                    )
                    web_commits = list_commits(Path(self.config.repos.web), since=baseline_date)
                    admin_commits = list_commits(Path(self.config.repos.admin), since=baseline_date)

                    all_commits = backend_commits + web_commits + admin_commits
                    clusters = cluster_commits(all_commits, "all")

                    sync_report = SyncReport(
                        baseline=baseline,
                        commit_counts={
                            "backend": len(backend_commits),
                            "web": len(web_commits),
                            "admin": len(admin_commits),
                        },
                        clusters=clusters,
                    )

                    # Save sync report
                    sync_report_path = session_dir / "sync_report.json"
                    sync_report_path.write_text(sync_report.model_dump_json(indent=2))
                    state.artifacts["sync_report"] = str(sync_report_path)

                    # Generate diff summaries for each cluster
                    diffs_dir = session_dir / "diffs"
                    diffs_dir.mkdir(exist_ok=True)
                    diff_summaries = {}
                    for cluster in clusters:
                        if cluster.commits:
                            diff_summary = get_diff_summary(
                                Path(self.config.repos.backend),
                                cluster.commits[0].sha,
                            )
                            diff_summaries[cluster.id] = diff_summary

                    self.session_manager.transition_phase(self.session_id, Phase.CLUSTER)
                    trace.phase_exit("baseline")

                # S3-S6: Research and PRD update
                if "research" not in skip_phases:
                    trace.phase_enter("research")

                    # Load sync report
                    sync_report_path = session_dir / "sync_report.json"
                    sync_report = SyncReport.model_validate_json(sync_report_path.read_text())

                    # Run research workers
                    backend_clusters = [c.id for c in sync_report.clusters if c.repo == "backend"]
                    frontend_clusters = [c.id for c in sync_report.clusters if c.repo == "web"]

                    results, failed_clusters = await run_parallel_workers(
                        clusters=sync_report.clusters,
                        diff_summaries=diff_summaries,
                        backend_clusters=backend_clusters,
                        frontend_clusters=frontend_clusters,
                        llm_gateway=self.llm_gateway,
                        prompt_assembler=self.prompt_assembler,
                        max_concurrent=self.config.concurrency.research_workers,
                    )

                    # Save research results
                    research_path = session_dir / "research_results.json"
                    import json

                    research_path.write_text(json.dumps(results, indent=2, ensure_ascii=False))

                    # PRD consistency check
                    prd_path = Path(self.config.prd)
                    if prd_path.exists():
                        # Create snapshot before editing
                        create_snapshot(session_dir, prd_path)

                        violations = check_prd_l1(prd_path)
                        if violations:
                            print(f"PRD consistency violations: {len(violations)}")

                        # Update version header
                        update_version_header(
                            prd_path,
                            new_version="1.6",  # TODO: Calculate from baseline
                            baseline_date=baseline.date
                            if baseline
                            else datetime.now().strftime("%Y-%m-%d"),
                        )

                    self.session_manager.transition_phase(self.session_id, Phase.PRD_UPDATE)
                    trace.phase_exit("research")

                # GATE1
                if "gate1" not in skip_phases:
                    trace.phase_enter("gate_prd")
                    self.session_manager.transition_phase(self.session_id, Phase.PAUSED_GATE)

                    # Prepare GATE1 materials
                    sync_report_path = session_dir / "sync_report.json"
                    sync_report = SyncReport.model_validate_json(sync_report_path.read_text())

                    materials = prepare_gate1_materials(
                        sync_report=sync_report,
                        prd_diff="",  # TODO: Generate actual diff
                        pending_confirm=[],  # TODO: Extract from research results
                        high_risk=[],  # TODO: Extract from research results
                    )

                    self.gate_manager.create_gate("GATE1", materials)

                    # In TTY mode, prompt user; otherwise auto-approve for testing
                    if self.config.gates.tty_prompt == "auto" and sys.stdin.isatty():
                        gate_data = self.gate_manager.get_gate("GATE1")
                        from code2doc.gate_manager import render_gate_summary

                        summary = render_gate_summary(gate_data)
                        approved, note = self.gate_manager.prompt_tty("GATE1", summary)
                    else:
                        # Auto-approve for non-TTY or testing
                        self.gate_manager.approve_gate("GATE1", "Auto-approved")

                    self.session_manager.transition_phase(self.session_id, Phase.UI_JUDGE)
                    trace.phase_exit("gate_prd")

                # S7: UI judgment
                if "ui_judge" not in skip_phases:
                    trace.phase_enter("ui_judge")

                    # Load sync report
                    sync_report_path = session_dir / "sync_report.json"
                    sync_report = SyncReport.model_validate_json(sync_report_path.read_text())

                    # Classify UI changes
                    verdicts = await classify_ui_changes_parallel(
                        clusters=sync_report.clusters,
                        diff_summaries=diff_summaries,
                        llm_gateway=self.llm_gateway,
                        prompt_assembler=self.prompt_assembler,
                        max_concurrent=self.config.concurrency.ui_judge_workers,
                    )

                    # Save verdicts
                    verdicts_path = session_dir / "ui_verdicts.json"
                    import json

                    verdicts_path.write_text(
                        json.dumps([v.model_dump() for v in verdicts], indent=2)
                    )

                    # Check if any UI changes
                    has_ui_changes = any(v.is_ui_change for v in verdicts)

                    if has_ui_changes:
                        # Generate figure requests
                        registry_manager = FigureRegistryManager(
                            Path(self.config.figures.registry),
                            Path(self.config.figures.lib_dir),
                            Path(self.config.figures.inbox),
                        )
                        figure_requests = generate_figure_requests(verdicts, registry_manager)

                        # Save figure requests
                        requests_path = Path("reports/figure-requests.md")
                        requests_path.parent.mkdir(parents=True, exist_ok=True)
                        render_figure_requests_md(figure_requests, requests_path)

                        self.session_manager.transition_phase(self.session_id, Phase.FIGURES_PLAN)
                    else:
                        # Skip manual chain
                        self.session_manager.transition_phase(self.session_id, Phase.ARCHIVE)

                    trace.phase_exit("ui_judge")

                # S8-S11: Manual chain
                if "manual" not in skip_phases and has_ui_changes:
                    trace.phase_enter("manual_update")

                    # Load verdicts
                    verdicts_path = session_dir / "ui_verdicts.json"
                    import json

                    verdicts_data = json.loads(verdicts_path.read_text())
                    from code2doc.schemas import UIVerdict

                    verdicts = [UIVerdict(**v) for v in verdicts_data]

                    # Split source.md into chapters
                    source_path = Path(self.config.manual.source)
                    if source_path.exists():
                        create_snapshot(session_dir, source_path)
                        chapters = split_source_by_chapters(source_path)

                        # Rewrite chapters
                        patches = await rewrite_chapters_parallel(
                            chapters=chapters,
                            ui_verdicts=verdicts,
                            figure_requests=[],  # TODO: Load from figure requests
                            prd_sections=[],  # TODO: Extract from PRD
                            chapter_summaries=[],  # TODO: Generate summaries
                            figure_numbering={},  # TODO: Extract from build
                            llm_gateway=self.llm_gateway,
                            prompt_assembler=self.prompt_assembler,
                            max_concurrent=self.config.concurrency.chapter_workers,
                        )

                        # Apply patches
                        for patch in patches:
                            apply_patch(source_path, patch)

                    self.session_manager.transition_phase(self.session_id, Phase.BUILD)
                    trace.phase_exit("manual_update")

                    trace.phase_enter("build")
                    # Check CONVENTIONS
                    if source_path.exists():
                        violations = check_conventions(source_path)
                        if violations:
                            print(f"CONVENTIONS violations: {len(violations)}")

                    # Build PDF/HTML
                    build_script = Path(self.config.manual.build_dir) / "build.sh"
                    if build_script.exists():
                        output_dir = session_dir / "output"
                        result = run_build(
                            build_script=build_script,
                            source_path=source_path,
                            output_dir=output_dir,
                            footer_name=self.config.manual.footer_name,
                        )
                        if result["exit_code"] != 0:
                            print(f"Build failed: {result['stderr']}")

                    self.session_manager.transition_phase(self.session_id, Phase.QA)
                    trace.phase_exit("build")

                    trace.phase_enter("qa")
                    # Render QA
                    render_dir = session_dir / "render"
                    if render_dir.exists():
                        rendered_pages = list(render_dir.glob("*.png"))
                        await run_render_qa(
                            rendered_pages=rendered_pages,
                            figure_numbering={},  # TODO: Extract
                            llm_gateway=self.llm_gateway,
                            prompt_assembler=self.prompt_assembler,
                        )

                        # Regulatory QA
                        reg_checklist_path = Path(self.config.quality.regulatory_checklist)
                        if reg_checklist_path.exists() and source_path.exists():
                            await run_regulatory_qa(
                                reg_checklist_path=reg_checklist_path,
                                manual_content=source_path.read_text(),
                                llm_gateway=self.llm_gateway,
                                prompt_assembler=self.prompt_assembler,
                            )

                    self.session_manager.transition_phase(self.session_id, Phase.PAUSED_GATE)
                    trace.phase_exit("qa")

                # GATE2
                if "gate2" not in skip_phases and has_ui_changes:
                    trace.phase_enter("gate_release")

                    # Prepare GATE2 materials
                    materials = prepare_gate2_materials(
                        qa_report={},  # TODO: Load from QA results
                        compliance_report={},  # TODO: Load from regulatory QA
                        pdf_preview_pages=[],  # TODO: List rendered pages
                        manifest_draft={},  # TODO: Generate manifest
                        figure_requests_status={},  # TODO: Load from figure requests
                    )

                    self.gate_manager.create_gate("GATE2", materials)

                    if self.config.gates.tty_prompt == "auto" and sys.stdin.isatty():
                        gate_data = self.gate_manager.get_gate("GATE2")
                        from code2doc.gate_manager import render_gate_summary

                        summary = render_gate_summary(gate_data)
                        approved, note = self.gate_manager.prompt_tty("GATE2", summary)
                    else:
                        self.gate_manager.approve_gate("GATE2", "Auto-approved")

                    self.session_manager.transition_phase(self.session_id, Phase.ARCHIVE)
                    trace.phase_exit("gate_release")

                # S12: Archive
                if "archive" not in skip_phases:
                    trace.phase_enter("archive")

                    archive_dir = Path(self.config.archive.dir)
                    source_files = []

                    # Collect files to archive
                    prd_path = Path(self.config.prd)
                    if prd_path.exists():
                        source_files.append(prd_path)

                    source_path = Path(self.config.manual.source)
                    if source_path.exists():
                        source_files.append(source_path)

                    output_dir = session_dir / "output"
                    if output_dir.exists():
                        pdf_path = output_dir / "manual.pdf"
                        if pdf_path.exists():
                            source_files.append(pdf_path)
                        html_dir = output_dir / "html"
                        if html_dir.exists():
                            source_files.extend(html_dir.rglob("*"))

                    if source_files:
                        manifest = create_archive(
                            archive_dir=archive_dir,
                            product_version="V2.1.18.0",  # TODO: Extract from baseline
                            manual_revision="r1",  # TODO: Calculate
                            source_files=source_files,
                            retention_years=self.config.archive.retention_years,
                            languages=self.config.languages.manual,
                        )
                        state.artifacts["archive"] = str(
                            archive_dir / f"{manifest.product_version}-{manifest.manual_revision}"
                        )

                    self.session_manager.transition_phase(self.session_id, Phase.REPORT)
                    trace.phase_exit("archive")

                # S13: Report
                if "report" not in skip_phases:
                    trace.phase_enter("report")

                    reports_dir = session_dir / "reports"
                    reports_dir.mkdir(exist_ok=True)

                    # Generate reports
                    if "sync_report" in state.artifacts:
                        sync_report = SyncReport.model_validate_json(
                            Path(state.artifacts["sync_report"]).read_text()
                        )
                        self.report_renderer.render_sync_report(
                            sync_report,
                            reports_dir / "sync.md",
                        )

                    # Terminal summary
                    summary = self.report_renderer.render_terminal_summary(
                        session_id=self.session_id,
                        phase=state.phase.value,
                        duration_s=0,  # TODO: Calculate
                        token_usage=self.llm_gateway.get_token_usage().model_dump(),
                        gate_status=state.gates.get("GATE1", {}).status.value
                        if state.gates.get("GATE1")
                        else "N/A",
                        critical_count=0,  # TODO: Extract from QA
                        todo_count=0,  # TODO: Extract from figure requests
                        archive_version=Path(state.artifacts["archive"]).name
                        if "archive" in state.artifacts
                        else None,
                    )
                    print("\n" + summary)

                    self.session_manager.transition_phase(self.session_id, Phase.DONE)
                    trace.phase_exit("report")

            except Exception:
                trace.phase_exit("pipeline", status="failed")
                self.session_manager.transition_phase(self.session_id, Phase.FAILED)
                raise

        await self.llm_gateway.close()

    def status(self) -> dict[str, Any]:
        """Get current session status."""
        state = self.session_manager.load_session(self.session_id)
        return {
            "session_id": self.session_id,
            "phase": state.phase.value,
            "iteration": state.iteration,
            "gates": {k: v.status.value for k, v in state.gates.items()},
        }

    def resume(self):
        """Resume from last phase."""
        state = self.session_manager.load_session(self.session_id)
        # TODO: Implement resume logic based on state.phase
        print(f"Resuming from phase: {state.phase.value}")
