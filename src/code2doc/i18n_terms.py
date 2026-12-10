from __future__ import annotations

import json
from pathlib import Path


def extract_i18n_terms(web_repo_path: Path, output_path: Path | None = None) -> dict:
    """Extract i18n terms from web repo src/lang directory.

    Extracts zh-CN and en-US terms and creates a mapping for terminology alignment.

    Args:
        web_repo_path: Path to web repository root
        output_path: Optional path to save extracted terms as JSON

    Returns:
        Dict with structure: {
            "zh-CN": {key: value, ...},
            "en-US": {key: value, ...},
            "aligned": {key: {"zh": value, "en": value}, ...}
        }
    """
    lang_dir = web_repo_path / "src" / "lang"

    if not lang_dir.exists():
        return {"zh-CN": {}, "en-US": {}, "aligned": {}}

    zh_path = lang_dir / "zh-CN.json"
    en_path = lang_dir / "en-US.json"

    zh_terms = {}
    en_terms = {}

    if zh_path.exists():
        with open(zh_path, encoding="utf-8") as f:
            zh_terms = json.load(f)

    if en_path.exists():
        with open(en_path, encoding="utf-8") as f:
            en_terms = json.load(f)

    aligned = {}
    for key in zh_terms.keys():
        if key in en_terms:
            aligned[key] = {
                "zh": zh_terms[key],
                "en": en_terms[key],
            }

    result = {
        "zh-CN": zh_terms,
        "en-US": en_terms,
        "aligned": aligned,
    }

    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

    return result


def load_i18n_terms(i18n_path: Path) -> dict:
    """Load previously extracted i18n terms from JSON file."""
    if not i18n_path.exists():
        return {"zh-CN": {}, "en-US": {}, "aligned": {}}

    with open(i18n_path, encoding="utf-8") as f:
        return json.load(f)


def check_terminology_alignment(content: str, i18n_terms: dict) -> list[dict]:
    """Check if content uses consistent terminology with i18n terms.

    Args:
        content: Markdown content to check
        i18n_terms: Extracted i18n terms dict

    Returns:
        List of violations where terminology doesn't match i18n
    """
    violations = []
    aligned = i18n_terms.get("aligned", {})

    for key, values in aligned.items():
        zh_term = values.get("zh", "")
        en_term = values.get("en", "")

        if zh_term and en_term:
            if zh_term in content and en_term not in content:
                violations.append(
                    {
                        "type": "terminology_mismatch",
                        "key": key,
                        "zh": zh_term,
                        "en": en_term,
                        "issue": "Chinese term present but English term missing",
                    }
                )
            elif en_term in content and zh_term not in content:
                violations.append(
                    {
                        "type": "terminology_mismatch",
                        "key": key,
                        "zh": zh_term,
                        "en": en_term,
                        "issue": "English term present but Chinese term missing",
                    }
                )

    return violations
