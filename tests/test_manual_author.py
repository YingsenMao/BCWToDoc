import pytest

from code2doc.config import LLMConfig, LLMModelsConfig
from code2doc.llm_gateway import LLMGateway
from code2doc.manual_author import (
    apply_patch,
    create_chapter_summary,
    rewrite_chapter,
    rewrite_chapters_parallel,
    split_source_by_chapters,
)
from code2doc.prompt_assembler import PromptAssembler
from code2doc.schemas import (
    ManualPatch,
    ManualPatchAction,
    UIVerdict,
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
    (prompts / "conventions.md").write_text("# Conventions\n\nTest rules.")
    return prompts


@pytest.fixture
def sample_source(tmp_path):
    source = tmp_path / "source.md"
    source.write_text("""# 使用说明书

## 1. 简介

系统简介内容。

## 2. 患者管理

### 2.1 患者列表

患者列表功能描述。

## 3. 设备管理

设备管理功能描述。
""")
    return source


def test_split_source_by_chapters(sample_source):
    chapters = split_source_by_chapters(sample_source)

    assert len(chapters) >= 3
    headings = [c["heading"] for c in chapters]
    assert "使用说明书" in headings
    assert "1. 简介" in headings
    assert "2. 患者管理" in headings


def test_split_source_by_chapters_missing_file(tmp_path):
    chapters = split_source_by_chapters(tmp_path / "nonexistent.md")
    assert chapters == []


def test_create_chapter_summary():
    chapter = {
        "heading": "患者列表",
        "level": 2,
        "content": "# 患者列表\n\nPatient List 功能说明。Figure 3-1 展示了界面。",
        "line_start": 0,
        "line_end": 10,
    }

    summary = create_chapter_summary(chapter)

    assert summary["section_id"] == "患者列表"
    assert "Patient" in summary["terms"]
    assert "Figure 3-1" in summary["figure_ids"]


def test_apply_patch(sample_source):
    patch = ManualPatch(
        section_id="2.1 患者列表",
        action=ManualPatchAction.UPDATE,
        fragment_md="更新后的患者列表功能描述。\n\n新增内容。",
        figures_referenced=["fig-001"],
        conventions_checks=["image-width"],
        lang="zh-CN",
    )

    apply_patch(sample_source, patch)

    content = sample_source.read_text()
    assert "更新后的患者列表功能描述" in content
    assert "新增内容" in content


def test_apply_patch_section_not_found(sample_source):
    patch = ManualPatch(
        section_id="不存在的章节",
        action=ManualPatchAction.UPDATE,
        fragment_md="新内容",
        figures_referenced=[],
        conventions_checks=[],
        lang="zh-CN",
    )

    original_content = sample_source.read_text()
    apply_patch(sample_source, patch)

    assert sample_source.read_text() == original_content


@pytest.mark.asyncio
async def test_rewrite_chapter(llm_config, prompts_dir, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)
    assembler = PromptAssembler(prompts_dir)

    chapter = {
        "heading": "患者列表",
        "level": 2,
        "content": "# 患者列表\n\n原有内容。",
        "line_start": 0,
        "line_end": 10,
    }

    ui_verdict = UIVerdict(
        cluster_id="feat_patient",
        is_ui_change=True,
        confidence=0.95,
        evidence=[],
        affected_manual_sections=["2.1"],
        figure_evidence=[],
        model="qwen-plus",
    )

    mock_result = {
        "section_id": "患者列表",
        "action": "update",
        "fragment_md": "# 患者列表\n\n更新后的内容。",
        "figures_referenced": ["fig-001"],
        "conventions_checks": ["image-width"],
        "lang": "zh-CN",
    }

    async def mock_chat_json(*args, **kwargs):
        return mock_result

    gateway.chat_json = mock_chat_json

    patch = await rewrite_chapter(
        chapter=chapter,
        ui_verdict=ui_verdict,
        figure_requests=[],
        prd_section="PRD 内容",
        chapter_summary={"section_id": "患者列表", "terms": [], "figure_ids": [], "rules_ref": []},
        figure_numbering={"Figure 2-1": "患者列表界面"},
        llm_gateway=gateway,
        prompt_assembler=assembler,
    )

    assert patch.section_id == "患者列表"
    assert patch.action == ManualPatchAction.UPDATE
    assert "更新后的内容" in patch.fragment_md

    await gateway.close()


@pytest.mark.asyncio
async def test_rewrite_chapters_parallel(llm_config, prompts_dir, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)
    assembler = PromptAssembler(prompts_dir)

    chapters = [
        {
            "heading": "患者列表",
            "level": 2,
            "content": "# 患者列表\n\n内容",
            "line_start": 0,
            "line_end": 10,
        },
        {
            "heading": "设备列表",
            "level": 2,
            "content": "# 设备列表\n\n内容",
            "line_start": 11,
            "line_end": 20,
        },
    ]

    ui_verdicts = [
        UIVerdict(
            cluster_id="c1",
            is_ui_change=True,
            confidence=0.9,
            evidence=[],
            affected_manual_sections=[],
            figure_evidence=[],
            model="test",
        ),
        UIVerdict(
            cluster_id="c2",
            is_ui_change=True,
            confidence=0.9,
            evidence=[],
            affected_manual_sections=[],
            figure_evidence=[],
            model="test",
        ),
    ]

    call_count = 0

    async def mock_chat_json(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return {
            "section_id": f"章节{call_count}",
            "action": "update",
            "fragment_md": f"更新内容{call_count}",
            "figures_referenced": [],
            "conventions_checks": [],
            "lang": "zh-CN",
        }

    gateway.chat_json = mock_chat_json

    patches = await rewrite_chapters_parallel(
        chapters=chapters,
        ui_verdicts=ui_verdicts,
        figure_requests=[],
        prd_sections=["PRD 1", "PRD 2"],
        chapter_summaries=[
            {"section_id": "患者列表", "terms": [], "figure_ids": [], "rules_ref": []},
            {"section_id": "设备列表", "terms": [], "figure_ids": [], "rules_ref": []},
        ],
        figure_numbering={},
        llm_gateway=gateway,
        prompt_assembler=assembler,
        max_concurrent=2,
    )

    assert len(patches) == 2
    assert call_count == 2

    await gateway.close()
