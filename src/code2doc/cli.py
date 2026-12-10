import argparse
import asyncio
import shutil
import stat
import sys
from datetime import datetime
from pathlib import Path

from code2doc import __version__

CONFIG_TEMPLATE = """repos:
  backend: ./yuwell-breathcare-management
  web: ./yuwell-breathcare-management-web
  admin: ./yuwell-breathcare-management-admin
prd: ./PRD.md
manual:
  source: ./manual/source.md
  img: ./manual/img
  build_dir: ./manual/manual_build
  footer_name: BreathCare WEB 使用说明书
archive:
  dir: ./archive
  retention_years: 15
llm:
  base_url: https://dashscope.aliyuncs.com/compatible-mode/v1
  api_key_env: CODE2DOC_LLM_KEY
  models:
    strong: qwen-max
    weak: qwen-plus
  max_tokens_per_run: 4000000
  timeout_s: 120
  retries: 3
gates:
  prd_confirm: true
  manual_release: true
  max_rewrite_rounds: 3
  tty_prompt: auto
figures:
  lib_dir: ./manual/img
  registry: ./figures/index.json
  inbox: ./figures/inbox
  min_dpi: 150
  waive_policy: gate_recorded
languages:
  prd: zh-CN
  manual: [zh-CN]
quality:
  regulatory_checklist: ./knowledge/reg-checklist.md
  i18n_terms: ./yuwell-breathcare-management-web/src/lang
concurrency:
  research_workers: 2
  chapter_workers: 4
  ui_judge_workers: 8
observability:
  trace: true
  sessions_dir: ./sessions
"""

DIRECTORIES = [
    "manual/img",
    "figures/inbox",
    "sessions",
    "archive",
    "reports",
    "knowledge",
]


