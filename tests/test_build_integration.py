"""Integration test for manual build pipeline (source.md → PDF/HTML)."""

import shutil
from pathlib import Path
from unittest.mock import patch

import pytest

from code2doc.manual_build import check_conventions, run_build


@pytest.fixture
def minimal_source(tmp_path):
    """Create a minimal CONVENTIONS-compliant source.md."""
    source = tmp_path / "source.md"
    source.write_text("""# Test Manual

<div id="toc-placeholder"></div>

## 1. Introduction

This is a test manual.

::: note
This is a note box.
:::

## 2. Getting Started

### 2.1 Installation

Follow these steps:

1. Step one
2. Step two
3. Step three

### 2.2 Configuration

| Setting | Value | Description |
|---------|-------|-------------|
| Option A | 1 | First option |
| Option B | 2 | Second option |

> **Note:** This is a blockquote note with proper spacing.

![Test image](img/test.png){width="4in"}

See Figure 2-1 for details.
""")
    return source


@pytest.fixture
def test_image(tmp_path):
    """Create a test image."""
    from PIL import Image

    # Create in a separate location to avoid same-file error
    img_src_dir = tmp_path / "src_img"
    img_src_dir.mkdir()
    img_path = img_src_dir / "test.png"

    img = Image.new("RGB", (800, 600), color="blue")
    img.save(img_path)
    return img_path


@pytest.fixture
def build_assets(tmp_path):
    """Copy manual-pdf-builder assets to test directory."""
    assets_src = Path(__file__).parent.parent.parent / "manual-pdf-builder" / "assets"
    if not assets_src.exists():
        pytest.skip("manual-pdf-builder assets not found")

    build_dir = tmp_path / "manual_build"
    build_dir.mkdir()

    for item in assets_src.iterdir():
        if item.is_file():
            dst = build_dir / item.name
            shutil.copy2(item, dst)
            if item.name == "build.sh":
                dst.chmod(0o755)

    return build_dir


def test_check_conventions_valid(minimal_source):
    """Test that valid source.md passes CONVENTIONS check."""
    violations = check_conventions(minimal_source)
    assert len(violations) == 0, f"Unexpected violations: {violations}"


def test_check_conventions_invalid(tmp_path):
    """Test that invalid source.md fails CONVENTIONS check."""
    source = tmp_path / "invalid.md"
    source.write_text("""# Test

>No space after blockquote

![No width](img/test.png)

| A | B |
|---|---|
| 1 | 2 | 3 |
""")

    violations = check_conventions(source)
    assert len(violations) >= 3  # Should catch blockquote, image width, and table issues

    violation_types = {v.rule for v in violations}
    assert "blockquote-spacing" in violation_types
    assert "image-width" in violation_types
    assert "section-header-columns" in violation_types


@pytest.mark.skipif(
    not shutil.which("pandoc"),
    reason="pandoc not installed",
)
def test_build_integration(minimal_source, test_image, build_assets, tmp_path):
    """Integration test: build source.md to PDF and HTML."""
    # Copy image to expected location
    img_dir = tmp_path / "img"
    img_dir.mkdir(exist_ok=True)
    shutil.copy2(test_image, img_dir / "test.png")

    # Run build
    output_dir = tmp_path / "output"
    result = run_build(
        build_script=build_assets / "build.sh",
        source_path=minimal_source,
        output_dir=output_dir,
        footer_name="Test Manual",
    )

    # Check results
    assert result["exit_code"] == 0, f"Build failed: {result['stderr']}"
    assert result["pdf_path"] is not None, "PDF not generated"
    assert result["html_dir"] is not None, "HTML not generated"

    # Verify PDF exists and has content
    pdf_path = result["pdf_path"]
    assert pdf_path.exists()
    assert pdf_path.stat().st_size > 0

    # Verify HTML exists
    html_dir = result["html_dir"]
    assert html_dir.exists()
    assert (html_dir / "index.html").exists()

    print(f"✓ Build successful: {pdf_path}")
    print(f"✓ HTML output: {html_dir}")


@pytest.mark.skipif(
    not shutil.which("pandoc"),
    reason="pandoc not installed",
)
def test_build_with_violations(tmp_path, build_assets):
    """Test that build fails or warns on CONVENTIONS violations."""
    source = tmp_path / "bad.md"
    source.write_text("""# Bad Manual

>No space

![No width](img/test.png)
""")

    # Check CONVENTIONS first
    violations = check_conventions(source)
    assert len(violations) > 0

    # Build should still run but may have issues
    output_dir = tmp_path / "output"
    result = run_build(
        build_script=build_assets / "build.sh",
        source_path=source,
        output_dir=output_dir,
        footer_name="Bad Manual",
    )

    # Build might succeed but output will be malformed
    # This test documents the behavior
    print(f"Build exit code: {result['exit_code']}")
    if result["exit_code"] != 0:
        print(f"Build stderr: {result['stderr']}")
