import pytest

from code2doc.config import LLMConfig, LLMModelsConfig
from code2doc.llm_gateway import LLMGateway
from code2doc.prompt_assembler import PromptAssembler
from code2doc.research_worker import run_parallel_workers, run_research_worker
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
def sample_cluster():
    return FeatureCluster(
        id="feat_patient",
        title="feat(patient)",
        repo="backend",
    )


@pytest.mark.asyncio
async def test_run_research_worker(llm_config, prompts_dir, sample_cluster, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)
    assembler = PromptAssembler(prompts_dir)

    mock_result = {
        "cluster_id": "feat_patient",
        "apis": ["/patient/list", "/patient/add"],
        "models": ["Patient", "PatientDTO"],
        "rules": ["Patient must have unique ID"],
        "components": ["PatientController", "PatientService"],
        "pending": [],
    }

    async def mock_chat_json(*args, **kwargs):
        return mock_result

    gateway.chat_json = mock_chat_json

    result = await run_research_worker(
        cluster=sample_cluster,
        diff_summary="Added patient list endpoint",
        repo_type="backend",
        llm_gateway=gateway,
        prompt_assembler=assembler,
    )

    assert result["cluster_id"] == "feat_patient"
    assert "/patient/list" in result["apis"]
    assert "Patient" in result["models"]

    await gateway.close()


@pytest.mark.asyncio
async def test_run_research_worker_failure(llm_config, prompts_dir, sample_cluster, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)
    assembler = PromptAssembler(prompts_dir)

    async def mock_chat_json(*args, **kwargs):
        raise Exception("LLM call failed")

    gateway.chat_json = mock_chat_json

    result = await run_research_worker(
        cluster=sample_cluster,
        diff_summary="Added patient list endpoint",
        repo_type="backend",
        llm_gateway=gateway,
        prompt_assembler=assembler,
    )

    assert result["cluster_id"] == "feat_patient"
    assert len(result["pending"]) > 0
    assert "Worker failed" in result["pending"][0]

    await gateway.close()


@pytest.mark.asyncio
async def test_run_parallel_workers(llm_config, prompts_dir, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)
    assembler = PromptAssembler(prompts_dir)

    clusters = [
        FeatureCluster(id="feat_patient", title="feat(patient)", repo="backend"),
        FeatureCluster(id="feat_device", title="feat(device)", repo="frontend"),
    ]

    diff_summaries = {
        "feat_patient": "Added patient list",
        "feat_device": "Added device view",
    }

    call_count = 0

    async def mock_chat_json(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return {
            "cluster_id": f"cluster_{call_count}",
            "apis": [],
            "models": [],
            "rules": [],
            "components": [],
            "pending": [],
        }

    gateway.chat_json = mock_chat_json

    results, failed = await run_parallel_workers(
        clusters=clusters,
        diff_summaries=diff_summaries,
        backend_clusters=["feat_patient"],
        frontend_clusters=["feat_device"],
        llm_gateway=gateway,
        prompt_assembler=assembler,
        max_concurrent=2,
    )

    assert len(results) == 2
    assert call_count == 2

    await gateway.close()
