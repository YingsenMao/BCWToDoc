from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from code2doc.schemas import (
    FigureRegistry,
    FigureRegistryEntry,
    FigureRequest,
    FigureRequestEvidence,
    FigureRequestKind,
    FigureRequestStatus,
    UIVerdict,
)


def compute_sha256(file_path: Path) -> str:
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


class FigureRegistryManager:
    def __init__(self, registry_path: Path, lib_dir: Path, inbox_dir: Path):
        self.registry_path = registry_path
        self.lib_dir = lib_dir
        self.inbox_dir = inbox_dir
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)
        self.lib_dir.mkdir(parents=True, exist_ok=True)
        self.inbox_dir.mkdir(parents=True, exist_ok=True)

    def load_registry(self) -> FigureRegistry:
        if not self.registry_path.exists():
            return FigureRegistry()
        with open(self.registry_path, encoding="utf-8") as f:
            data = json.load(f)
        return FigureRegistry(**data)

    def save_registry(self, registry: FigureRegistry):
        temp_path = self.registry_path.with_suffix(".tmp")
        with open(temp_path, "w", encoding="utf-8") as f:
            f.write(registry.model_dump_json(indent=2))
        temp_path.replace(self.registry_path)

    def ingest(
        self,
        inbox_file: Path,
        fig_id: str,
        lang: str,
        route: str,
        width_in: float = 4.0,
        min_dpi: int = 150,
    ) -> tuple[bool, str, FigureRegistryEntry | None]:
        if not inbox_file.exists():
            return False, f"File not found: {inbox_file}", None

        if inbox_file.suffix.lower() != ".png":
            return False, "File must be PNG format", None

        try:
            with Image.open(inbox_file) as img:
                width_px, height_px = img.size
        except Exception as e:
            return False, f"Invalid image: {e}", None

        min_width_px = int(width_in * min_dpi)
        if width_px < min_width_px:
            msg = f"Image width {width_px}px < required {min_width_px}px "
            msg += f"({width_in}in @ {min_dpi}dpi)"
            return False, msg, None

        registry = self.load_registry()
        sha = compute_sha256(inbox_file)

        for entry in registry.entries.values():
            if entry.sha256 == sha:
                return (
                    False,
                    f"Duplicate image detected. Similar to existing figure: {entry.fig_id}",
                    None,
                )

        target_path = self.lib_dir / f"{fig_id}.png"
        shutil.move(str(inbox_file), str(target_path))

        entry = FigureRegistryEntry(
            fig_id=fig_id,
            path=str(target_path),
            sha256=sha,
            caption=fig_id,
            ui_lang=lang,
            route=route,
            ui_version="",
            captured_at=datetime.now(timezone.utc),
            captured_by="manual",
            status="active",
            width_in=width_in,
        )

        registry.entries[fig_id] = entry
        self.save_registry(registry)

        return True, "Figure ingested successfully", entry

    def list_figures(self, status: str | None = None) -> list[FigureRegistryEntry]:
        registry = self.load_registry()
        entries = list(registry.entries.values())
        if status:
            entries = [e for e in entries if e.status == status]
        return entries

    def show_figure(self, fig_id: str) -> FigureRegistryEntry | None:
        registry = self.load_registry()
        return registry.entries.get(fig_id)

    def mark_stale(self, fig_id: str):
        registry = self.load_registry()
        if fig_id in registry.entries:
            registry.entries[fig_id].status = "stale"
            self.save_registry(registry)

    def delete_figure(self, fig_id: str) -> bool:
        registry = self.load_registry()
        if fig_id not in registry.entries:
            return False

        entry = registry.entries[fig_id]
        file_path = Path(entry.path)
        if file_path.exists():
            file_path.unlink()

        del registry.entries[fig_id]
        self.save_registry(registry)
        return True

    def check_freshness(self, repo_path: Path, fig_id: str) -> bool:
        registry = self.load_registry()
        entry = registry.entries.get(fig_id)
        if not entry:
            return False

        if not entry.components:
            return True

        for component in entry.components:
            component_path = repo_path / component
            if component_path.exists():
                result = subprocess.run(
                    ["git", "log", "-1", "--format=%ct", str(component_path)],
                    cwd=repo_path,
                    capture_output=True,
                    text=True,
                )
                if result.returncode == 0 and result.stdout.strip():
                    last_change_ts = int(result.stdout.strip())
                    last_change_dt = datetime.fromtimestamp(last_change_ts, timezone.utc)
                    if last_change_dt > entry.captured_at:
                        return False

        return True


def generate_figure_requests(
    verdicts: list[UIVerdict],
    registry_manager: FigureRegistryManager,
) -> list[FigureRequest]:
    requests = []
    registry = registry_manager.load_registry()

    for verdict in verdicts:
        if not verdict.is_ui_change:
            continue

        for fig_evidence in verdict.figure_evidence:
            route_part = fig_evidence.route.replace("/", "-").strip("-")
            fig_id = f"fig-{route_part}-{fig_evidence.component}"

            existing = registry.entries.get(fig_id)
            if not existing:
                requests.append(
                    FigureRequest(
                        id=f"fr-{len(requests) + 1:03d}",
                        kind=FigureRequestKind.NEW,
                        fig_id=fig_id,
                        caption=fig_evidence.component,
                        route=fig_evidence.route,
                        ui_lang="zh-CN",
                        width_in=4.0,
                        evidence=[
                            FigureRequestEvidence(
                                commit=fig_evidence.commit,
                                component=fig_evidence.component,
                                change="New UI component",
                            )
                        ],
                        status=FigureRequestStatus.OPEN,
                    )
                )
            else:
                is_fresh = registry_manager.check_freshness(Path("."), fig_id)
                if not is_fresh:
                    requests.append(
                        FigureRequest(
                            id=f"fr-{len(requests) + 1:03d}",
                            kind=FigureRequestKind.UPDATE,
                            fig_id=fig_id,
                            caption=existing.caption,
                            route=fig_evidence.route,
                            ui_lang=existing.ui_lang,
                            width_in=existing.width_in,
                            evidence=[
                                FigureRequestEvidence(
                                    commit=fig_evidence.commit,
                                    component=fig_evidence.component,
                                    change="UI component updated",
                                )
                            ],
                            old_fig_path=existing.path,
                            status=FigureRequestStatus.OPEN,
                        )
                    )

    return requests


def render_figure_requests_md(requests: list[FigureRequest], output_path: Path):
    lines = [
        "# Figure Requests",
        "",
        f"> Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## Summary",
        "",
        f"- Total requests: {len(requests)}",
        f"- New: {len([r for r in requests if r.kind == FigureRequestKind.NEW])}",
        f"- Update: {len([r for r in requests if r.kind == FigureRequestKind.UPDATE])}",
        f"- Delete: {len([r for r in requests if r.kind == FigureRequestKind.DELETE])}",
        "",
    ]

    for req in requests:
        lines.extend(
            [
                f"### {req.id}: {req.kind.value.upper()}",
                "",
                f"- **Figure ID**: {req.fig_id}",
                f"- **Route**: {req.route}",
                f"- **Language**: {req.ui_lang}",
                f"- **Width**: {req.width_in}in",
                f"- **Status**: {req.status.value}",
            ]
        )
        if req.evidence:
            lines.append("- **Evidence**:")
            for ev in req.evidence:
                lines.append(f"  - Component: {ev.component}, Commit: {ev.commit[:8]}")
        lines.append("")

    output_path.write_text("\n".join(lines), encoding="utf-8")
