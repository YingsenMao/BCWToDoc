from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from code2doc.schemas import ArchiveFile, ArchiveManifest, PublicationInfo


def compute_sha256(file_path: Path) -> str:
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def compute_file_sha256(file_path: Path) -> ArchiveFile:
    return ArchiveFile(
        path=str(file_path),
        sha256=compute_sha256(file_path),
        size=file_path.stat().st_size,
    )


def create_archive(
    archive_dir: Path,
    product_version: str,
    manual_revision: str,
    source_files: list[Path],
    retention_years: int = 15,
    languages: list[str] | None = None,
) -> ArchiveManifest:
    version_dir = archive_dir / f"{product_version}-{manual_revision}"
    version_dir.mkdir(parents=True, exist_ok=True)

    files = []
    for src in source_files:
        if src.exists():
            dst = version_dir / src.name
            shutil.copy2(src, dst)
            files.append(compute_file_sha256(dst))

    retention_until = datetime.now(timezone.utc) + timedelta(days=retention_years * 365)

    manifest = ArchiveManifest(
        product_version=product_version,
        manual_revision=manual_revision,
        published_at=datetime.now(timezone.utc),
        languages=languages or ["zh-CN"],
        files=files,
        retention_until=retention_until,
    )

    manifest_path = version_dir / "manifest.json"
    manifest_path.write_text(manifest.model_dump_json(indent=2))

    update_archive_index(archive_dir, manifest)

    return manifest


def update_archive_index(archive_dir: Path, manifest: ArchiveManifest):
    index_path = archive_dir / "index.json"
    index_data = {}
    if index_path.exists():
        index_data = json.loads(index_path.read_text())

    key = f"{manifest.product_version}-{manifest.manual_revision}"
    index_data[key] = {
        "product_version": manifest.product_version,
        "manual_revision": manifest.manual_revision,
        "published_at": manifest.published_at.isoformat(),
        "languages": manifest.languages,
        "files_count": len(manifest.files),
    }

    index_path.write_text(json.dumps(index_data, indent=2, ensure_ascii=False))


def list_archives(archive_dir: Path) -> list[dict]:
    index_path = archive_dir / "index.json"
    if not index_path.exists():
        return []
    return list(json.loads(index_path.read_text()).values())


def verify_archive(archive_dir: Path, version_key: str) -> tuple[bool, list[str]]:
    version_dir = archive_dir / version_key
    manifest_path = version_dir / "manifest.json"

    if not manifest_path.exists():
        return False, [f"Manifest not found: {manifest_path}"]

    manifest = ArchiveManifest.model_validate_json(manifest_path.read_text())
    errors = []

    for file_info in manifest.files:
        file_path = Path(file_info.path)
        if not file_path.exists():
            errors.append(f"File missing: {file_path}")
            continue
        actual_sha = compute_sha256(file_path)
        if actual_sha != file_info.sha256:
            errors.append(f"SHA256 mismatch: {file_path}")

    return len(errors) == 0, errors


def publish_archive(
    archive_dir: Path, version_key: str, url: str, channel: str = "website"
) -> ArchiveManifest:
    version_dir = archive_dir / version_key
    manifest_path = version_dir / "manifest.json"

    if not manifest_path.exists():
        raise FileNotFoundError(f"Archive not found: {version_key}")

    manifest = ArchiveManifest.model_validate_json(manifest_path.read_text())
    manifest.publication = PublicationInfo(
        url=url, date=datetime.now(timezone.utc), channel=channel
    )

    manifest_path.write_text(manifest.model_dump_json(indent=2))

    print(f"[Art.5(8)] 版本 {version_key} 已发布至 {url}")
    print("[Art.5(12)] 请确保已通知下载过此版本的用户有关更新信息")

    return manifest
