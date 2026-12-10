from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any

from code2doc.llm_gateway import LLMGateway
from code2doc.prompt_assembler import PromptAssembler
from code2doc.schemas import (
    FigureRequest,
    ManualPatch,
    ManualPatchAction,
    UIVerdict,
)


def split_source_by_chapters(source_path: Path) -> list[dict[str, Any]]:
    """Split source.md into chapters.

    Returns list of chapter dicts with heading, level, content, line_start, line_end.
    """
    if not source_path.exists():
        return []

    content = source_path.read_text(encoding="utf-8")
    lines = content.split("\n")

    chapters = []
    current_chapter = None

    for i, line in enumerate(lines):
        heading_match = re.match(r"^(#+)\s+(.+)$", line)
        if heading_match:
            if current_chapter:
                current_chapter["line_end"] = i - 1
                chapters.append(current_chapter)

            current_chapter = {
                "heading": heading_match.group(2).strip(),
                "level": len(heading_match.group(1)),
                "content": line + "\n",
                "line_start": i,
                "line_end": len(lines) - 1,
            }
        elif current_chapter:
            current_chapter["content"] += line + "\n"

    if current_chapter:
        chapters.append(current_chapter)

    return chapters


def create_chapter_summary(chapter: dict[str, Any]) -> dict[str, Any]:
    """Create a summary of a chapter for cross-reference passing."""
    content = chapter.get("content", "")

    # Extract terms (simple heuristic: capitalized words)
    terms = list(set(re.findall(r"\b[A-Z][a-z]+\b", content)))[:10]

    # Extract figure references
    figure_refs = re.findall(r"Figure\s+\d+-\d+", content)

    # Extract rule references (section numbers)
    rules_ref = re.findall(r"\d+\.\d+", content)

    return {
        "section_id": chapter["heading"],
        "terms": terms,
        "figure_ids": figure_refs,
        "rules_ref": rules_ref,
    }


async def rewrite_chapter(
    chapter: dict[str, Any],
    ui_verdict: UIVerdict,
    figure_requests: list[FigureRequest],
    prd_section: str,
    chapter_summary: dict[str, Any],
    figure_numbering: dict[str, str],
    llm_gateway: LLMGateway,
    prompt_assembler: PromptAssembler,
) -> ManualPatch:
    """Rewrite a chapter based on UI changes and PRD updates.

    Args:
        chapter: Chapter dict with heading, content, etc.
        ui_verdict: UI verdict for the cluster
        figure_requests: Figure requests (NEW/UPDATE/DELETE)
        prd_section: Corresponding PRD section content
        chapter_summary: Chapter summary for cross-references
        figure_numbering: Figure numbering table from T6
        llm_gateway: LLM gateway
        prompt_assembler: Prompt assembler

    Returns:
        ManualPatch with updated content
    """
    context = {
        "chapter": chapter["content"][:2000],  # Truncate for token budget
        "ui_changes": str(ui_verdict.model_dump()),
        "figure_requests": str([fr.model_dump() for fr in figure_requests]),
        "prd_section": prd_section[:1000],
        "chapter_summary": str(chapter_summary),
        "figure_numbering": str(figure_numbering),
    }

    user_task = """Rewrite this manual chapter based on the UI changes and PRD updates.

Requirements:
1. Follow CONVENTIONS strictly (safety boxes, image width, table format, etc.)
2. Update content to reflect UI changes
3. Update figure references based on figure_numbering table
4. Add ::: screenshot-todo placeholders for NEW figures
5. Remove references for DELETE figures
6. Maintain terminology consistency

Output JSON format:
{
    "section_id": "chapter heading",
    "action": "update",
    "fragment_md": "rewritten markdown content",
    "figures_referenced": ["fig-001", "fig-002"],
    "conventions_checks": ["image-width", "table-format"],
    "lang": "zh-CN"
}"""

    messages = prompt_assembler.assemble(
        system_role="You are a manual author specializing in CONVENTIONS-compliant documentation.",
        playbook_name="conventions",
        context=context,
        user_task=user_task,
    )

    try:
        result = await llm_gateway.chat_json(messages, strength="strong")
        return ManualPatch(
            section_id=result.get("section_id", chapter["heading"]),
            action=ManualPatchAction(result.get("action", "update")),
            fragment_md=result.get("fragment_md", ""),
            figures_referenced=result.get("figures_referenced", []),
            conventions_checks=result.get("conventions_checks", []),
            lang=result.get("lang", "zh-CN"),
        )
    except Exception as e:
        return ManualPatch(
            section_id=chapter["heading"],
            action=ManualPatchAction.UPDATE,
            fragment_md=f"<!-- Rewrite failed: {e} -->\n{chapter['content']}",
            figures_referenced=[],
            conventions_checks=[],
            lang="zh-CN",
        )