def cmd_init(args):
    workspace = Path(args.workspace).resolve()
    workspace.mkdir(parents=True, exist_ok=True)

    config_path = workspace / "config.yaml"
    if not config_path.exists():
        config_path.write_text(CONFIG_TEMPLATE)
        print(f"Created {config_path}")
    else:
        print(f"Skipped {config_path} (already exists)")

    for d in DIRECTORIES:
        dir_path = workspace / d
        dir_path.mkdir(parents=True, exist_ok=True)
        print(f"Created {dir_path}")

    assets_src = Path(__file__).parent.parent.parent.parent / "manual-pdf-builder" / "assets"
    if not assets_src.exists():
        assets_src = workspace.parent / "manual-pdf-builder" / "assets"

    if assets_src.exists():
        build_dir = workspace / "manual" / "manual_build"
        build_dir.mkdir(parents=True, exist_ok=True)
        for item in assets_src.iterdir():
            dst = build_dir / item.name
            if item.is_file():
                shutil.copy2(item, dst)
                if item.name == "build.sh":
                    dst.chmod(dst.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
                print(f"Copied {dst}")
    else:
        print(f"Warning: manual-pdf-builder assets not found at {assets_src}")

    print(f"\nInitialized code2doc workspace at {workspace}")


def cmd_run(args):
    from code2doc.config import Settings
    from code2doc.orchestrator import Orchestrator

    config = Settings.load(Path("config.yaml"))
    session_id = args.session or f"sess-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    orchestrator = Orchestrator(config, session_id)

    skip_phases = []
    if args.skip:
        skip_phases = [s.strip() for s in args.skip.split(",")]

    print(f"Starting session: {session_id}")
    print(f"Baseline: {args.baseline or 'auto'}")
    if skip_phases:
        print(f"Skipping phases: {', '.join(skip_phases)}")

    try:
        asyncio.run(orchestrator.run(baseline_date=args.baseline, skip_phases=skip_phases))
        print(f"\nSession completed: {session_id}")
        status = orchestrator.status()
        print(f"Final phase: {status['phase']}")
    except Exception as e:
        print(f"\nError: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_status(args):
    from code2doc.config import Settings
    from code2doc.session import SessionManager

    config = Settings.load(Path("config.yaml"))
    session_manager = SessionManager(Path(config.observability.sessions_dir))

    if args.session:
        try:
            state = session_manager.load_session(args.session)
            print(f"Session: {args.session}")
            print(f"Phase: {state.phase.value}")
            print(f"Iteration: {state.iteration}")
            print(f"Created: {state.created_at}")
            print(f"Updated: {state.updated_at}")
            if state.gates:
                print("\nGates:")
                for gate_id, gate in state.gates.items():
                    print(f"  {gate_id}: {gate.status.value}")
                    if gate.note:
                        print(f"    Note: {gate.note}")
            if state.artifacts:
                print("\nArtifacts:")
                for key, path in state.artifacts.items():
                    print(f"  {key}: {path}")
        except FileNotFoundError:
            print(f"Session not found: {args.session}", file=sys.stderr)
            sys.exit(1)
    else:
        sessions = session_manager.list_sessions()
        if not sessions:
            print("No sessions found.")
        else:
            print("Active sessions:")
            for sid in sessions:
                state = session_manager.load_session(sid)
                print(f"  {sid}: {state.phase.value} (updated: {state.updated_at})")


def cmd_gate(args):
    from code2doc.config import Settings
    from code2doc.gate_manager import GateManager
    from code2doc.session import SessionManager

    config = Settings.load(Path("config.yaml"))
    session_manager = SessionManager(Path(config.observability.sessions_dir))

    if args.gate_command == "list":
        sessions = session_manager.list_sessions()
        for sid in sessions:
            gate_manager = GateManager(session_manager.sessions_dir / sid)
            gates = gate_manager.list_gates()
            if gates:
                print(f"\nSession: {sid}")
                for gate in gates:
                    status_icon = (
                        "✓"
                        if gate["status"] == "approved"
                        else "✗"
                        if gate["status"] == "rejected"
                        else "○"
                    )
                    print(f"  {status_icon} {gate['gate_id']}: {gate['status']}")
                    if gate.get("note"):
                        print(f"    Note: {gate['note']}")

    elif args.gate_command == "approve":
        if not args.session:
            print("Error: --session required", file=sys.stderr)
            sys.exit(1)
        gate_manager = GateManager(session_manager.sessions_dir / args.session)
        if gate_manager.approve_gate(args.gate_id, args.note or ""):
            print(f"Gate {args.gate_id} approved")
        else:
            print(f"Gate {args.gate_id} not found", file=sys.stderr)
            sys.exit(1)

    elif args.gate_command == "reject":
        if not args.session:
            print("Error: --session required", file=sys.stderr)
            sys.exit(1)
        if not args.note:
            print("Error: --note required for rejection", file=sys.stderr)
            sys.exit(1)
        gate_manager = GateManager(session_manager.sessions_dir / args.session)
        if gate_manager.reject_gate(args.gate_id, args.note):
            print(f"Gate {args.gate_id} rejected")
        else:
            print(f"Gate {args.gate_id} not found", file=sys.stderr)
            sys.exit(1)


def cmd_figures(args):
    from code2doc.config import Settings
    from code2doc.figures import FigureRegistryManager

    config = Settings.load(Path("config.yaml"))
    registry_manager = FigureRegistryManager(
        Path(config.figures.registry),
        Path(config.figures.lib_dir),
        Path(config.figures.inbox),
    )

    if args.figures_command == "requests":
        requests_path = Path("reports/figure-requests.md")
        if requests_path.exists():
            print(requests_path.read_text())
        else:
            print("No figure requests found. Run pipeline first.")

    elif args.figures_command == "list":
        entries = registry_manager.list_figures(status=args.status)
        if not entries:
            print("No figures in registry.")
        else:
            for entry in entries:
                print(f"{entry.fig_id}: {entry.status} ({entry.ui_lang}) - {entry.caption}")

    elif args.figures_command == "show":
        entry = registry_manager.show_figure(args.fig_id)
        if entry:
            print(f"Figure ID: {entry.fig_id}")
            print(f"Path: {entry.path}")
            print(f"SHA256: {entry.sha256}")
            print(f"Caption: {entry.caption}")
            print(f"Language: {entry.ui_lang}")
            print(f"Route: {entry.route}")
            print(f"Status: {entry.status}")
            print(f"Captured: {entry.captured_at}")
            print(f"Used by: {', '.join(entry.used_by) if entry.used_by else 'None'}")
        else:
            print(f"Figure not found: {args.fig_id}", file=sys.stderr)
            sys.exit(1)

    elif args.figures_command == "ingest":
        inbox_file = Path(args.inbox_file)
        if not inbox_file.exists():
            print(f"File not found: {inbox_file}", file=sys.stderr)
            sys.exit(1)

        success, msg, entry = registry_manager.ingest(
            inbox_file=inbox_file,
            fig_id=args.fig_id,
            lang=args.lang,
            route=args.route,
            width_in=args.width_in or 4.0,
            min_dpi=config.figures.min_dpi,
        )

        if success:
            print(f"✓ {msg}")
            print(f"  Figure ID: {entry.fig_id}")
            print(f"  Path: {entry.path}")
        else:
            print(f"✗ {msg}", file=sys.stderr)
            sys.exit(1)

    elif args.figures_command == "waive":
        print(f"Waiving request: {args.request_id}")
        print(f"Note: {args.note}")
        # TODO: Implement waive tracking in FigureRequest


def cmd_resume(args):
    from code2doc.config import Settings
    from code2doc.orchestrator import Orchestrator

    config = Settings.load(Path("config.yaml"))
    orchestrator = Orchestrator(config, args.session)

    print(f"Resuming session: {args.session}")
    try:
        orchestrator.resume()
        print("Session resumed")
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_archive(args):
    from code2doc.archive import list_archives, publish_archive, verify_archive
    from code2doc.config import Settings

    config = Settings.load(Path("config.yaml"))
    archive_dir = Path(config.archive.dir)

    if args.archive_command == "list":
        archives = list_archives(archive_dir)
        if not archives:
            print("No archives found.")
        else:
            for archive in archives:
                print(
                    f"{archive['product_version']}-{archive['manual_revision']}: "
                    f"{archive['published_at']} ({archive['files_count']} files)"
                )

    elif args.archive_command == "verify":
        valid, errors = verify_archive(archive_dir, args.version)
        if valid:
            print(f"✓ Archive {args.version} is valid")
        else:
            print(f"✗ Archive {args.version} has errors:", file=sys.stderr)
            for error in errors:
                print(f"  - {error}", file=sys.stderr)
            sys.exit(1)

    elif args.archive_command == "publish":
        try:
            publish_archive(archive_dir, args.version, args.url)
            print(f"✓ Published {args.version} to {args.url}")
        except FileNotFoundError as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)


def cmd_report(args):
    from code2doc.config import Settings
    from code2doc.report import ReportRenderer
    from code2doc.session import SessionManager

    config = Settings.load(Path("config.yaml"))
    session_manager = SessionManager(Path(config.observability.sessions_dir))
    renderer = ReportRenderer()

    try:
        state = session_manager.load_session(args.session)
        reports_dir = session_manager.sessions_dir / args.session / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)

        # Generate terminal summary
        summary = renderer.render_terminal_summary(
            session_id=args.session,
            phase=state.phase.value,
            duration_s=0,  # TODO: Calculate actual duration
            token_usage={},  # TODO: Get from trace
            gate_status=state.gates.get("GATE1", {}).status.value
            if state.gates.get("GATE1")
            else "N/A",
            critical_count=0,  # TODO: Get from QA report
            todo_count=0,  # TODO: Get from figure requests
            archive_version=None,  # TODO: Get from artifacts
        )
        print(summary)

    except FileNotFoundError:
        print(f"Session not found: {args.session}", file=sys.stderr)
        sys.exit(1)


