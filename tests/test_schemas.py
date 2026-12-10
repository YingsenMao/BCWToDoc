from code2doc.schemas import (
    ArchiveManifest,
    BaselineInfo,
    FeatureCluster,
    FigureRegistry,
    FigureRegistryEntry,
    FigureRequest,
    FigureRequestKind,
    ManualPatch,
    ManualPatchAction,
    Phase,
    QAItem,
    QALayer,
    QAReport,
    SessionState,
    Severity,
    SyncReport,
    UIVerdict,
)


def test_session_state_roundtrip():
    state = SessionState(
        session_id="test-001",
        phase=Phase.BASELINE,
        config_hash="abc123",
    )
    json_str = state.model_dump_json()
    loaded = SessionState.model_validate_json(json_str)
    assert loaded.session_id == "test-001"
    assert loaded.phase == Phase.BASELINE
    assert loaded.schema_version == 1


def test_sync_report_roundtrip():
    report = SyncReport(
        baseline=BaselineInfo(
            date="2026-11-23",
            backend_sha="abc",
            web_sha="def",
            admin_sha="ghi",
        ),
        commit_counts={"backend": 10, "web": 5},
        clusters=[
            FeatureCluster(
                id="c1",
                title="Test feature",
                repo="backend",
            )
        ],
    )
    json_str = report.model_dump_json()
    loaded = SyncReport.model_validate_json(json_str)
    assert len(loaded.clusters) == 1
    assert loaded.clusters[0].title == "Test feature"


def test_ui_verdict_roundtrip():
    verdict = UIVerdict(
        cluster_id="c1",
        is_ui_change=True,
        confidence=0.95,
        affected_manual_sections=["3.3"],
        model="qwen-plus",
    )
    json_str = verdict.model_dump_json()
    loaded = UIVerdict.model_validate_json(json_str)
    assert loaded.is_ui_change is True
    assert loaded.confidence == 0.95


def test_figure_request_roundtrip():
    req = FigureRequest(
        id="fr-001",
        kind=FigureRequestKind.NEW,
        fig_id="fig-patient-list",
        caption="Patient list",
        route="/patient",
        ui_lang="zh-CN",
        width_in=4.0,
    )
    json_str = req.model_dump_json()
    loaded = FigureRequest.model_validate_json(json_str)
    assert loaded.kind == FigureRequestKind.NEW
    assert loaded.fig_id == "fig-patient-list"


def test_figure_registry_roundtrip():
    registry = FigureRegistry(
        entries={
            "fig-001": FigureRegistryEntry(
                fig_id="fig-001",
                path="manual/img/fig-001.png",
                sha256="abc123",
                caption="Test",
                ui_lang="zh-CN",
                route="/test",
            )
        }
    )
    json_str = registry.model_dump_json()
    loaded = FigureRegistry.model_validate_json(json_str)
    assert "fig-001" in loaded.entries


def test_manual_patch_roundtrip():
    patch = ManualPatch(
        section_id="3.3",
        action=ManualPatchAction.UPDATE,
        fragment_md="# Updated section\n\nNew content.",
        figures_referenced=["fig-001"],
    )
    json_str = patch.model_dump_json()
    loaded = ManualPatch.model_validate_json(json_str)
    assert loaded.action == ManualPatchAction.UPDATE


def test_qa_report_roundtrip():
    report = QAReport(
        layer=QALayer.RENDER,
        items=[
            QAItem(
                id="qa-001",
                severity=Severity.MAJOR,
                section="3.3",
                description="Missing figure width",
            )
        ],
        passed=False,
        iteration=1,
    )
    json_str = report.model_dump_json()
    loaded = QAReport.model_validate_json(json_str)
    assert len(loaded.items) == 1
    assert loaded.items[0].severity == Severity.MAJOR


def test_archive_manifest_roundtrip():
    manifest = ArchiveManifest(
        product_version="V2.1.18.0",
        manual_revision="r1",
        languages=["zh-CN"],
        prd_version="1.5",
    )
    json_str = manifest.model_dump_json()
    loaded = ArchiveManifest.model_validate_json(json_str)
    assert loaded.product_version == "V2.1.18.0"
    assert loaded.schema_version == 1
