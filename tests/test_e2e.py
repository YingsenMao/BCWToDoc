"""End-to-end test with fixture workspace."""

import json
import shutil
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from code2doc.config import Settings
from code2doc.orchestrator import Orchestrator


@pytest.fixture
def fixture_workspace(tmp_path):
    """Create a complete fixture workspace with fake repos and documents."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    # Create fake backend repo
    backend = workspace / "yuwell-breathcare-management"
    backend.mkdir()
    (backend / ".git").mkdir()
    (backend / ".sql" / "sql_migrate" / "V2.1.17").mkdir(parents=True)

    # Create fake web repo
    web = workspace / "yuwell-breathcare-management-web"
    web.mkdir()
    (web / ".git").mkdir()
    (web / "package.json").write_text('{"version": "2.1.18.0"}')
    (web / "src" / "lang").mkdir(parents=True)
    (web / "src" / "lang" / "zh-CN.json").write_text('{"patient.list": "患者列表"}')
    (web / "src" / "lang" / "en-US.json").write_text('{"patient.list": "Patient List"}')

    # Create fake admin repo
    admin = workspace / "yuwell-breathcare-management-admin"
    admin.mkdir()
    (admin / ".git").mkdir()

    # Initialize git repos with commits
    import subprocess

    for repo in [backend, web, admin]:
        subprocess.run(["git", "init", "-b", "main"], cwd=repo, capture_output=True, check=True)
        subprocess.run(
            ["git", "config", "user.email", "test@test.com"],
            cwd=repo,
            capture_output=True,
            check=True,
        )
        subprocess.run(
            ["git", "config", "user.name", "Test"], cwd=repo, capture_output=True, check=True
        )
        # Create a dummy file to commit
        (repo / "README.md").write_text("# Test Repo")
        subprocess.run(["git", "add", "."], cwd=repo, capture_output=True, check=True)
        subprocess.run(
            ["git", "commit", "-m", "feat: initial commit"],
            cwd=repo,
            capture_output=True,
            check=True,
        )

    # Create PRD.md
    prd = workspace / "PRD.md"
    prd.write_text("""# 产品需求文档 版本：1.5

基线日期：2026-11-23

## 目录