def cmd_rollback(args):
    from code2doc.config import Settings
    from code2doc.prd_editor import list_snapshots, rollback_file
    from code2doc.session import SessionManager

    config = Settings.load(Path("config.yaml"))
    session_manager = SessionManager(Path(config.observability.sessions_dir))

    session_dir = session_manager.sessions_dir / args.session
    snapshots = list_snapshots(session_dir)

    if not snapshots:
        print(f"No snapshots found for session: {args.session}")
        return

    print(f"Available snapshots for {args.session}:")
    for i, snap in enumerate(snapshots):
        print(f"  [{i}] {snap.name}")

    if args.index is not None:
        if args.index < 0 or args.index >= len(snapshots):
            print(f"Invalid index: {args.index}", file=sys.stderr)
            sys.exit(1)

        if args.file == "prd":
            file_path = Path(config.prd)
        elif args.file == "manual":
            file_path = Path(config.manual.source)
        else:
            print(f"Unknown file: {args.file}", file=sys.stderr)
            sys.exit(1)

        if rollback_file(session_dir, file_path, args.index):
            print(f"✓ Rolled back {args.file} to snapshot [{args.index}]")
        else:
            print("✗ Rollback failed", file=sys.stderr)
            sys.exit(1)
    else:
        print("\nUse --index N --file prd|manual to rollback")


