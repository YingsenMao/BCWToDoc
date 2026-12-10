import pytest

from code2doc.archive import (
    compute_sha256,
    create_archive,
    list_archives,
    publish_archive,
    verify_archive,
)


@pytest.fixture
def archive_workspace(tmp_path):
    archive_dir = tmp_path / "archive"
    archive_dir.mkdir()

    source_dir = tmp_path / "source"
    source_dir.mkdir()

    (source_dir / "manual.pdf").write_bytes(b"PDF content here")
    (source_dir / "source.md").write_text("# Manual\n\nContent here")

    return archive_dir, source_dir


def test_compute_sha256(tmp_path):
    test_file = tmp_path / "test.txt"
    test_file.write_text("hello world")
    sha = compute_sha256(test_file)
    assert len(sha) == 64
    assert sha == "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"


def test_create_archive(archive_workspace):
    archive_dir, source_dir = archive_workspace

    manifest = create_archive(
        archive_dir=archive_dir,
        product_version="V2.1.18.0",
        manual_revision="r1",
        source_files=[source_dir / "manual.pdf", source_dir / "source.md"],
        retention_years=15,
        languages=["zh-CN", "en-US"],
    )

    assert manifest.product_version == "V2.1.18.0"
    assert manifest.manual_revision == "r1"
    assert manifest.languages == ["zh-CN", "en-US"]
    assert len(manifest.files) == 2
    assert manifest.retention_until is not None

    version_dir = archive_dir / "V2.1.18.0-r1"
    assert version_dir.exists()
    assert (version_dir / "manifest.json").exists()
    assert (version_dir / "manual.pdf").exists()
    assert (version_dir / "source.md").exists()

    index_path = archive_dir / "index.json"
    assert index_path.exists()


def test_list_archives(archive_workspace):
    archive_dir, source_dir = archive_workspace

    create_archive(
        archive_dir=archive_dir,
        product_version="V2.1.17.0",
        manual_revision="r1",
        source_files=[source_dir / "manual.pdf"],
    )

    create_archive(
        archive_dir=archive_dir,
        product_version="V2.1.18.0",
        manual_revision="r1",
        source_files=[source_dir / "manual.pdf"],
    )

    archives = list_archives(archive_dir)
    assert len(archives) == 2
    versions = {a["product_version"] for a in archives}
    assert versions == {"V2.1.17.0", "V2.1.18.0"}


def test_verify_archive_valid(archive_workspace):
    archive_dir, source_dir = archive_workspace

    create_archive(
        archive_dir=archive_dir,
        product_version="V2.1.18.0",
        manual_revision="r1",
        source_files=[source_dir / "manual.pdf"],
    )

    valid, errors = verify_archive(archive_dir, "V2.1.18.0-r1")
    assert valid is True
    assert errors == []


def test_verify_archive_missing_file(archive_workspace):
    archive_dir, source_dir = archive_workspace

    create_archive(
        archive_dir=archive_dir,
        product_version="V2.1.18.0",
        manual_revision="r1",
        source_files=[source_dir / "manual.pdf"],
    )

    version_dir = archive_dir / "V2.1.18.0-r1"
    (version_dir / "manual.pdf").unlink()

    valid, errors = verify_archive(archive_dir, "V2.1.18.0-r1")
    assert valid is False
    assert len(errors) == 1
    assert "File missing" in errors[0]


def test_verify_archive_corrupted(archive_workspace):
    archive_dir, source_dir = archive_workspace

    create_archive(
        archive_dir=archive_dir,
        product_version="V2.1.18.0",
        manual_revision="r1",
        source_files=[source_dir / "manual.pdf"],
    )

    version_dir = archive_dir / "V2.1.18.0-r1"
    (version_dir / "manual.pdf").write_bytes(b"corrupted")

    valid, errors = verify_archive(archive_dir, "V2.1.18.0-r1")
    assert valid is False
    assert len(errors) == 1
    assert "SHA256 mismatch" in errors[0]


def test_publish_archive(archive_workspace, capsys):
    archive_dir, source_dir = archive_workspace

    create_archive(
        archive_dir=archive_dir,
        product_version="V2.1.18.0",
        manual_revision="r1",
        source_files=[source_dir / "manual.pdf"],
    )

    manifest = publish_archive(
        archive_dir=archive_dir,
        version_key="V2.1.18.0-r1",
        url="https://example.com/manuals/V2.1.18.0-r1",
        channel="website",
    )

    assert manifest.publication.url == "https://example.com/manuals/V2.1.18.0-r1"
    assert manifest.publication.channel == "website"

    captured = capsys.readouterr()
    assert "Art.5(8)" in captured.out
    assert "Art.5(12)" in captured.out


def test_publish_archive_not_found(archive_workspace):
    archive_dir, _ = archive_workspace

    with pytest.raises(FileNotFoundError):
        publish_archive(
            archive_dir=archive_dir,
            version_key="V9.9.9-r1",
            url="https://example.com/manuals",
        )
