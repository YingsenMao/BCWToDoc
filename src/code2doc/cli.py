import argparse
import shutil
import stat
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


def main():
    parser = argparse.ArgumentParser(prog="code2doc", description="Code to document pipeline")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command")

    init_parser = subparsers.add_parser("init", help="Initialize workspace")
    init_parser.add_argument("--workspace", default=".", help="Workspace directory (default: .)")

    args = parser.parse_args()

    if args.command == "init":
        cmd_init(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
