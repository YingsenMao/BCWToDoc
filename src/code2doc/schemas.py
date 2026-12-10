from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class Phase(str, Enum):
    BASELINE = "baseline"
    INVENTORY = "inventory"
    CLUSTER = "cluster"
    RESEARCH = "research"
    SELF_CHECK = "self_check"
    PRD_UPDATE = "prd_update"
    PRD_CONSISTENCY = "prd_consistency"
    GATE_PRD = "gate_prd"
    UI_JUDGE = "ui_judge"
    FIGURES_PLAN = "figures_plan"
    FIGURES_INGEST = "figures_ingest"
    FIGURES_DELETE = "figures_delete"
    MANUAL_UPDATE = "manual_update"
    BUILD = "build"
    QA = "qa"
    GATE_RELEASE = "gate_release"
    ARCHIVE = "archive"
    REPORT = "report"
    DONE = "done"
    PAUSED_GATE = "paused_gate"
    FAILED = "failed"


class GateStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class GateRecord(BaseModel):
    status: GateStatus = GateStatus.PENDING
    note: str = ""
    round: int = 0
    decided_at: datetime | None = None


class BaselineInfo(BaseModel):
    date: str
    backend_sha: str
    web_sha: str
    admin_sha: str
    migrate_versions: list[str] = Field(default_factory=list)


class SessionState(BaseModel):
    schema_version: int = 1
    session_id: str
    phase: Phase = Phase.BASELINE
    baseline: BaselineInfo | None = None
    gates: dict[str, GateRecord] = Field(default_factory=dict)
    artifacts: dict[str, str] = Field(default_factory=dict)
    iteration: int = 0
    config_hash: str = ""
    prompts_commit: str = ""
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class CommitInfo(BaseModel):
    sha: str
    date: str
    message: str
    is_merge: bool = False
    is_revert: bool = False


class ClusterScope(str, Enum):
    USER_VISIBLE = "user_visible"
    INTERNAL = "internal"


class FeatureCluster(BaseModel):
    id: str
    title: str
    repo: str
    commits: list[CommitInfo] = Field(default_factory=list)
    scope: ClusterScope = ClusterScope.USER_VISIBLE
    apis: list[str] = Field(default_factory=list)
    models: list[str] = Field(default_factory=list)
    rules: list[str] = Field(default_factory=list)
    components: list[str] = Field(default_factory=list)


class SyncReport(BaseModel):
    schema_version: int = 1
    baseline: BaselineInfo
    commit_counts: dict[str, int] = Field(default_factory=dict)
    clusters: list[FeatureCluster] = Field(default_factory=list)
    reverted: list[str] = Field(default_factory=list)
    pending_confirm: list[str] = Field(default_factory=list)
    high_risk: list[str] = Field(default_factory=list)


class EvidenceKind(str, Enum):
    VIEW = "view"
    COMPONENT = "component"
    LANG = "lang"
    ROUTER = "router"
    STYLE = "style"


class EvidenceItem(BaseModel):
    file: str
    kind: EvidenceKind
    summary: str


class FigureEvidence(BaseModel):
    route: str
    component: str
    i18n_keys: list[str] = Field(default_factory=list)
    commit: str


class UIVerdict(BaseModel):
    schema_version: int = 1
    cluster_id: str
    is_ui_change: bool
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    affected_manual_sections: list[str] = Field(default_factory=list)
    figure_evidence: list[FigureEvidence] = Field(default_factory=list)
    model: str = ""


class FigureRequestKind(str, Enum):
    NEW = "new"
    UPDATE = "update"
    DELETE = "delete"


class FigureRequestStatus(str, Enum):
    OPEN = "open"
    FULFILLED = "fulfilled"
    WAIVED = "waived"


class FigureRequestEvidence(BaseModel):
    commit: str
    component: str
    change: str


class FigureRequest(BaseModel):
    schema_version: int = 1
    id: str
    kind: FigureRequestKind
    fig_id: str
    caption: str
    route: str
    preconditions: list[str] = Field(default_factory=list)
    ui_lang: str
    width_in: float
    evidence: list[FigureRequestEvidence] = Field(default_factory=list)
    old_fig_path: str | None = None
    reason: str | None = None
    status: FigureRequestStatus = FigureRequestStatus.OPEN


class FigureRegistryEntry(BaseModel):
    schema_version: int = 1
    fig_id: str
    path: str
    sha256: str
    caption: str
    ui_lang: str
    route: str
    components: list[str] = Field(default_factory=list)
    i18n_keys: list[str] = Field(default_factory=list)
    state_sig: str = ""
    ui_version: str = ""
    captured_at: datetime = Field(default_factory=datetime.now)
    captured_by: str = ""
    status: Literal["active", "stale"] = "active"
    used_by: list[str] = Field(default_factory=list)
    width_in: float = 0.0


class FigureRegistry(BaseModel):
    schema_version: int = 1
    entries: dict[str, FigureRegistryEntry] = Field(default_factory=dict)


class ManualPatchAction(str, Enum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"


class ManualPatch(BaseModel):
    schema_version: int = 1
    section_id: str
    action: ManualPatchAction
    fragment_md: str = ""
    figures_referenced: list[str] = Field(default_factory=list)
    conventions_checks: list[str] = Field(default_factory=list)
    lang: str = "zh-CN"


class QALayer(str, Enum):
    PRD_CONSISTENCY = "prd_consistency"
    RENDER = "render"
    REGULATORY = "regulatory"
    MATRIX = "matrix"


class Severity(str, Enum):
    CRITICAL = "critical"
    MAJOR = "major"
    MINOR = "minor"


class QAItem(BaseModel):
    id: str
    severity: Severity
    section: str
    description: str
    evidence: str = ""
    fix_hint: str = ""


class QAReport(BaseModel):
    schema_version: int = 1
    layer: QALayer
    items: list[QAItem] = Field(default_factory=list)
    passed: bool = False
    iteration: int = 0


class ArchiveFile(BaseModel):
    path: str
    sha256: str
    size: int


class PublicationInfo(BaseModel):
    url: str = ""
    date: datetime | None = None
    channel: str = ""


class ArchiveManifest(BaseModel):
    schema_version: int = 1
    product_version: str
    manual_revision: str
    published_at: datetime = Field(default_factory=datetime.now)
    languages: list[str] = Field(default_factory=list)
    files: list[ArchiveFile] = Field(default_factory=list)
    prd_version: str = ""
    baseline_shas: dict[str, str] = Field(default_factory=dict)
    change_summary: str = ""
    regulation_refs: list[str] = Field(default_factory=list)
    retention_until: datetime | None = None
    publication: PublicationInfo = Field(default_factory=PublicationInfo)