- [1. 概述](#1-概述)
- [2. 患者管理](#2-患者管理)

## 1. 概述

系统概述。

## 2. 患者管理

### 2.1 患者列表

患者列表功能。
""")

    # Create manual/source.md
    manual_dir = workspace / "manual"
    manual_dir.mkdir()
    source = manual_dir / "source.md"
    source.write_text("""# 使用说明书

<div id="toc-placeholder"></div>

## 1. 简介

系统简介。

## 2. 患者管理

### 2.1 患者列表

患者列表使用说明。
""")

    # Create config.yaml
    config = workspace / "config.yaml"
    config.write_text(f"""repos:
  backend: {backend}
  web: {web}
  admin: {admin}
prd: {prd}
manual:
  source: {source}
  img: {manual_dir / "img"}
  build_dir: {manual_dir / "manual_build"}
  footer_name: Test Manual
archive:
  dir: {workspace / "archive"}
  retention_years: 15
llm:
  base_url: http://localhost:8000
  api_key_env: TEST_LLM_KEY
  models:
    strong: qwen-max
    weak: qwen-plus
  max_tokens_per_run: 100000
  timeout_s: 30
  retries: 2
gates:
  prd_confirm: true
  manual_release: true
  max_rewrite_rounds: 3
  tty_prompt: non_tty
figures:
  lib_dir: {manual_dir / "img"}
  registry: {workspace / "figures" / "index.json"}
  inbox: {workspace / "figures" / "inbox"}
  min_dpi: 150
  waive_policy: gate_recorded
languages:
  prd: zh-CN
  manual: [zh-CN]
quality:
  regulatory_checklist: {workspace / "knowledge" / "reg-checklist.md"}
  i18n_terms: {web / "src" / "lang"}
concurrency:
  research_workers: 2
  chapter_workers: 4
  ui_judge_workers: 8
observability:
  trace: true
  sessions_dir: {workspace / "sessions"}
""")

    # Create prompts
    prompts_dir = workspace / "prompts"
    prompts_dir.mkdir()
    (prompts_dir / "sync_playbook.md").write_text("# Sync Playbook\n\nTest.")
    (prompts_dir / "conventions.md").write_text("# Conventions\n\nTest.")
    (prompts_dir / "qa_checklist.md").write_text("# QA Checklist\n\nTest.")
    (prompts_dir / "filter_rules.md").write_text("# Filter Rules\n\nTest.")

    # Create knowledge
    knowledge_dir = workspace / "knowledge"
    knowledge_dir.mkdir()
    (knowledge_dir / "reg-checklist.md").write_text("# Regulatory Checklist\n\nTest.")

    # Create directories
    (workspace / "figures" / "inbox").mkdir(parents=True)
    (workspace / "sessions").mkdir()
    (workspace / "archive").mkdir()
    (workspace / "reports").mkdir()

    return workspace


@pytest.mark.asyncio
async def test_e2e_pipeline(fixture_workspace, monkeypatch):
    """End-to-end test: run full pipeline with fixture workspace."""
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")
    monkeypatch.chdir(fixture_workspace)

    # Mock LLM calls
    with patch("code2doc.llm_gateway.LLMGateway.chat_json") as mock_chat:
        mock_chat.return_value = {
            "cluster_id": "test",
            "apis": [],
            "models": [],
            "rules": [],
            "components": [],
            "pending": [],
            "is_ui_change": False,
            "confidence": 0.9,
            "evidence": [],
            "affected_manual_sections": [],
            "figure_evidence": [],
        }

        # Load config and create orchestrator
        config = Settings.load(fixture_workspace / "config.yaml")
        orchestrator = Orchestrator(config, "test-e2e-session")

        # Run pipeline
        await orchestrator.run(baseline_date=None, skip_phases=[])

        # Verify session completed
        status = orchestrator.status()
        assert status["phase"] == "done"

        # Verify artifacts were created
        session_dir = fixture_workspace / "sessions" / "test-e2e-session"
        assert (session_dir / "sync_report.json").exists()
        assert (session_dir / "trace.jsonl").exists()

        # Verify PRD was updated
        prd_content = (fixture_workspace / "PRD.md").read_text()
        assert "版本：1.6" in prd_content  # Version should be updated

        print("✓ E2E pipeline completed successfully")


@pytest.mark.asyncio
async def test_e2e_with_rollback(fixture_workspace, monkeypatch):
    """Test rollback functionality after pipeline failure."""
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")
    monkeypatch.chdir(fixture_workspace)

    from code2doc.prd_editor import list_snapshots, rollback_file

    # Create a session and make some changes
    session_dir = fixture_workspace / "sessions" / "rollback-test"
    session_dir.mkdir(parents=True)

    prd_path = fixture_workspace / "PRD.md"
    original_content = prd_path.read_text()

    # Create snapshot
    from code2doc.prd_editor import create_snapshot

    snapshot_path = create_snapshot(session_dir, prd_path)
    assert snapshot_path.exists()

    # Modify PRD
    prd_path.write_text("# Modified PRD\n\nNew content.")
    assert prd_path.read_text() != original_content

    # Rollback
    success = rollback_file(session_dir, prd_path, 0)
    assert success is True
    assert prd_path.read_text() == original_content

    print("✓ Rollback test passed")


def test_e2e_gate_management(fixture_workspace, monkeypatch):
    """Test gate management in E2E scenario."""
    monkeypatch.chdir(fixture_workspace)

    from code2doc.gate_manager import GateManager
    from code2doc.session import SessionManager

    session_manager = SessionManager(fixture_workspace / "sessions")
    session_id = "gate-test-session"
    session_manager.create_session(session_id)

    gate_manager = GateManager(fixture_workspace / "sessions" / session_id)

    # Create gate
    materials = {"test": "data"}
    gate_manager.create_gate("GATE1", materials)

    # List gates
    gates = gate_manager.list_gates()
    assert len(gates) == 1
    assert gates[0]["gate_id"] == "GATE1"
    assert gates[0]["status"] == "pending"

    # Approve gate
    gate_manager.approve_gate("GATE1", "Looks good")

    # Verify approval
    gate_data = gate_manager.get_gate("GATE1")
    assert gate_data["status"] == "approved"
    assert gate_data["note"] == "Looks good"

    print("✓ Gate management test passed")
