import pytest

from code2doc.consistency import (
    check_dangling_references,
    check_entity_counts,
    check_figure_references,
    check_prd_l1,
    check_toc_consistency,
    check_version_header,
    extract_figure_numbering,
)


@pytest.fixture
def sample_prd(tmp_path):
    prd = tmp_path / "PRD.md"
    prd.write_text("""# 产品需求文档 版本 1.0

## 目录

- [1. 概述](#1-概述)
- [2. 功能模块](#2-功能模块)
- [3. 不存在的章节](#3-不存在的章节)

## 1. 概述

这是一个产品需求文档。

参见 2.功能模块 了解详情。

参见 9.9 不存在的引用。

## 2. 功能模块

本系统包含 150 个实体。
""")
    return prd


def test_check_dangling_references_valid():
    content = """
# 1. 概述

参见 2.功能模块 了解详情。

## 2. 功能模块

内容。
"""
    violations = check_dangling_references(content)
    assert len(violations) == 0


def test_check_dangling_references_invalid():
    content = """
# 1. 概述

参见 9.9 不存在的引用。
"""
    violations = check_dangling_references(content)
    assert len(violations) == 1
    assert violations[0]["type"] == "dangling_reference"
    assert violations[0]["reference"] == "9.9"


def test_check_toc_consistency_valid():
    content = """
## 目录

- [1. 概述](#1-概述)
- [2. 功能](#2-功能)

## 1. 概述

内容。

## 2. 功能

内容。
"""
    violations = check_toc_consistency(content)
    assert len(violations) == 0


def test_check_toc_consistency_invalid():
    content = """
## 目录

- [1. 概述](#1-概述)
- [9. 不存在](#9-不存在)

## 1. 概述

内容。
"""
    violations = check_toc_consistency(content)
    assert len(violations) == 1
    assert violations[0]["type"] == "toc_mismatch"


def test_check_version_header_valid():
    content = "# 产品需求文档 版本 1.0\n\n内容。"
    violations = check_version_header(content)
    assert len(violations) == 0


def test_check_version_header_invalid():
    content = "# 产品需求文档\n\n内容。"
    violations = check_version_header(content)
    assert len(violations) == 1
    assert violations[0]["type"] == "missing_version_header"


def test_check_entity_counts_warning():
    content = "本系统包含 150 个实体。"
    violations = check_entity_counts(content)
    assert len(violations) == 1
    assert violations[0]["type"] == "large_entity_count"
    assert violations[0]["count"] == 150


def test_check_entity_counts_normal():
    content = "本系统包含 50 个实体。"
    violations = check_entity_counts(content)
    assert len(violations) == 0


def test_check_prd_l1_file_not_found(tmp_path):
    prd = tmp_path / "nonexistent.md"
    violations = check_prd_l1(prd)
    assert len(violations) == 1
    assert violations[0]["type"] == "file_not_found"


def test_check_prd_l1_comprehensive(sample_prd):
    violations = check_prd_l1(sample_prd)

    violation_types = {v["type"] for v in violations}

    assert "toc_mismatch" in violation_types
    assert "dangling_reference" in violation_types
    assert "large_entity_count" in violation_types


def test_extract_figure_numbering():
    content = """
# 章节

![患者列表](img/patient-list.png){width="4in"} Figure 3-1

![设备详情](img/device-detail.png){width="5in"} Figure 3-2
"""
    figures = extract_figure_numbering(content)
    assert len(figures) == 2
    assert "Figure 3-1" in figures
    assert "Figure 3-2" in figures
    assert figures["Figure 3-1"] == "患者列表"
    assert figures["Figure 3-2"] == "设备详情"


def test_check_figure_references_valid():
    content = """
# 章节

![患者列表](img/patient-list.png){width="4in"} Figure 3-1

见图 3-1 了解详情。
"""
    violations = check_figure_references(content)
    assert len(violations) == 0


def test_check_figure_references_invalid():
    content = """
# 章节

![患者列表](img/patient-list.png){width="4in"} Figure 3-1

见图 9-9 了解详情。
"""
    violations = check_figure_references(content)
    assert len(violations) == 1
    assert violations[0]["type"] == "dangling_figure_reference"
    assert violations[0]["figure_ref"] == "Figure 9-9"
