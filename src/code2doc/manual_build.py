from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any


class ConventionViolation:
    def __init__(self, line_num: int, rule: str, message: str):
        self.line_num = line_num
        self.rule = rule
        self.message = message

    def __str__(self) -> str:
        return f"Line {self.line_num}: [{self.rule}] {self.message}"


def check_blockquote_spacing(content: str) -> list[ConventionViolation]:
    violations = []
    lines = content.split("\n")
    for i, line in enumerate(lines, 1):
        if line.startswith(">") and not line.startswith("> "):
            if len(line) > 1 and line[1] != " ":
                violations.append(
                    ConventionViolation(
                        i,
                        "blockquote-spacing",
                        "Blockquote must have exactly one space after '>'",
                    )
                )
    return violations


def check_table_dashes(content: str) -> list[ConventionViolation]:
    violations = []
    lines = content.split("\n")
    for i, line in enumerate(lines, 1):
        if i < len(lines):
            next_line = lines[i]
            if re.match(r"^\|.*\|$", line.strip()) and re.match(r"^---+\s*$", next_line.strip()):
                violations.append(
                    ConventionViolation(
                        i + 1,
                        "table-dashes",
                        "Stray dashed line before table (may cause grid table misparse)",
                    )
                )
    return violations


def check_image_width(content: str) -> list[ConventionViolation]:
    violations = []
    lines = content.split("\n")
    for i, line in enumerate(lines, 1):
        img_matches = re.findall(r"!\[.*?\]\(.*?\)", line)
        for img in img_matches:
            if not re.search(r"\{[^}]*width\s*=", line):
                violations.append(
                    ConventionViolation(
                        i,
                        "image-width",
                        f"Image missing width attribute: {img[:50]}...",
                    )
                )
    return violations


def check_section_header_columns(content: str) -> list[ConventionViolation]:
    violations = []
    lines = content.split("\n")
    in_table = False
    header_cols = 0
    for i, line in enumerate(lines, 1):
        if re.match(r"^\|.*\|", line.strip()):
            cols = len([c for c in line.split("|") if c.strip()])
            if not in_table:
                in_table = True
                header_cols = cols
            elif cols != header_cols:
                violations.append(
                    ConventionViolation(
                        i,
                        "section-header-columns",
                        f"Table column count mismatch: header has {header_cols}, row has {cols}",
                    )
                )
        else:
            in_table = False
            header_cols = 0
    return violations


def check_conventions(source_path: Path) -> list[ConventionViolation]:
    content = source_path.read_text(encoding="utf-8")
    violations = []
    violations.extend(check_blockquote_spacing(content))
    violations.extend(check_table_dashes(content))
    violations.extend(check_image_width(content))
    violations.extend(check_section_header_columns(content))
    return violations


def run_build(
    build_script: Path,
    source_path: Path,
    output_dir: Path,
    footer_name: str = "Manual",
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)

    result = subprocess.run(
        [str(build_script), str(source_path), str(output_dir), footer_name],
        capture_output=True,
        text=True,
    )

    pdf_path = output_dir / "manual.pdf"
    html_dir = output_dir / "html"

    return {
        "exit_code": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "pdf_path": pdf_path if pdf_path.exists() else None,
        "html_dir": html_dir if html_dir.exists() else None,
    }


def render_pdf_pages(pdf_path: Path, output_dir: Path, max_pages: int = 5) -> list[Path]:
    try:
        import fitz
    except ImportError:
        return []

    output_dir.mkdir(parents=True, exist_ok=True)
    rendered = []

    doc = fitz.open(str(pdf_path))
    for i in range(min(max_pages, len(doc))):
        page = doc[i]
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
        img_path = output_dir / f"page_{i + 1:03d}.png"
        pix.save(str(img_path))
        rendered.append(img_path)

    doc.close()
    return rendered