def apply_patch(source_path: Path, patch: ManualPatch):
    """Apply a ManualPatch to source.md.

    This is the single-writer operation for source.md.
    """
    if not source_path.exists():
        return

    content = source_path.read_text(encoding="utf-8")

    # Find section by heading
    heading_pattern = re.compile(rf"^#+\s+{re.escape(patch.section_id)}\s*$", re.MULTILINE)
    match = heading_pattern.search(content)

    if not match:
        return

    # Find next heading
    next_heading = re.search(r"^#+\s+", content[match.end() :], re.MULTILINE)

    if next_heading:
        # Replace content between current heading and next heading
        new_content = (
            content[: match.end()]
            + "\n"
            + patch.fragment_md
            + "\n\n"
            + content[match.end() + next_heading.start() :]
        )
    else:
        # Last section
        new_content = content[: match.end()] + "\n" + patch.fragment_md

    source_path.write_text(new_content, encoding="utf-8")


async def rewrite_chapters_parallel(
    chapters: list[dict[str, Any]],
    ui_verdicts: list[UIVerdict],
    figure_requests: list[FigureRequest],
    prd_sections: list[str],
    chapter_summaries: list[dict[str, Any]],
    figure_numbering: dict[str, str],
    llm_gateway: LLMGateway,
    prompt_assembler: PromptAssembler,
    max_concurrent: int = 4,
) -> list[ManualPatch]:
    """Rewrite multiple chapters in parallel.

    Args:
        chapters: List of chapter dicts
        ui_verdicts: List of UI verdicts
        figure_requests: List of figure requests
        prd_sections: List of PRD section contents
        chapter_summaries: List of chapter summaries
        figure_numbering: Figure numbering table
        llm_gateway: LLM gateway
        prompt_assembler: Prompt assembler
        max_concurrent: Max concurrent rewrites (default 4)

    Returns:
        List of ManualPatches
    """
    semaphore = asyncio.Semaphore(max_concurrent)

    async def rewrite_with_semaphore(
        chapter: dict[str, Any],
        ui_verdict: UIVerdict,
        prd_section: str,
        chapter_summary: dict[str, Any],
    ):
        async with semaphore:
            return await rewrite_chapter(
                chapter=chapter,
                ui_verdict=ui_verdict,
                figure_requests=figure_requests,
                prd_section=prd_section,
                chapter_summary=chapter_summary,
                figure_numbering=figure_numbering,
                llm_gateway=llm_gateway,
                prompt_assembler=prompt_assembler,
            )

    tasks = []
    for i, chapter in enumerate(chapters):
        if i < len(ui_verdicts) and i < len(prd_sections) and i < len(chapter_summaries):
            tasks.append(
                rewrite_with_semaphore(
                    chapter,
                    ui_verdicts[i],
                    prd_sections[i],
                    chapter_summaries[i],
                )
            )

    patches = await asyncio.gather(*tasks, return_exceptions=True)

    results = []
    for p in patches:
        if isinstance(p, Exception):
            results.append(
                ManualPatch(
                    section_id="unknown",
                    action=ManualPatchAction.UPDATE,
                    fragment_md=f"<!-- Rewrite failed: {p} -->",
                    figures_referenced=[],
                    conventions_checks=[],
                    lang="zh-CN",
                )
            )
        else:
            results.append(p)

    return results
