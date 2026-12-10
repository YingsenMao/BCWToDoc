import json
from pathlib import Path

import pytest

from code2doc.prompt_assembler import PromptAssembler


@pytest.fixture
def prompts_dir(tmp_path):
    prompts = tmp_path / "prompts"
    prompts.mkdir()

    (prompts / "sync_playbook.md").write_text("# Sync Playbook\n\nTest content.")
    (prompts / "conventions.md").write_text("# Conventions\n\nTest rules.")

    return prompts


def test_load_playbook(prompts_dir):
    assembler = PromptAssembler(prompts_dir)
    content = assembler._load_playbook("sync_playbook")
    assert "# Sync Playbook" in content
    assert "Test content." in content


def test_load_playbook_not_found(prompts_dir):
    assembler = PromptAssembler(prompts_dir)
    with pytest.raises(FileNotFoundError):
        assembler._load_playbook("nonexistent")


def test_assemble_basic(prompts_dir):
    assembler = PromptAssembler(prompts_dir)

    messages = assembler.assemble(
        system_role="You are a test assistant.",
        playbook_name="sync_playbook",
        context={"clusters": ["Cluster 1", "Cluster 2"]},
        user_task="Update the PRD.",
    )

    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert "You are a test assistant." in messages[0]["content"]
    assert "# Sync Playbook" in messages[0]["content"]
    assert messages[1]["role"] == "user"
    assert "Cluster 1" in messages[1]["content"]
    assert "Update the PRD." in messages[1]["content"]


def test_assemble_with_output_schema(prompts_dir):
    assembler = PromptAssembler(prompts_dir)

    schema = '{"type": "object", "properties": {"result": {"type": "string"}}}'
    messages = assembler.assemble(
        system_role="Test role",
        playbook_name="conventions",
        context={},
        user_task="Generate output.",
        output_schema=schema,
    )

    assert len(messages) == 2
    assert "Output Schema" in messages[1]["content"]
    assert schema in messages[1]["content"]


def test_assemble_empty_context(prompts_dir):
    assembler = PromptAssembler(prompts_dir)

    messages = assembler.assemble(
        system_role="Test role",
        playbook_name="sync_playbook",
        context={},
        user_task="Test task",
    )

    assert len(messages) == 2
    assert "No additional context." in messages[1]["content"]


def test_compute_hash(prompts_dir):
    assembler = PromptAssembler(prompts_dir)
    hash1 = assembler.compute_hash()

    assert len(hash1) == 16
    assert hash1.isalnum()

    (prompts_dir / "new_playbook.md").write_text("# New")
    hash2 = assembler.compute_hash()

    assert hash1 != hash2


def test_get_prompts_commit(prompts_dir):
    assembler = PromptAssembler(prompts_dir)
    commit = assembler.get_prompts_commit()

    assert isinstance(commit, str)
    assert len(commit) > 0


def test_prompt_assembler_init_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        PromptAssembler(tmp_path / "nonexistent")


def test_knowledge_glossary_load():
    glossary_path = Path(__file__).parent.parent / "knowledge" / "glossary.json"
    if glossary_path.exists():
        with open(glossary_path, encoding="utf-8") as f:
            data = json.load(f)

        assert "glossary" in data
        assert "metadata" in data
        assert len(data["glossary"]) > 0

        first_term = data["glossary"][0]
        assert "term" in first_term
        assert "definition" in first_term
        assert "reference" in first_term


def test_knowledge_reg_checklist_load():
    checklist_path = Path(__file__).parent.parent / "knowledge" / "reg-checklist.md"
    if checklist_path.exists():
        content = checklist_path.read_text(encoding="utf-8")

        assert "Regulatory Compliance Checklist" in content
        assert "Article 3" in content
        assert "Article 5" in content
        assert "EU 2021/2226" in content


def test_knowledge_boilerplate_load():
    boilerplate_path = Path(__file__).parent.parent / "knowledge" / "manual-boilerplate.md"
    if boilerplate_path.exists():
        content = boilerplate_path.read_text(encoding="utf-8")

        assert "Paper Version Request Block" in content
        assert "UDI and Access Information Block" in content
        assert "Version History Block" in content
