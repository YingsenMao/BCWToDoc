import pytest

from code2doc.config import LLMConfig, LLMModelsConfig
from code2doc.llm_gateway import LLMGateway
from code2doc.prd_editor import (
    create_snapshot,
    edit_section_with_anchor,
    fact_self_check,
    list_snapshots,
    rollback_file,
    update_version_header,
)
from code2doc.prompt_assembler import PromptAssembler
from code2doc.schemas import FeatureCluster


@pytest.fixture
def llm_config():
    return LLMConfig(
        base_url="http://localhost:8000",
        api_key_env="TEST_LLM_KEY",
        models=LLMModelsConfig(strong="qwen-max", weak="qwen-plus"),
        max_tokens_per_run=10000,
        timeout_s=30,
        retries=2,
    )


@pytest.fixture
def prompts_dir(tmp_path):
    prompts = tmp_path / "prompts"
    prompts.mkdir()
    (prompts / "sync_playbook.md").write_text("# Sync Playbook\n\nTest content.")
    return prompts


@pytest.fixture
def sample_prd(tmp_path):
    prd = tmp_path / "PRD.md"
    prd.write_text("""# 产品需求文档 版本：1.0

基线日期：2026-11-23

## 1. 概述

系统概述内容。

## 2. 患者管理

### 2.1 患者列表

患者列表功能描述。

## 3. 设备管理

设备管理功能描述。
""")
    return prd


@pytest.mark.asyncio
async def test_fact_self_check(llm_config, prompts_dir, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)
    assembler = PromptAssembler(prompts_dir)

    cluster = FeatureCluster(id="feat_patient", title="feat(patient)", repo="backend")
    research_result = {
        "apis": ["/patient/list"],
        "models": ["Patient"],
        "rules": ["Patient must have ID"],
        "components": ["PatientController"],
        "pending": [],
    }

    mock_result = {
        "verified": [
            {
                "fact": "Patient API exists",
                "citation": "PatientController.java:15",
                "confidence": "verified",
            }
        ],
        "uncertain": [],
        "failed": [],
    }

    async def mock_chat_json(*args, **kwargs):
        return mock_result

    gateway.chat_json = mock_chat_json

    result = await fact_self_check(
        cluster=cluster,
        research_result=research_result,
        repo_path=tmp_path,
        llm_gateway=gateway,
        prompt_assembler=assembler,
    )

    assert len(result["verified"]) > 0
    assert result["verified"][0]["confidence"] == "verified"

    await gateway.close()


def test_create_snapshot(tmp_path):
    session_dir = tmp_path / "session"
    session_dir.mkdir()

    test_file = tmp_path / "test.md"
    test_file.write_text("Original content")

    snapshot_path = create_snapshot(session_dir, test_file)

    assert snapshot_path.exists()
    assert snapshot_path.read_text() == "Original content"


def test_list_snapshots(tmp_path):
    import time

    session_dir = tmp_path / "session"
    session_dir.mkdir()

    test_file = tmp_path / "test.md"
    test_file.write_text("Content 1")
    create_snapshot(session_dir, test_file)

    time.sleep(1)  # Ensure different timestamp

    test_file.write_text("Content 2")
    create_snapshot(session_dir, test_file)

    snapshots = list_snapshots(session_dir)
    assert len(snapshots) == 2


def test_rollback_file(tmp_path):
    session_dir = tmp_path / "session"
    session_dir.mkdir()

    test_file = tmp_path / "test.md"
    test_file.write_text("Original content")
    create_snapshot(session_dir, test_file)

    test_file.write_text("Modified content")

    success = rollback_file(session_dir, test_file, snapshot_index=0)

    assert success is True
    assert test_file.read_text() == "Original content"


def test_update_version_header(sample_prd):
    update_version_header(sample_prd, "1.1", "2026-12-09")

    content = sample_prd.read_text()
    assert "版本：1.1" in content
    assert "基线日期：2026-12-09" in content


def test_edit_section_with_anchor_valid(sample_prd):
    success = edit_section_with_anchor(
        sample_prd,
        "患者列表功能描述。",
        "更新后的患者列表功能描述。",
    )

    assert success is True
    content = sample_prd.read_text()
    assert "更新后的患者列表功能描述。" in content


def test_edit_section_with_anchor_not_unique(tmp_path):
    prd = tmp_path / "PRD.md"
    prd.write_text("""
## 章节1

重复内容。

## 章节2

重复内容。
""")

    success = edit_section_with_anchor(prd, "重复内容。", "新内容")

    assert success is False
