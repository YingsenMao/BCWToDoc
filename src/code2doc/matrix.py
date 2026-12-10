from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from code2doc.llm_gateway import LLMGateway


async def extract_code_features(repo_path: Path) -> list[dict[str, Any]]:
    """Extract feature points from code repository.

    Extracts:
    - API endpoints (controllers)
    - Data models (entities)
    - Business rules (services)
    - UI components (frontend views)

    Returns list of feature dicts with type, name, location, description.
    """
    features = []

    # Extract backend features (Java)
    api_dir = repo_path / "yuwell-breathcare-management-api"
    if api_dir.exists():
        for controller in api_dir.rglob("*Controller.java"):
            content = controller.read_text(encoding="utf-8")
            endpoints = re.findall(r'@(?:Get|Post|Put|Delete)Mapping\("([^"]+)"\)', content)
            for endpoint in endpoints:
                features.append(
                    {
                        "type": "api",
                        "name": endpoint,
                        "location": str(controller.relative_to(repo_path)),
                        "description": f"API endpoint: {endpoint}",
                    }
                )

    # Extract frontend features (Vue)
    web_dir = repo_path / "yuwell-breathcare-management-web"
    if web_dir.exists():
        views_dir = web_dir / "src" / "views"
        if views_dir.exists():
            for view in views_dir.rglob("*.vue"):
                features.append(
                    {
                        "type": "component",
                        "name": view.stem,
                        "location": str(view.relative_to(repo_path)),
                        "description": f"UI component: {view.stem}",
                    }
                )

    return features


def extract_prd_sections(prd_path: Path) -> list[dict[str, str]]:
    """Extract sections from PRD markdown file.

    Returns list of section dicts with heading, level, content.
    """
    if not prd_path.exists():
        return []

    content = prd_path.read_text(encoding="utf-8")
    sections = []

    heading_pattern = re.compile(r"^(#+)\s+(.+)$", re.MULTILINE)
    matches = list(heading_pattern.finditer(content))

    for i, match in enumerate(matches):
        level = len(match.group(1))
        heading = match.group(2).strip()
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
        section_content = content[start:end].strip()

        sections.append(
            {
                "heading": heading,
                "level": level,
                "content": section_content[:500],  # Truncate for LLM
            }
        )

    return sections


def extract_manual_sections(manual_path: Path) -> list[dict[str, str]]:
    """Extract sections from manual source.md file.

    Returns list of section dicts with heading, level, content.
    """
    if not manual_path.exists():
        return []

    content = manual_path.read_text(encoding="utf-8")
    sections = []

    heading_pattern = re.compile(r"^(#+)\s+(.+)$", re.MULTILINE)
    matches = list(heading_pattern.finditer(content))

    for i, match in enumerate(matches):
        level = len(match.group(1))
        heading = match.group(2).strip()
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
        section_content = content[start:end].strip()

        sections.append(
            {
                "heading": heading,
                "level": level,
                "content": section_content[:500],  # Truncate for LLM
            }
        )

    return sections


async def build_alignment_matrix(
    code_features: list[dict],
    prd_sections: list[dict],
    manual_sections: list[dict],
    llm_gateway: LLMGateway,
) -> dict[str, Any]:
    """Build three-way alignment matrix using LLM semantic matching.

    Uses LLM to match:
    - Code features ↔ PRD sections
    - PRD sections ↔ Manual sections
    - Code features ↔ Manual sections

    Returns matrix dict with alignment mappings.
    """
    if not code_features or not prd_sections or not manual_sections:
        return {
            "code_to_prd": {},
            "prd_to_manual": {},
            "code_to_manual": {},
            "unmatched_code": [f["name"] for f in code_features],
            "unmatched_prd": [s["heading"] for s in prd_sections],
            "unmatched_manual": [s["heading"] for s in manual_sections],
        }

    # Prepare context for LLM
    code_summary = "\n".join(
        f"- {f['type']}: {f['name']} ({f['location']})"
        for f in code_features[:50]  # Limit for token budget
    )

    prd_summary = "\n".join(f"- {'#' * s['level']} {s['heading']}" for s in prd_sections[:50])

    manual_summary = "\n".join(f"- {'#' * s['level']} {s['heading']}" for s in manual_sections[:50])

    prompt = f"""You are a documentation alignment specialist. Match the following three sources:

## Code Features
{code_summary}

## PRD Sections
{prd_summary}

## Manual Sections
{manual_summary}

Task: Create alignment mappings between these three sources.
For each code feature, identify which PRD section and manual section describe it.
Output JSON format:

{{
  "code_to_prd": {{"code_feature_name": "prd_section_heading", ...}},
  "prd_to_manual": {{"prd_section_heading": "manual_section_heading", ...}},
  "code_to_manual": {{"code_feature_name": "manual_section_heading", ...}},
  "unmatched_code": ["code_feature_name", ...],
  "unmatched_prd": ["prd_section_heading", ...],
  "unmatched_manual": ["manual_section_heading", ...]
}}

Only include confident matches. If unsure, add to unmatched lists."""

    messages = [
        {"role": "system", "content": "You are a documentation alignment specialist."},
        {"role": "user", "content": prompt},
    ]

    try:
        result = await llm_gateway.chat_json(messages, strength="weak")
        return result
    except Exception as e:
        return {
            "error": str(e),
            "code_to_prd": {},
            "prd_to_manual": {},
            "code_to_manual": {},
            "unmatched_code": [f["name"] for f in code_features],
            "unmatched_prd": [s["heading"] for s in prd_sections],
            "unmatched_manual": [s["heading"] for s in manual_sections],
        }


async def check_matrix_drift(
    matrix_path: Path,
    code_features: list[dict],
    prd_sections: list[dict],
    manual_sections: list[dict],
) -> list[dict]:
    """Check for drift between current state and saved alignment matrix.

    Returns list of drift violations.
    """
    if not matrix_path.exists():
        return [{"type": "matrix_not_found", "path": str(matrix_path)}]

    with open(matrix_path, encoding="utf-8") as f:
        old_matrix = json.load(f)

    violations = []

    # Check for new unmatched items
    current_code_names = {f["name"] for f in code_features}
    old_code_names = set(old_matrix.get("code_to_prd", {}).keys()) | set(
        old_matrix.get("unmatched_code", [])
    )

    new_code = current_code_names - old_code_names
    if new_code:
        violations.append(
            {
                "type": "new_code_features",
                "features": list(new_code),
            }
        )

    removed_code = old_code_names - current_code_names
    if removed_code:
        violations.append(
            {
                "type": "removed_code_features",
                "features": list(removed_code),
            }
        )

    return violations
