import pytest

from code2doc.config import Settings
from code2doc.orchestrator import Orchestrator


@pytest.fixture
def test_config(tmp_path):
    # Create minimal config
    config_path = tmp_path / "config.yaml"
    config_path.write_text("""
repos:
  backend: ./backend
  web: ./web
  admin: ./admin
prd: ./PRD.md
manual:
  source: ./manual/source.md
  img: ./manual/img
  build_dir: ./manual/manual_build
  footer_name: Test Manual
archive:
  dir: ./archive
  retention_years: 15
llm:
  base_url: http://localhost:8000
  api_key_env: TEST_LLM_KEY
  models:
    strong: qwen-max
    weak: qwen-plus
  max_tokens_per_run: 10000
  timeout_s: 30
  retries: 2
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
  i18n_terms: ./knowledge/i18n-terms.json
concurrency:
  research_workers: 2
  chapter_workers: 4
  ui_judge_workers: 8
observability:
  trace: true
  sessions_dir: ./sessions
""")
    return Settings.load(config_path)


@pytest.fixture
def orchestrator(test_config, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")
    monkeypatch.chdir(tmp_path)

    # Create necessary directories
    (tmp_path / "sessions").mkdir()
    (tmp_path / "prompts").mkdir()
    (tmp_path / "prompts" / "sync_playbook.md").write_text("# Sync Playbook")
    (tmp_path / "prompts" / "conventions.md").write_text("# Conventions")
    (tmp_path / "prompts" / "qa_checklist.md").write_text("# QA Checklist")
    (tmp_path / "prompts" / "filter_rules.md").write_text("# Filter Rules")

    return Orchestrator(test_config, "test-session-001")


def test_orchestrator_init(orchestrator):
    assert orchestrator.session_id == "test-session-001"
    assert orchestrator.config is not None
    assert orchestrator.session_manager is not None
    assert orchestrator.gate_manager is not None


def test_orchestrator_status(orchestrator):
    # Create session first
    orchestrator.session_manager.create_session(orchestrator.session_id)

    status = orchestrator.status()
    assert status["session_id"] == "test-session-001"
    assert status["phase"] == "baseline"
    assert status["iteration"] == 0
    assert status["gates"] == {}


@pytest.mark.asyncio
async def test_orchestrator_run_skip_all(orchestrator):
    # Run with all phases skipped
    skip_list = [
        "baseline",
        "research",
        "gate1",
        "ui_judge",
        "manual",
        "gate2",
        "archive",
        "report",
    ]
    await orchestrator.run(skip_phases=skip_list)

    status = orchestrator.status()
    # Should still be in baseline since we skipped everything
    assert status["phase"] == "baseline"


def test_orchestrator_resume(orchestrator):
    # Create session
    orchestrator.session_manager.create_session(orchestrator.session_id)

    # Resume should not raise
    orchestrator.resume()
