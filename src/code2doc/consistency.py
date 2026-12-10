from __future__ import annotations

import re
from pathlib import Path

from code2doc.knowledge.glossary import load_glossary


def check_dangling_references(content: str) -> list[dict]:
    """Check for references to non-existent sections (e.g., 'see 3.4.5')."""
    violations = []
    heading_pattern = re.compile(r"^(#+)\s+(.+)$", re.MULTILINE)
    headings = set()
    for match in heading_pattern.finditer(content):
        headings.add(match.group(2).strip())

    ref_pattern = re.compile(r"(?:见|see|参见)\s+(\d+(?:\.\d+)*)", re.IGNORECASE)
    for match in ref_pattern.finditer(content):
        ref_num = match.group(1)
        ref_found = False
        for heading in headings:
            if heading.startswith(f"{ref_num} ") or heading.startswith(f"{ref_num}."):
                ref_found = True
                break
        if not ref_found:
            violations.append(
                {
                    "type": "dangling_reference",
                    "reference": ref_num,
                    "line": content[: match.start()].count("\n") + 1,
                }
            )
    return violations


def check_toc_consistency(content: str) -> list[dict]:
    """Check if TOC entries match actual headings."""
    violations = []

    toc_pattern = re.compile(r"^\s*-\s+\[([^\]]+)\]\(#[^)]+\)", re.MULTILINE)
    toc_entries = [m.group(1) for m in toc_pattern.finditer(content)]

    heading_pattern = re.compile(r"^(#+)\s+(.+)$", re.MULTILINE)
    headings = [m.group(2).strip() for m in heading_pattern.finditer(content)]

    for toc_entry in toc_entries:
        if toc_entry not in headings:
            violations.append(
                {
                    "type": "toc_mismatch",
                    "toc_entry": toc_entry,
                }
            )

    return violations


def check_version_header(content: str) -> list[dict]:
    """Check if version header exists and is properly formatted."""
    violations = []

    version_pattern = re.compile(
        r"^#\s+.*(?:版本|Version).*?(\d+\.\d+(?:\.\d+)?)",
        re.MULTILINE | re.IGNORECASE,
    )
    if not version_pattern.search(content):
        violations.append(
            {
                "type": "missing_version_header",
                "line": 1,
            }
        )

    return violations


def check_entity_counts(content: str) -> list[dict]:
    """Check for entity count claims that may be outdated."""
    violations = []

    count_pattern = re.compile(r"(\d+)\s*(?:个|种|条)\s*(实体|表|字段|角色|权限)", re.UNICODE)
    for match in count_pattern.finditer(content):
        count = int(match.group(1))
        entity_type = match.group(2)
        if count > 100:
            violations.append(
                {
                    "type": "large_entity_count",
                    "count": count,
                    "entity_type": entity_type,
                    "line": content[: match.start()].count("\n") + 1,
                    "severity": "warning",
                }
            )

    return violations


def check_terminology_consistency(content: str) -> list[dict]:
    """Check for inconsistent terminology usage."""
    violations = []

    glossary = load_glossary()
    if not glossary:
        return violations

    term_map = {entry["term"]: entry for entry in glossary.get("glossary", [])}

    for term, entry in term_map.items():
        if "definition" in entry:
            definition_keywords = entry["definition"].split()[:3]
            for keyword in definition_keywords:
                if len(keyword) > 3 and keyword in content:
                    if term not in content:
                        violations.append(
                            {
                                "type": "missing_term",
                                "term": term,
                                "suggested_definition": entry["definition"],
                            }
                        )

    return violations


def extract_figure_numbering(content: str) -> dict[str, str]:
    """Extract figure numbering from markdown content.

    Returns a dict mapping figure references (e.g., 'Figure 3-1') to their captions.
    """
    figures = {}

    caption_pattern = re.compile(
        r"!\[([^\]]*)\]\([^)]+\)\s*\{[^}]*\}.*?(Figure\s+\d+-\d+)",
        re.IGNORECASE,
    )
    for match in caption_pattern.finditer(content):
        caption = match.group(1).strip()
        figure_ref = match.group(2)
        figures[figure_ref] = caption

    return figures


def check_figure_references(content: str) -> list[dict]:
    """Check if figure references in text match actual figure numbering."""
    violations = []

    figures = extract_figure_numbering(content)
    defined_figures = set(figures.keys())

    ref_pattern = re.compile(r"(?:见图|see\s+figure|参见图)\s*(\d+-\d+)", re.IGNORECASE)
    for match in ref_pattern.finditer(content):
        fig_num = match.group(1)
        fig_ref = f"Figure {fig_num}"
        if fig_ref not in defined_figures:
            violations.append(
                {
                    "type": "dangling_figure_reference",
                    "figure_ref": fig_ref,
                    "line": content[: match.start()].count("\n") + 1,
                }
            )

    return violations


def check_prd_l1(prd_path: Path) -> list[dict]:
    """Run all L1 consistency checks on PRD."""
    if not prd_path.exists():
        return [{"type": "file_not_found", "path": str(prd_path)}]

    content = prd_path.read_text(encoding="utf-8")

    violations = []
    violations.extend(check_dangling_references(content))
    violations.extend(check_toc_consistency(content))
    violations.extend(check_version_header(content))
    violations.extend(check_entity_counts(content))
    violations.extend(check_terminology_consistency(content))
    violations.extend(check_figure_references(content))

    return violations
