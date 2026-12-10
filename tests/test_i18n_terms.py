from __future__ import annotations

import json

import pytest

from code2doc.i18n_terms import (
    check_terminology_alignment,
    extract_i18n_terms,
    load_i18n_terms,
)


@pytest.fixture
def web_repo_with_lang(tmp_path):
    web_repo = tmp_path / "web-repo"
    lang_dir = web_repo / "src" / "lang"
    lang_dir.mkdir(parents=True)

    zh_terms = {
        "patient.list": "患者列表",
        "patient.add": "新增患者",
        "device.list": "设备列表",
    }

    en_terms = {
        "patient.list": "Patient List",
        "patient.add": "Add Patient",
        "device.list": "Device List",
    }

    (lang_dir / "zh-CN.json").write_text(json.dumps(zh_terms, ensure_ascii=False))
    (lang_dir / "en-US.json").write_text(json.dumps(en_terms, ensure_ascii=False))

    return web_repo


def test_extract_i18n_terms(web_repo_with_lang):
    result = extract_i18n_terms(web_repo_with_lang)

    assert "zh-CN" in result
    assert "en-US" in result
    assert "aligned" in result

    assert result["zh-CN"]["patient.list"] == "患者列表"
    assert result["en-US"]["patient.list"] == "Patient List"
    assert result["aligned"]["patient.list"]["zh"] == "患者列表"
    assert result["aligned"]["patient.list"]["en"] == "Patient List"


def test_extract_i18n_terms_with_output(web_repo_with_lang, tmp_path):
    output_path = tmp_path / "i18n-terms.json"
    result = extract_i18n_terms(web_repo_with_lang, output_path)

    assert output_path.exists()

    loaded = load_i18n_terms(output_path)
    assert loaded == result


def test_extract_i18n_terms_missing_dir(tmp_path):
    web_repo = tmp_path / "web-repo"
    web_repo.mkdir()

    result = extract_i18n_terms(web_repo)

    assert result == {"zh-CN": {}, "en-US": {}, "aligned": {}}


def test_load_i18n_terms_missing_file(tmp_path):
    result = load_i18n_terms(tmp_path / "nonexistent.json")

    assert result == {"zh-CN": {}, "en-US": {}, "aligned": {}}


def test_check_terminology_alignment_valid():
    content = "患者列表和 Patient List 都出现了。"
    i18n_terms = {
        "aligned": {
            "patient.list": {"zh": "患者列表", "en": "Patient List"},
        }
    }

    violations = check_terminology_alignment(content, i18n_terms)
    assert len(violations) == 0


def test_check_terminology_alignment_missing_english():
    content = "只有患者列表，没有英文。"
    i18n_terms = {
        "aligned": {
            "patient.list": {"zh": "患者列表", "en": "Patient List"},
        }
    }

    violations = check_terminology_alignment(content, i18n_terms)
    assert len(violations) == 1
    assert violations[0]["type"] == "terminology_mismatch"
    assert violations[0]["issue"] == "Chinese term present but English term missing"


def test_check_terminology_alignment_missing_chinese():
    content = "Only Patient List, no Chinese."
    i18n_terms = {
        "aligned": {
            "patient.list": {"zh": "患者列表", "en": "Patient List"},
        }
    }

    violations = check_terminology_alignment(content, i18n_terms)
    assert len(violations) == 1
    assert violations[0]["type"] == "terminology_mismatch"
    assert violations[0]["issue"] == "English term present but Chinese term missing"


def test_check_terminology_alignment_no_aligned_terms():
    content = "一些内容。"
    i18n_terms = {"aligned": {}}

    violations = check_terminology_alignment(content, i18n_terms)
    assert len(violations) == 0
