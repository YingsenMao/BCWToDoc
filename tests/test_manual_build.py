from code2doc.manual_build import (
    check_blockquote_spacing,
    check_conventions,
    check_image_width,
    check_section_header_columns,
    check_table_dashes,
)


def test_check_blockquote_spacing_valid():
    content = "> This is correct\n> Another line"
    violations = check_blockquote_spacing(content)
    assert len(violations) == 0


def test_check_blockquote_spacing_invalid():
    content = ">No space after >\n> Correct"
    violations = check_blockquote_spacing(content)
    assert len(violations) == 1
    assert violations[0].line_num == 1
    assert "blockquote-spacing" in violations[0].rule


def test_check_table_dashes_valid():
    content = "| Col1 | Col2 |\n|------|------|\n| A    | B    |"
    violations = check_table_dashes(content)
    assert len(violations) == 0


def test_check_table_dashes_invalid():
    content = "| Col1 | Col2 |\n---\n|------|------|\n| A    | B    |"
    violations = check_table_dashes(content)
    assert len(violations) == 1
    assert "table-dashes" in violations[0].rule


def test_check_image_width_valid():
    content = '![alt](img/fig.png){width="4in"}'
    violations = check_image_width(content)
    assert len(violations) == 0


def test_check_image_width_invalid():
    content = '![alt](img/fig.png)\n![alt2](img/fig2.png){width="3in"}'
    violations = check_image_width(content)
    assert len(violations) == 1
    assert violations[0].line_num == 1
    assert "image-width" in violations[0].rule


def test_check_section_header_columns_valid():
    content = "| A | B |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |"
    violations = check_section_header_columns(content)
    assert len(violations) == 0


def test_check_section_header_columns_invalid():
    content = "| A | B |\n|---|---|\n| 1 | 2 | 3 |"
    violations = check_section_header_columns(content)
    assert len(violations) == 1
    assert "section-header-columns" in violations[0].rule


def test_check_conventions_combined(tmp_path):
    source = tmp_path / "test.md"
    source.write_text(">No space\n\n![img](fig.png)\n\n| A | B |\n|---|---|\n| 1 | 2 | 3 |\n")
    violations = check_conventions(source)
    assert len(violations) >= 3
    rules = {v.rule for v in violations}
    assert "blockquote-spacing" in rules
    assert "image-width" in rules
    assert "section-header-columns" in rules
