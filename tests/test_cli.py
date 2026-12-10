import subprocess

from code2doc import __version__


def test_version():
    assert __version__ == "0.1.0"


def test_init_creates_workspace(tmp_path):
    result = subprocess.run(
        ["code2doc", "init", "--workspace", str(tmp_path)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert (tmp_path / "config.yaml").exists()
    assert (tmp_path / "manual" / "img").is_dir()
    assert (tmp_path / "figures" / "inbox").is_dir()
    assert (tmp_path / "sessions").is_dir()
    assert (tmp_path / "archive").is_dir()
    assert (tmp_path / "reports").is_dir()
    assert (tmp_path / "knowledge").is_dir()


def test_init_idempotent(tmp_path):
    subprocess.run(["code2doc", "init", "--workspace", str(tmp_path)], check=True)
    config_mtime = (tmp_path / "config.yaml").stat().st_mtime
    subprocess.run(["code2doc", "init", "--workspace", str(tmp_path)], check=True)
    assert (tmp_path / "config.yaml").stat().st_mtime == config_mtime
