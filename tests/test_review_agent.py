import pytest

from code2doc.config import LLMConfig, LLMModelsConfig
from code2doc.llm_gateway import LLMGateway
from code2doc.prompt_assembler import PromptAssembler
from code2doc.review_agent import (
    check_convergence,
    generate_rewrite_feedback,
    run_regulatory_qa,
    run_render_qa,
)
from code2doc.schemas import QAItem, QALayer, QAReport, Severity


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
    (prompts / "qa_checklist.md").write_text("# QA Checklist\n\nTest rules.")
    return prompts


@pytest.mark.asyncio
async def test_run_render_qa(llm_config, prompts_dir, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)
    assembler = PromptAssembler(prompts_dir)

    # Create dummy rendered pages
    page1 = tmp_path / "page_001.png"
    page1.write_bytes(b"dummy")

    mock_result = {
        "items": [
            {
                "id": "qa-001",
                "severity": "major",
                "section": "3.3",
                "description": "Missing figure width",
                "evidence": "Page 5",
                "fix_hint": "Add width attribute",
            }
        ],
        "passed": False,
    }

    async def mock_chat_json(*args, **kwargs):
        return mock_result

    gateway.chat_json = mock_chat_json

    report = await run_render_qa(
        rendered_pages=[page1],
        figure_numbering={"Figure 3-1": "Patient list"},
        llm_gateway=gateway,
        prompt_assembler=assembler,
    )

    assert report.layer == QALayer.RENDER
    assert len(report.items) == 1
    assert report.items[0].severity == Severity.MAJOR
    assert report.passed is False

    await gateway.close()


@pytest.mark.asyncio
async def test_run_regulatory_qa(llm_config, prompts_dir, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)
    assembler = PromptAssembler(prompts_dir)

    # Create dummy reg-checklist
    reg_checklist = tmp_path / "reg-checklist.md"
    reg_checklist.write_text("# Regulatory Checklist\n\nArt.5(3): Paper version...")

    mock_result = {
        "items": [],
        "passed": True,
    }

    async def mock_chat_json(*args, **kwargs):
        return mock_result

    gateway.chat_json = mock_chat_json

    report = await run_regulatory_qa(
        reg_checklist_path=reg_checklist,
        manual_content="# Manual\n\nContent here.",
        llm_gateway=gateway,
        prompt_assembler=assembler,
    )

    assert report.layer == QALayer.REGULATORY
    assert report.passed is True

    await gateway.close()


@pytest.mark.asyncio
async def test_run_regulatory_qa_missing_checklist(llm_config, prompts_dir, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)
    assembler = PromptAssembler(prompts_dir)

    report = await run_regulatory_qa(
        reg_checklist_path=tmp_path / "nonexistent.md",
        manual_content="# Manual\n\nContent here.",
        llm_gateway=gateway,
        prompt_assembler=assembler,
    )

    assert report.layer == QALayer.REGULATORY
    assert report.passed is False
    assert len(report.items) == 1
    assert "not found" in report.items[0].description

    await gateway.close()


def test_generate_rewrite_feedback():
    report = QAReport(
        layer=QALayer.RENDER,
        items=[
            QAItem(
                id="qa-001",
                severity=Severity.CRITICAL,
                section="3.3",
                description="Missing figure width",
                evidence="Page 5",
                fix_hint="Add width attribute",
            ),
            QAItem(
                id="qa-002",
                severity=Severity.MINOR,
                section="3.4",
                description="Table formatting",
                evidence="Page 6",
                fix_hint="Fix table",
            ),
        ],
        passed=False,
        iteration=0,
    )

    feedback = generate_rewrite_feedback(report)

    assert feedback["total_issues"] == 2
    assert feedback["critical_count"] == 1
    assert feedback["major_count"] == 0
    assert "3.3" in feedback["issues_by_section"]
    assert "3.4" in feedback["issues_by_section"]


def test_check_convergence_passed():
    report = QAReport(
        layer=QALayer.RENDER,
        items=[],
        passed=True,
        iteration=0,
    )

    passed, reason = check_convergence(report, iteration=0, max_rounds=3, milestone="M1")

    assert passed is True
    assert "passed" in reason.lower()


def test_check_convergence_failed_critical():
    report = QAReport(
        layer=QALayer.RENDER,
        items=[
            QAItem(
                id="qa-001",
                severity=Severity.CRITICAL,
                section="3.3",
                description="Critical issue",
            )
        ],
        passed=False,
        iteration=0,
    )

    passed, reason = check_convergence(report, iteration=0, max_rounds=3, milestone="M1")

    assert passed is False
    assert "Critical" in reason


def test_check_convergence_max_rounds():
    report = QAReport(
        layer=QALayer.RENDER,
        items=[],
        passed=True,
        iteration=3,
    )

    passed, reason = check_convergence(report, iteration=3, max_rounds=3, milestone="M1")

    assert passed is False
    assert "Max rounds" in reason


def test_check_convergence_m1_layer_check():
    report = QAReport(
        layer=QALayer.MATRIX,  # M1 doesn't require MATRIX
        items=[],
        passed=True,
        iteration=0,
    )

    passed, reason = check_convergence(report, iteration=0, max_rounds=3, milestone="M1")

    assert passed is False
    assert "M1 requires" in reason
