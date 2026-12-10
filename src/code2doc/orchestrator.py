from __future__ import annotations

from pathlib import Path
from typing import Any

from code2doc.config import Settings
from code2doc.gate_manager import GateManager
from code2doc.git_recon import cluster_commits, detect_baseline, list_commits
from code2doc.llm_gateway import LLMGateway
from code2doc.prompt_assembler import PromptAssembler
from code2doc.report import ReportRenderer
from code2doc.schemas import Phase, SyncReport
from code2doc.session import SessionManager
from code2doc.trace import TraceWriter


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

                    SyncReport(
                        baseline=baseline,
                        commit_counts={
                            "backend": len(backend_commits),
                            "web": len(web_commits),
                            "admin": len(admin_commits),
                        },
                        clusters=clusters,
                    )
                    sync_report_path = (
                        self.session_manager.sessions_dir / self.session_id / "sync_report.json"
                    )
                    state.artifacts["sync_report"] = str(sync_report_path)
                    self.session_manager.transition_phase(self.session_id, Phase.CLUSTER)
                    trace.phase_exit("baseline")

                # S3-S6: Research and PRD update
                if "research" not in skip_phases:
                    trace.phase_enter("research")
                    # Research workers would be called here
                    self.session_manager.transition_phase(self.session_id, Phase.PRD_UPDATE)
                    trace.phase_exit("research")

                # GATE1
                if "gate1" not in skip_phases:
                    trace.phase_enter("gate_prd")
                    self.session_manager.transition_phase(self.session_id, Phase.PAUSED_GATE)
                    # In real implementation, this would wait for human approval
                    # For now, auto-approve for testing
                    self.gate_manager.approve_gate("GATE1", "Auto-approved for testing")
                    self.session_manager.transition_phase(self.session_id, Phase.UI_JUDGE)
                    trace.phase_exit("gate_prd")

                # S7: UI judgment
                if "ui_judge" not in skip_phases:
                    trace.phase_enter("ui_judge")
                    # UI classifier would be called here
                    self.session_manager.transition_phase(self.session_id, Phase.FIGURES_PLAN)
                    trace.phase_exit("ui_judge")

                # S8-S11: Manual chain
                if "manual" not in skip_phases:
                    trace.phase_enter("manual_update")
                    # Manual author would be called here
                    self.session_manager.transition_phase(self.session_id, Phase.BUILD)
                    trace.phase_exit("manual_update")

                    trace.phase_enter("build")
                    # Build would be called here
                    self.session_manager.transition_phase(self.session_id, Phase.QA)
                    trace.phase_exit("build")

                    trace.phase_enter("qa")
                    # QA would be called here
                    self.session_manager.transition_phase(self.session_id, Phase.PAUSED_GATE)
                    trace.phase_exit("qa")

                # GATE2
                if "gate2" not in skip_phases:
                    trace.phase_enter("gate_release")
                    # In real implementation, this would wait for human approval
                    self.gate_manager.approve_gate("GATE2", "Auto-approved for testing")
                    self.session_manager.transition_phase(self.session_id, Phase.ARCHIVE)
                    trace.phase_exit("gate_release")

                # S12: Archive
                if "archive" not in skip_phases:
                    trace.phase_enter("archive")
                    # Archive would be called here
                    self.session_manager.transition_phase(self.session_id, Phase.REPORT)
                    trace.phase_exit("archive")

                # S13: Report
                if "report" not in skip_phases:
                    trace.phase_enter("report")
                    # Report would be generated here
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
        self.session_manager.load_session(self.session_id)
        # Resume logic would continue from state.phase
        pass
