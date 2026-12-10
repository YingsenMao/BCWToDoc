import pytest

from code2doc.matrix import (
    check_matrix_drift,
    extract_code_features,
    extract_manual_sections,
    extract_prd_sections,
)


@pytest.fixture
def sample_repo(tmp_path):
    # Create backend structure
    api_dir = tmp_path / "yuwell-breathcare-management-api" / "src" / "main" / "java"
    api_dir.mkdir(parents=True)

    controller = api_dir / "PatientController.java"
    controller.write_text("""
@RestController
public class PatientController {
    @GetMapping("/patient/list")
    public List<Patient> list() { return null; }
    
    @PostMapping("/patient/add")
    public Patient add() { return null; }
}
""")

    # Create frontend structure
    views_dir = tmp_path / "yuwell-breathcare-management-web" / "src" / "views"
    views_dir.mkdir(parents=True)

    (views_dir / "PatientList.vue").write_text("<template>...</template>")
    (views_dir / "PatientDetail.vue").write_text("<template>...</template>")

    return tmp_path


@pytest.fixture
def sample_prd(tmp_path):
    prd = tmp_path / "PRD.md"
    prd.write_text("""# 产品需求文档

## 1. 概述

系统概述内容。

## 2. 患者管理

### 2.1 患者列表

患者列表功能描述。

### 2.2 患者详情

患者详情功能描述。

## 3. 设备管理

设备管理功能描述。
""")
    return prd


@pytest.fixture
def sample_manual(tmp_path):
    manual = tmp_path / "source.md"
    manual.write_text("""# 使用说明书

## 1. 简介

系统简介。

## 2. 患者管理

### 2.1 查看患者列表

如何查看患者列表。

### 2.2 查看患者详情

如何查看患者详情。

## 3. 设备管理

如何管理设备。
""")
    return manual


@pytest.mark.asyncio
async def test_extract_code_features(sample_repo):
    features = await extract_code_features(sample_repo)

    assert len(features) > 0

    api_features = [f for f in features if f["type"] == "api"]
    assert len(api_features) >= 2

    component_features = [f for f in features if f["type"] == "component"]
    assert len(component_features) >= 2

    api_names = {f["name"] for f in api_features}
    assert "/patient/list" in api_names
    assert "/patient/add" in api_names


def test_extract_prd_sections(sample_prd):
    sections = extract_prd_sections(sample_prd)

    assert len(sections) > 0

    headings = [s["heading"] for s in sections]
    assert "1. 概述" in headings
    assert "2. 患者管理" in headings
    assert "2.1 患者列表" in headings


def test_extract_manual_sections(sample_manual):
    sections = extract_manual_sections(sample_manual)

    assert len(sections) > 0

    headings = [s["heading"] for s in sections]
    assert "1. 简介" in headings
    assert "2. 患者管理" in headings


def test_extract_prd_sections_missing_file(tmp_path):
    sections = extract_prd_sections(tmp_path / "nonexistent.md")
    assert sections == []


def test_extract_manual_sections_missing_file(tmp_path):
    sections = extract_manual_sections(tmp_path / "nonexistent.md")
    assert sections == []


@pytest.mark.asyncio
async def test_check_matrix_drift_no_matrix(tmp_path):
    violations = await check_matrix_drift(
        tmp_path / "nonexistent.json",
        [],
        [],
        [],
    )

    assert len(violations) == 1
    assert violations[0]["type"] == "matrix_not_found"


@pytest.mark.asyncio
async def test_check_matrix_drift_with_changes(tmp_path):
    matrix_path = tmp_path / "matrix.json"
    matrix_path.write_text("""{
        "code_to_prd": {"/patient/list": "2.1 患者列表"},
        "prd_to_manual": {"2.1 患者列表": "2.1 查看患者列表"},
        "code_to_manual": {"/patient/list": "2.1 查看患者列表"},
        "unmatched_code": [],
        "unmatched_prd": [],
        "unmatched_manual": []
    }""")

    code_features = [
        {"name": "/patient/list", "type": "api"},
        {"name": "/patient/new", "type": "api"},  # New feature
    ]

    violations = await check_matrix_drift(
        matrix_path,
        code_features,
        [],
        [],
    )

    assert len(violations) > 0
    violation_types = {v["type"] for v in violations}
    assert "new_code_features" in violation_types
