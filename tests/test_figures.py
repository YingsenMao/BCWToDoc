from pathlib import Path

import pytest
from PIL import Image

from code2doc.figures import (
    FigureRegistryManager,
    generate_figure_requests,
    render_figure_requests_md,
)
from code2doc.schemas import (
    EvidenceItem,
    EvidenceKind,
    FigureEvidence,
    FigureRequestKind,
    UIVerdict,
)


@pytest.fixture
def figure_workspace(tmp_path):
    registry_path = tmp_path / "figures" / "index.json"
    lib_dir = tmp_path / "figures" / "lib"
    inbox_dir = tmp_path / "figures" / "inbox"
    manager = FigureRegistryManager(registry_path, lib_dir, inbox_dir)
    return manager, tmp_path


def create_test_image(path: Path, width: int = 800, height: int = 600):
    img = Image.new("RGB", (width, height), color="red")
    img.save(str(path))


def test_ingest_valid_image(figure_workspace):
    manager, tmp_path = figure_workspace
    test_img = tmp_path / "test.png"
    create_test_image(test_img, width=800)

    success, msg, entry = manager.ingest(
        test_img, fig_id="fig-test", lang="zh-CN", route="/test", width_in=4.0, min_dpi=150
    )

    assert success is True
    assert entry is not None
    assert entry.fig_id == "fig-test"
    assert entry.ui_lang == "zh-CN"
    assert (manager.lib_dir / "fig-test.png").exists()


def test_ingest_invalid_format(figure_workspace):
    manager, tmp_path = figure_workspace
    test_file = tmp_path / "test.txt"
    test_file.write_text("not an image")

    success, msg, entry = manager.ingest(test_file, fig_id="fig-test", lang="zh-CN", route="/test")

    assert success is False
    assert "PNG" in msg


def test_ingest_too_small(figure_workspace):
    manager, tmp_path = figure_workspace
    test_img = tmp_path / "test.png"
    create_test_image(test_img, width=100)

    success, msg, entry = manager.ingest(
        test_img, fig_id="fig-test", lang="zh-CN", route="/test", width_in=4.0, min_dpi=150
    )

    assert success is False
    assert "width" in msg.lower()


def test_ingest_duplicate(figure_workspace):
    manager, tmp_path = figure_workspace
    test_img1 = tmp_path / "test1.png"
    test_img2 = tmp_path / "test2.png"
    create_test_image(test_img1, width=800)
    create_test_image(test_img2, width=800)

    manager.ingest(test_img1, fig_id="fig-1", lang="zh-CN", route="/test1")
    success, msg, entry = manager.ingest(test_img2, fig_id="fig-2", lang="zh-CN", route="/test2")

    assert success is False
    assert "Duplicate" in msg


def test_list_figures(figure_workspace):
    manager, tmp_path = figure_workspace
    test_img = tmp_path / "test.png"
    create_test_image(test_img, width=800)

    manager.ingest(test_img, fig_id="fig-1", lang="zh-CN", route="/test1")

    figures = manager.list_figures()
    assert len(figures) == 1
    assert figures[0].fig_id == "fig-1"


def test_show_figure(figure_workspace):
    manager, tmp_path = figure_workspace
    test_img = tmp_path / "test.png"
    create_test_image(test_img, width=800)

    manager.ingest(test_img, fig_id="fig-1", lang="zh-CN", route="/test1")

    entry = manager.show_figure("fig-1")
    assert entry is not None
    assert entry.fig_id == "fig-1"


def test_mark_stale(figure_workspace):
    manager, tmp_path = figure_workspace
    test_img = tmp_path / "test.png"
    create_test_image(test_img, width=800)

    manager.ingest(test_img, fig_id="fig-1", lang="zh-CN", route="/test1")
    manager.mark_stale("fig-1")

    entry = manager.show_figure("fig-1")
    assert entry.status == "stale"


def test_delete_figure(figure_workspace):
    manager, tmp_path = figure_workspace
    test_img = tmp_path / "test.png"
    create_test_image(test_img, width=800)

    manager.ingest(test_img, fig_id="fig-1", lang="zh-CN", route="/test1")
    success = manager.delete_figure("fig-1")

    assert success is True
    assert manager.show_figure("fig-1") is None
    assert not (manager.lib_dir / "fig-1.png").exists()


def test_generate_figure_requests(figure_workspace):
    manager, tmp_path = figure_workspace

    verdicts = [
        UIVerdict(
            cluster_id="feat_patient",
            is_ui_change=True,
            confidence=0.95,
            evidence=[
                EvidenceItem(
                    file="src/views/patient/List.vue",
                    kind=EvidenceKind.VIEW,
                    summary="Added filter",
                )
            ],
            affected_manual_sections=["3.3"],
            figure_evidence=[
                FigureEvidence(
                    route="/patient",
                    component="PatientList",
                    i18n_keys=["patient.list"],
                    commit="abc123",
                )
            ],
            model="qwen-plus",
        )
    ]

    requests = generate_figure_requests(verdicts, manager)
    assert len(requests) == 1
    assert requests[0].kind == FigureRequestKind.NEW
    assert "patient" in requests[0].fig_id


def test_render_figure_requests_md(figure_workspace, tmp_path):
    manager, _ = figure_workspace

    verdicts = [
        UIVerdict(
            cluster_id="feat_patient",
            is_ui_change=True,
            confidence=0.95,
            evidence=[],
            affected_manual_sections=["3.3"],
            figure_evidence=[
                FigureEvidence(
                    route="/patient",
                    component="PatientList",
                    commit="abc123",
                )
            ],
            model="qwen-plus",
        )
    ]

    requests = generate_figure_requests(verdicts, manager)
    output_path = tmp_path / "figure-requests.md"
    render_figure_requests_md(requests, output_path)

    content = output_path.read_text()
    assert "Figure Requests" in content
    assert "NEW" in content
    assert "PatientList" in content
