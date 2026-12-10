import subprocess
from datetime import datetime

import pytest

from code2doc.git_recon import (
    cluster_commits,
    detect_baseline,
    extract_commit_type,
    get_diff_summary,
    get_head_sha,
    get_sql_migrate_versions,
    is_internal_change,
    list_commits,
    parse_commit_line,
)


@pytest.fixture
def fixture_repo(tmp_path):
    repo = tmp_path / "test-repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@test.com"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test"],
        cwd=repo,
        check=True,
        capture_output=True,
    )

    (repo / "file1.txt").write_text("initial")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "feat: initial commit"],
        cwd=repo,
        check=True,
        capture_output=True,
    )

    (repo / "file2.txt").write_text("feature")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "feat(patient): add patient list"],
        cwd=repo,
        check=True,
        capture_output=True,
    )

    (repo / "file3.txt").write_text("fix")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "fix(device): fix device binding"],
        cwd=repo,
        check=True,
        capture_output=True,
    )

    (repo / "file4.txt").write_text("chore")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "chore: update logs"],
        cwd=repo,
        check=True,
        capture_output=True,
    )

    return repo


def test_get_head_sha(fixture_repo):
    sha = get_head_sha(fixture_repo)
    assert len(sha) == 40


def test_list_commits(fixture_repo):
    commits = list_commits(fixture_repo)
    assert len(commits) == 4
    assert commits[0].message == "chore: update logs"
    assert commits[1].message == "fix(device): fix device binding"


def test_list_commits_since(fixture_repo):
    commits = list_commits(fixture_repo, since="1 day ago")
    assert len(commits) == 4


def test_parse_commit_line():
    line = "abc1234 2026-12-09 feat(patient): add list"
    commit = parse_commit_line(line)
    assert commit is not None
    assert commit.sha == "abc1234"
    assert commit.date == "2026-12-09"
    assert commit.message == "feat(patient): add list"


def test_extract_commit_type():
    assert extract_commit_type("feat(patient): add list") == ("feat", "patient")
    assert extract_commit_type("fix: bug") == ("fix", None)
    assert extract_commit_type("random message") == ("other", None)


def test_is_internal_change():
    assert is_internal_change("chore: update") is True
    assert is_internal_change("refactor: clean up") is True
    assert is_internal_change("feat: new feature") is False
    assert is_internal_change("fix: 修复日志") is True


def test_cluster_commits(fixture_repo):
    commits = list_commits(fixture_repo)
    clusters = cluster_commits(commits, "test-repo")
    assert len(clusters) == 3
    cluster_ids = {c.id for c in clusters}
    assert "feat_patient" in cluster_ids
    assert "feat_general" in cluster_ids
    assert "fix_device" in cluster_ids


def test_detect_baseline(fixture_repo):
    baseline = detect_baseline(fixture_repo, None, None)
    assert baseline.backend_sha == get_head_sha(fixture_repo)
    assert baseline.date == datetime.now().strftime("%Y-%m-%d")


def test_get_sql_migrate_versions(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    sql_dir = repo / ".sql" / "sql_migrate"
    sql_dir.mkdir(parents=True)
    (sql_dir / "V2.1.15").mkdir()
    (sql_dir / "V2.1.16").mkdir()
    (sql_dir / "not-a-version").mkdir()

    versions = get_sql_migrate_versions(repo)
    assert versions == ["V2.1.15", "V2.1.16"]


def test_get_diff_summary(fixture_repo):
    commits = list_commits(fixture_repo)
    summary = get_diff_summary(fixture_repo, commits[0].sha)
    assert "file4.txt" in summary
