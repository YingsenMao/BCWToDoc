import pytest

from code2doc.config import LLMConfig, LLMModelsConfig
from code2doc.llm_gateway import LLMGateway
from code2doc.prompt_assembler import PromptAssembler
from code2doc.schemas import FeatureCluster
from code2doc.ui_classifier import (
    classify_ui_change,
    classify_ui_changes_parallel,
    extract_ui_changes_from_diff,
    is_ui_related_path,
)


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
    (prompts / "filter_rules.md").write_text("# Filter Rules\n\nTest content.")
    return prompts


def test_is_ui_related_path():
    assert is_ui_related_path("src/views/PatientList.vue") is True
    assert is_ui_related_path("src/components/Button.vue") is True
    assert is_ui_related_path("src/lang/zh-CN.json") is True
    assert is_ui_related_path("src/router/index.js") is True
    assert is_ui_related_path("src/styles/main.css") is True
    assert is_ui_related_path("src/api/patient.js") is False
    assert is_ui_related_path("src/store/index.js") is False


def test_extract_ui_changes_from_diff():
    diff = """diff --git a/src/views/PatientList.vue b/src/views/PatientList.vue
index 1234567..abcdefg 100644
--- a/src/views/PatientList.vue
+++ b/src/views/PatientList.vue
diff --git a/src/api/patient.js b/src/api/patient.js
index 1234567..abcdefg 100644
--- a/src/api/patient.js
+++ b/src/api/patient.js
diff --git a/src/lang/zh-CN.json b/src/lang/zh-CN.json
index 1234567..abcdefg 100644
--- a/src/lang/zh-CN.json
+++ b/src/lang/zh-CN.json
"""
    ui_files = extract_ui_changes_from_diff(diff)
    assert len(ui_files) == 2
    assert "src/views/PatientList.vue" in ui_files
    assert "src/lang/zh-CN.json" in ui_files


def test_extract_ui_changes_from_diff_no_ui():
    diff = """diff --git a/src/api/patient.js b/src/api/patient.js
index 1234567..abcdefg 100644
--- a/src/api/patient.js
+++ b/src/api/patient.js
"""
    ui_files = extract_ui_changes_from_diff(diff)
    assert len(ui_files) == 0


@pytest.mark.asyncio
async def test_classify_ui_change_no_ui_files(llm_config, prompts_dir, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)
    assembler = PromptAssembler(prompts_dir)

    cluster = FeatureCluster(id="feat_patient", title="feat(patient)", repo="backend")

    verdict = await classify_ui_change(
        cluster=cluster,
        diff_summary="Added patient API endpoint",
        ui_files=[],
        llm_gateway=gateway,
        prompt_assembler=assembler,
    )

    assert verdict.is_ui_change is False
    assert verdict.confidence == 1.0
    assert verdict.model == "rule-based"

    await gateway.close()


@pytest.mark.asyncio
async def test_classify_ui_change_with_ui_files(llm_config, prompts_dir, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)
    assembler = PromptAssembler(prompts_dir)

    cluster = FeatureCluster(id="feat_patient", title="feat(patient)", repo="frontend")

    mock_result = {
        "is_ui_change": True,
        "confidence": 0.95,
        "evidence": [
            {"file": "src/views/PatientList.vue", "kind": "view", "summary": "Added filter"}
        ],
        "affected_manual_sections": ["3.3"],
        "figure_evidence": [
            {
                "route": "/patient",
                "component": "PatientList",
                "i18n_keys": ["patient.list"],
                "commit": "abc123",
            }
        ],
    }

    async def mock_chat_json(*args, **kwargs):
        return mock_result

    gateway.chat_json = mock_chat_json

    verdict = await classify_ui_change(
        cluster=cluster,
        diff_summary="Modified PatientList.vue",
        ui_files=["src/views/PatientList.vue"],
        llm_gateway=gateway,
        prompt_assembler=assembler,
    )

    assert verdict.is_ui_change is True
    assert verdict.confidence == 0.95
    assert len(verdict.evidence) == 1
    assert len(verdict.figure_evidence) == 1

    await gateway.close()


@pytest.mark.asyncio
async def test_classify_ui_changes_parallel(llm_config, prompts_dir, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)
    assembler = PromptAssembler(prompts_dir)

    clusters = [
        FeatureCluster(id="feat_patient", title="feat(patient)", repo="frontend"),
        FeatureCluster(id="feat_device", title="feat(device)", repo="backend"),
    ]

    diff_summaries = {
        "feat_patient": (
            "diff --git a/src/views/PatientList.vue b/src/views/PatientList.vue\n"
            "index 1234567..abcdefg 100644\n"
            "--- a/src/views/PatientList.vue\n"
            "+++ b/src/views/PatientList.vue"
        ),
        "feat_device": (
            "diff --git a/src/api/device.js b/src/api/device.js\n"
            "index 1234567..abcdefg 100644\n"
            "--- a/src/api/device.js\n"
            "+++ b/src/api/device.js"
        ),
    }

    call_count = 0

    async def mock_chat_json(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return {
            "is_ui_change": call_count == 1,
            "confidence": 0.9,
            "evidence": [],
            "affected_manual_sections": [],
            "figure_evidence": [],
        }

    gateway.chat_json = mock_chat_json

    verdicts = await classify_ui_changes_parallel(
        clusters=clusters,
        diff_summaries=diff_summaries,
        llm_gateway=gateway,
        prompt_assembler=assembler,
        max_concurrent=2,
    )

    assert len(verdicts) == 2
    assert call_count == 1  # Only one cluster had UI files

    await gateway.close()
