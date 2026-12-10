from __future__ import annotations

from pathlib import Path
from typing import Any

from code2doc.llm_gateway import LLMGateway
from code2doc.prompt_assembler import PromptAssembler
from code2doc.schemas import QAItem, QALayer, QAReport, Severity


async def run_render_qa(
    rendered_pages: list[Path],
    figure_numbering: dict[str, str],
    llm_gateway: LLMGateway,
    prompt_assembler: PromptAssembler,
) -> QAReport:
    """Run L2 render QA against rendered pages.

    Checks:
    - Cover page (no header/footer)
    - TOC consistency
    - Table formatting
    - Figure numbering and width
    - Safety boxes
    - Hand-written figure references vs actual numbering

    Args:
        rendered_pages: List of rendered page image paths
        figure_numbering: Figure numbering table from T6
        llm_gateway: LLM gateway
        prompt_assembler: Prompt assembler

    Returns:
        QAReport with L2 findings
    """
    context = {
        "rendered_pages": str([str(p) for p in rendered_pages]),
        "figure_numbering": str(figure_numbering),
    }

    user_task = """Review the rendered manual pages against the QA checklist.

Check:
1. Cover page has no header/footer
2. TOC entries match headings
3. Tables have correct column count
4. Figures have width attribute and correct numbering
5. Safety boxes render correctly
6. Hand-written figure references match actual numbering

Output JSON format:
{
    "items": [
        {
            "id": "qa-001",
            "severity": "critical|major|minor",
            "section": "3.3",
            "description": "Issue description",
            "evidence": "Evidence or location",
            "fix_hint": "How to fix"
        }
    ],
    "passed": true/false
}"""

    messages = prompt_assembler.assemble(
        system_role="You are a QA specialist for manual PDF/HTML output.",
        playbook_name="qa_checklist",
        context=context,
        user_task=user_task,
    )

    try:
        result = await llm_gateway.chat_json(messages, strength="weak")

        items = [
            QAItem(
                id=item.get("id", f"qa-{i:03d}"),
                severity=Severity(item.get("severity", "minor")),
                section=item.get("section", ""),
                description=item.get("description", ""),
                evidence=item.get("evidence", ""),
                fix_hint=item.get("fix_hint", ""),
            )
            for i, item in enumerate(result.get("items", []))
        ]

        return QAReport(
            layer=QALayer.RENDER,
            items=items,
            passed=result.get("passed", len(items) == 0),
            iteration=0,
        )
    except Exception as e:
        return QAReport(
            layer=QALayer.RENDER,
            items=[
                QAItem(
                    id="qa-error",
                    severity=Severity.CRITICAL,
                    section="",
                    description=f"QA check failed: {e}",
                    evidence="",
                    fix_hint="Retry QA check",
                )
            ],
            passed=False,
            iteration=0,
        )


async def run_regulatory_qa(
    reg_checklist_path: Path,
    manual_content: str,
    llm_gateway: LLMGateway,
    prompt_assembler: PromptAssembler,
) -> QAReport:
    """Run L3 regulatory QA against reg-checklist.

    Checks each article in reg-checklist against manual content.

    Args:
        reg_checklist_path: Path to reg-checklist.md
        manual_content: Manual source.md content
        llm_gateway: LLM gateway
        prompt_assembler: Prompt assembler

    Returns:
        QAReport with L3 findings
    """
    if not reg_checklist_path.exists():
        return QAReport(
            layer=QALayer.REGULATORY,
            items=[
                QAItem(
                    id="reg-missing",
                    severity=Severity.CRITICAL,
                    section="",
                    description="Regulatory checklist not found",
                    evidence=str(reg_checklist_path),
                    fix_hint="Create reg-checklist.md",
                )
            ],
            passed=False,
            iteration=0,
        )

    checklist_content = reg_checklist_path.read_text(encoding="utf-8")

    context = {
        "reg_checklist": checklist_content[:3000],
        "manual_content": manual_content[:3000],
    }

    user_task = """Review the manual against the regulatory checklist (EU 2021/2226 + 2025/1234).

For each article in the checklist, verify if the manual complies.

Output JSON format:
{
    "items": [
        {
            "id": "reg-001",
            "severity": "critical|major|minor",
            "section": "Art.5(3)",
            "description": "Compliance issue",
            "evidence": "Missing content or location",
            "fix_hint": "How to fix"
        }
    ],
    "passed": true/false
}"""

    messages = prompt_assembler.assemble(
        system_role="You are a regulatory compliance specialist for EU MDR.",
        playbook_name="qa_checklist",
        context=context,
        user_task=user_task,
    )

    try:
        result = await llm_gateway.chat_json(messages, strength="strong")

        items = [
            QAItem(
                id=item.get("id", f"reg-{i:03d}"),
                severity=Severity(item.get("severity", "minor")),
                section=item.get("section", ""),
                description=item.get("description", ""),
                evidence=item.get("evidence", ""),
                fix_hint=item.get("fix_hint", ""),
            )
            for i, item in enumerate(result.get("items", []))
        ]

        return QAReport(
            layer=QALayer.REGULATORY,
            items=items,
            passed=result.get("passed", len(items) == 0),
            iteration=0,
        )
    except Exception as e:
        return QAReport(
            layer=QALayer.REGULATORY,
            items=[
                QAItem(
                    id="reg-error",
                    severity=Severity.CRITICAL,
                    section="",
                    description=f"Regulatory QA failed: {e}",
                    evidence="",
                    fix_hint="Retry regulatory QA",
                )
            ],
            passed=False,
            iteration=0,
        )


def generate_rewrite_feedback(qa_report: QAReport) -> dict[str, Any]:
    """Generate feedback for A3/A2 to rewrite based on QA findings.

    Args:
        qa_report: QA report with findings

    Returns:
        Feedback dict with issues and required changes
    """
    issues_by_section = {}
    for item in qa_report.items:
        section = item.section or "general"
        if section not in issues_by_section:
            issues_by_section[section] = []
        issues_by_section[section].append(
            {
                "id": item.id,
                "severity": item.severity.value,
                "description": item.description,
                "fix_hint": item.fix_hint,
            }
        )

    return {
        "issues_by_section": issues_by_section,
        "total_issues": len(qa_report.items),
        "critical_count": len([i for i in qa_report.items if i.severity == Severity.CRITICAL]),
        "major_count": len([i for i in qa_report.items if i.severity == Severity.MAJOR]),
    }


def check_convergence(
    qa_report: QAReport,
    iteration: int,
    max_rounds: int = 3,
    milestone: str = "M1",
) -> tuple[bool, str]:
    """Check if QA has converged (passed) based on milestone criteria.

    Args:
        qa_report: QA report
        iteration: Current iteration
        max_rounds: Max rewrite rounds
        milestone: Current milestone (M1/M2/M3)

    Returns:
        Tuple of (passed, reason)
    """
    if iteration >= max_rounds:
        return False, f"Max rounds ({max_rounds}) reached"

    critical_count = len([i for i in qa_report.items if i.severity == Severity.CRITICAL])
    major_count = len([i for i in qa_report.items if i.severity == Severity.MAJOR])

    if critical_count > 0:
        return False, f"Critical issues: {critical_count}"

    if major_count > 0:
        return False, f"Major issues: {major_count}"

    # M1: L1+L2+L3 required
    if milestone == "M1":
        if qa_report.layer not in [QALayer.PRD_CONSISTENCY, QALayer.RENDER, QALayer.REGULATORY]:
            return False, f"M1 requires L1/L2/L3, got {qa_report.layer.value}"

    # M2: add terminology drift check
    # M3: add matrix drift check

    return True, "All checks passed"