def main():
    parser = argparse.ArgumentParser(
        prog="code2doc",
        description="Code to document pipeline - sync PRD and manuals from code repositories",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command")

    # init
    init_parser = subparsers.add_parser("init", help="Initialize workspace")
    init_parser.add_argument("--workspace", default=".", help="Workspace directory (default: .)")

    # run
    run_parser = subparsers.add_parser("run", help="Run the full pipeline")
    run_parser.add_argument("--session", help="Session ID (auto-generated if not provided)")
    run_parser.add_argument("--baseline", help="Baseline date or version (default: auto)")
    run_parser.add_argument(
        "--skip", help="Comma-separated phases to skip (e.g., ui,manual,archive)"
    )

    # status
    status_parser = subparsers.add_parser("status", help="Show session status")
    status_parser.add_argument("session", nargs="?", help="Session ID (shows all if not provided)")

    # gate
    gate_parser = subparsers.add_parser("gate", help="Manage human gates")
    gate_parser.add_argument("gate_command", choices=["list", "approve", "reject"])
    gate_parser.add_argument("--session", help="Session ID")
    gate_parser.add_argument("--gate-id", default="GATE1", help="Gate ID (default: GATE1)")
    gate_parser.add_argument("--note", help="Note for approval/rejection")

    # figures
    figures_parser = subparsers.add_parser("figures", help="Manage figure library")
    figures_parser.add_argument(
        "figures_command",
        choices=["requests", "list", "show", "ingest", "waive"],
    )
    figures_parser.add_argument("--fig-id", help="Figure ID")
    figures_parser.add_argument("--status", help="Filter by status (active/stale)")
    figures_parser.add_argument("--inbox-file", help="Path to inbox image file")
    figures_parser.add_argument("--lang", help="Language code (e.g., zh-CN)")
    figures_parser.add_argument("--route", help="Route path")
    figures_parser.add_argument("--width-in", type=float, help="Width in inches")
    figures_parser.add_argument("--request-id", help="Request ID for waive")
    figures_parser.add_argument("--note", help="Note for waive")

    # resume
    resume_parser = subparsers.add_parser("resume", help="Resume a paused session")
    resume_parser.add_argument("session", help="Session ID")

    # archive
    archive_parser = subparsers.add_parser("archive", help="Manage archives")
    archive_parser.add_argument("archive_command", choices=["list", "verify", "publish"])
    archive_parser.add_argument("--version", help="Archive version (e.g., V2.1.18.0-r1)")
    archive_parser.add_argument("--url", help="Publication URL")

    # report
    report_parser = subparsers.add_parser("report", help="Generate session report")
    report_parser.add_argument("session", help="Session ID")

    # rollback
    rollback_parser = subparsers.add_parser("rollback", help="Rollback files to snapshot")
    rollback_parser.add_argument("session", help="Session ID")
    rollback_parser.add_argument("--index", type=int, help="Snapshot index")
    rollback_parser.add_argument("--file", choices=["prd", "manual"], help="File to rollback")

    args = parser.parse_args()

    if args.command == "init":
        cmd_init(args)
    elif args.command == "run":
        cmd_run(args)
    elif args.command == "status":
        cmd_status(args)
    elif args.command == "gate":
        cmd_gate(args)
    elif args.command == "figures":
        cmd_figures(args)
    elif args.command == "resume":
        cmd_resume(args)
    elif args.command == "archive":
        cmd_archive(args)
    elif args.command == "report":
        cmd_report(args)
    elif args.command == "rollback":
        cmd_rollback(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
