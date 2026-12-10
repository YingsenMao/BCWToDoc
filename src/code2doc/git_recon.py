from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from code2doc.schemas import BaselineInfo, CommitInfo, FeatureCluster


def run_git(repo_path: Path, *args: str) -> str:
    import subprocess

    result = subprocess.run(
        ["git", *args],
        cwd=repo_path,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def get_sql_migrate_versions(repo_path: Path) -> list[str]:
    sql_dir = repo_path / ".sql" / "sql_migrate"
    if not sql_dir.exists():
        return []
    versions = []
    for d in sql_dir.iterdir():
        if d.is_dir() and re.match(r"V\d+\.\d+\.\d+", d.name):
            versions.append(d.name)
    return sorted(versions)


def get_git_tags(repo_path: Path) -> list[str]:
    try:
        output = run_git(repo_path, "tag", "--sort=-creatordate")
        return [t for t in output.split("\n") if t]
    except Exception:
        return []


def get_head_sha(repo_path: Path) -> str:
    return run_git(repo_path, "rev-parse", "HEAD")


def get_package_version(repo_path: Path) -> str | None:
    pkg = repo_path / "package.json"
    if pkg.exists():
        data = json.loads(pkg.read_text())
        return data.get("version")
    return None


def detect_baseline(
    backend_path: Path | None,
    web_path: Path | None,
    admin_path: Path | None,
) -> BaselineInfo:
    backend_sha = get_head_sha(backend_path) if backend_path and backend_path.exists() else ""
    web_sha = get_head_sha(web_path) if web_path and web_path.exists() else ""
    admin_sha = get_head_sha(admin_path) if admin_path and admin_path.exists() else ""

    migrate_versions = []
    if backend_path and backend_path.exists():
        migrate_versions = get_sql_migrate_versions(backend_path)

    return BaselineInfo(
        date=datetime.now().strftime("%Y-%m-%d"),
        backend_sha=backend_sha,
        web_sha=web_sha,
        admin_sha=admin_sha,
        migrate_versions=migrate_versions,
    )


def parse_commit_line(line: str) -> CommitInfo | None:
    match = re.match(r"^(\w+)\s+(\d{4}-\d{2}-\d{2})\s+(.+)$", line)
    if not match:
        return None
    sha, date, message = match.groups()
    is_merge = message.startswith("Merge")
    is_revert = message.startswith("Revert") or message.startswith("Reapply")
    return CommitInfo(
        sha=sha,
        date=date,
        message=message,
        is_merge=is_merge,
        is_revert=is_revert,
    )


def list_commits(repo_path: Path, since: str | None = None) -> list[CommitInfo]:
    args = ["log", "--format=%h %ad %s", "--date=short"]
    if since:
        args.extend(["--since", since])
    try:
        output = run_git(repo_path, *args)
    except Exception:
        return []
    commits = []
    for line in output.split("\n"):
        if line.strip():
            c = parse_commit_line(line)
            if c:
                commits.append(c)
    return commits


def extract_commit_type(message: str) -> tuple[str, str | None]:
    match = re.match(r"^(\w+)(?:\(([^)]+)\))?:", message)
    if match:
        return match.group(1), match.group(2)
    return "other", None


INTERNAL_PATTERNS = [
    r"^chore:",
    r"^refactor:",
    r"^style:",
    r"^test:",
    r"^docs:",
    r"日志",
    r"mock",
    r"测试",
    r"环境配置",
    r"SQL 整理",
]


def is_internal_change(message: str) -> bool:
    msg_lower = message.lower()
    for pattern in INTERNAL_PATTERNS:
        if re.search(pattern, msg_lower, re.IGNORECASE):
            return True
    return False


def cluster_commits(commits: list[CommitInfo], repo_name: str) -> list[FeatureCluster]:
    clusters: dict[str, FeatureCluster] = {}
    for commit in commits:
        if commit.is_merge:
            continue
        commit_type, scope = extract_commit_type(commit.message)
        if is_internal_change(commit.message):
            continue
        key = f"{commit_type}:{scope or 'general'}"
        if key not in clusters:
            clusters[key] = FeatureCluster(
                id=key.replace(":", "_").replace("/", "_"),
                title=f"{commit_type}({scope or 'general'})",
                repo=repo_name,
            )
        clusters[key].commits.append(commit)
    return list(clusters.values())


def get_diff_summary(repo_path: Path, commit_sha: str, max_chars: int = 10000) -> str:
    try:
        output = run_git(repo_path, "show", "--stat", commit_sha)
        if len(output) > max_chars:
            return output[:max_chars] + "\n... [truncated]"
        return output
    except Exception:
        return ""
