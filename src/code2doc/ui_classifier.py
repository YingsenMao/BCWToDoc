from __future__ import annotations

import re

from code2doc.llm_gateway import LLMGateway
from code2doc.prompt_assembler import PromptAssembler
from code2doc.schemas import EvidenceItem, EvidenceKind, FeatureCluster, FigureEvidence, UIVerdict


def is_ui_related_path(file_path: str) -> bool:
    """Check if a file path is UI-related (views/components/lang/router/styles)."""
    ui_patterns = [
        r"/views/",
        r"/components/",
        r"/lang/",
        r"/router/",
        r"/styles/",
        r"\.vue$",
        r"\.css$",
        r"\.scss$",
        r"i18n",
    ]
    return any(re.search(pattern, file_path) for pattern in ui_patterns)


def extract_ui_changes_from_diff(diff_content: str) -> list[str]:
    """Extract UI-related file changes from diff content."""
    ui_files = []
    for line in diff_content.split("\n"):
        if line.startswith("diff --git"):
            match = re.search(r"b/(.+)$", line)
            if match:
                file_path = match.group(1)
                if is_ui_related_path(file_path):
                    ui_files.append(file_path)
    return ui_files


async def classify_ui_change(
    cluster: FeatureCluster,
    diff_summary: str,
    ui_files: list[str],
    llm_gateway: LLMGateway,
    prompt_assembler: PromptAssembler,
) -> UIVerdict:
    """Classify whether a cluster contains UI changes using LLM.

    Args:
        cluster: Feature cluster
        diff_summary: Diff summary
        ui_files: List of UI-related files changed
        llm_gateway: LLM gateway
        prompt_assembler: Prompt assembler

    Returns:
        UIVerdict with classification result
    """
    if not ui_files:
        return UIVerdict(
            cluster_id=cluster.id,
            is_ui_change=False,
            confidence=1.0,
            evidence=[],
            affected_manual_sections=[],
            figure_evidence=[],
            model="rule-based",
        )

    context = {
        "cluster": f"ID: {cluster.id}\nTitle: {cluster.title}\nRepo: {cluster.repo}",
        "diff_summary": diff_summary,
        "ui_files": "\n".join(ui_files),
    }

    user_task = """Determine if this cluster contains user-visible UI changes.

Consider:
- New/modified views or components
- Route changes
- i18n text changes
- Style changes that affect appearance

Exclude:
- Internal refactoring
- Test changes
- Backend-only changes

Output JSON format:
{
    "is_ui_change": true/false,
    "confidence": 0.0-1.0,
    "evidence": [{"file": "...", "kind": "view|component|lang|router|style", "summary": "..."}],
    "affected_manual_sections": ["3.3", "3.4"],
    "figure_evidence": [
        {
            "route": "/patient",
            "component": "PatientList",
            "i18n_keys": ["patient.list"],
            "commit": "abc123",
        }
    ]
}"""

    messages = prompt_assembler.assemble(
        system_role="You are a UI change classification specialist.",
        playbook_name="filter_rules",
        context=context,
        user_task=user_task,
    )

    try:
        result = await llm_gateway.chat_json(messages, strength="weak")

        evidence = [
            EvidenceItem(
                file=e.get("file", ""),
                kind=EvidenceKind(e.get("kind", "component")),
                summary=e.get("summary", ""),
            )
            for e in result.get("evidence", [])
        ]

        figure_evidence = [
            FigureEvidence(
                route=fe.get("route", ""),
                component=fe.get("component", ""),
                i18n_keys=fe.get("i18n_keys", []),
                commit=fe.get("commit", ""),
            )
            for fe in result.get("figure_evidence", [])
        ]

        return UIVerdict(
            cluster_id=cluster.id,
            is_ui_change=result.get("is_ui_change", False),
            confidence=result.get("confidence", 0.5),
            evidence=evidence,
            affected_manual_sections=result.get("affected_manual_sections", []),
            figure_evidence=figure_evidence,
            model=llm_gateway.config.models.weak,
        )
    except Exception:
        return UIVerdict(
            cluster_id=cluster.id,
            is_ui_change=False,
            confidence=0.0,
            evidence=[],
            affected_manual_sections=[],
            figure_evidence=[],
            model="error",
        )


async def classify_ui_changes_parallel(
    clusters: list[FeatureCluster],
    diff_summaries: dict[str, str],
    llm_gateway: LLMGateway,
    prompt_assembler: PromptAssembler,
    max_concurrent: int = 8,
) -> list[UIVerdict]:
    """Classify UI changes for multiple clusters in parallel.

    Args:
        clusters: List of feature clusters
        diff_summaries: Dict mapping cluster_id to diff summary
        llm_gateway: LLM gateway
        prompt_assembler: Prompt assembler
        max_concurrent: Max concurrent classifications (default 8)

    Returns:
        List of UIVerdicts
    """
    import asyncio

    semaphore = asyncio.Semaphore(max_concurrent)

    async def classify_with_semaphore(cluster: FeatureCluster):
        async with semaphore:
            diff_summary = diff_summaries.get(cluster.id, "")
            ui_files = extract_ui_changes_from_diff(diff_summary)

            verdict = await classify_ui_change(
                cluster=cluster,
                diff_summary=diff_summary,
                ui_files=ui_files,
                llm_gateway=llm_gateway,
                prompt_assembler=prompt_assembler,
            )
            return verdict

    tasks = [classify_with_semaphore(cluster) for cluster in clusters]
    verdicts = await asyncio.gather(*tasks, return_exceptions=True)

    results = []
    for v in verdicts:
        if isinstance(v, Exception):
            results.append(
                UIVerdict(
                    cluster_id="unknown",
                    is_ui_change=False,
                    confidence=0.0,
                    evidence=[],
                    affected_manual_sections=[],
                    figure_evidence=[],
                    model="error",
                )
            )
        else:
            results.append(v)

    return results
