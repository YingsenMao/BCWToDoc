from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from code2doc.llm_gateway import LLMGateway
from code2doc.prompt_assembler import PromptAssembler
from code2doc.schemas import FeatureCluster


async def fact_self_check(
    cluster: FeatureCluster,
    research_result: dict[str, Any],
    repo_path: Path,
    llm_gateway: LLMGateway,
    prompt_assembler: PromptAssembler,
) -> dict[str, Any]:
    """Perform fact self-check on research results.

    Verifies:
    - Permission three-source check (route guards, component visibility, backend annotations)
    - Entry point liveness (function exists ≠ entry alive)
    - Revert detection
    - Enum values

    Args:
        cluster: Feature cluster
        research_result: Research worker output
        repo_path: Repository path
        llm_gateway: LLM gateway
        prompt_assembler: Prompt assembler

    Returns:
        Dict with verified conclusions and code citations
    """
    context = {
        "cluster": f"ID: {cluster.id}\nTitle: {cluster.title}",
        "research_result": str(research_result),
    }

    user_task = """Verify the following research results against the code:
1. Permission matrix: Check route guards, component v-if, backend @PreAuthorize
2. Entry point liveness: Verify functions are actually called (not dead code)
3. Revert detection: Check if features were reverted
4. Enum values: Verify current enum values in code

For each fact, provide:
- Code citation (file:line)
- Confidence: verified/uncertain/failed
- If uncertain, mark as [待确认]

Output JSON format:
{
    "verified": [{"fact": "...", "citation": "file:line", "confidence": "verified"}],
    "uncertain": [{"fact": "...", "reason": "..."}],
    "failed": [{"fact": "...", "reason": "..."}]
}"""

    messages = prompt_assembler.assemble(
        system_role="You are a code verification specialist.",
        playbook_name="sync_playbook",
        context=context,
        user_task=user_task,
    )

    try:
        result = await llm_gateway.chat_json(messages, strength="strong")
        return result
    except Exception as e:
        return {
            "verified": [],
            "uncertain": [{"fact": "All facts", "reason": f"Verification failed: {e}"}],
            "failed": [],
        }


def create_snapshot(session_dir: Path, file_path: Path) -> Path:
    """Create a snapshot of a file before editing.

    Args:
        session_dir: Session directory
        file_path: File to snapshot

    Returns:
        Path to snapshot file
    """
    snapshots_dir = session_dir / "snapshots"
    snapshots_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    snapshot_name = f"{file_path.stem}_{timestamp}{file_path.suffix}"
    snapshot_path = snapshots_dir / snapshot_name

    if file_path.exists():
        shutil.copy2(file_path, snapshot_path)

    return snapshot_path


def list_snapshots(session_dir: Path) -> list[Path]:
    """List all snapshots for a session."""
    snapshots_dir = session_dir / "snapshots"
    if not snapshots_dir.exists():
        return []
    return sorted(snapshots_dir.iterdir(), reverse=True)


def rollback_file(session_dir: Path, file_path: Path, snapshot_index: int = 0) -> bool:
    """Rollback a file to a previous snapshot.

    Args:
        session_dir: Session directory
        file_path: File to rollback
        snapshot_index: Snapshot index (0 = most recent)

    Returns:
        True if rollback successful
    """
    snapshots = list_snapshots(session_dir)
    if snapshot_index >= len(snapshots):
        return False

    snapshot_path = snapshots[snapshot_index]
    shutil.copy2(snapshot_path, file_path)
    return True


def update_version_header(prd_path: Path, new_version: str, baseline_date: str):
    """Update PRD version header and changelog.

    Args:
        prd_path: Path to PRD.md
        new_version: New version string
        baseline_date: Baseline date for changelog
    """
    if not prd_path.exists():
        return

    content = prd_path.read_text(encoding="utf-8")

    # Update version header
    version_pattern = r"(版本[：:]\s*)(\d+\.\d+(?:\.\d+)?)"
    content = re.sub(version_pattern, f"\\g<1>{new_version}", content, count=1)

    # Update baseline date
    date_pattern = r"(基线日期[：:]\s*)(\d{4}-\d{2}-\d{2})"
    content = re.sub(date_pattern, f"\\g<1>{baseline_date}", content, count=1)

    prd_path.write_text(content, encoding="utf-8")


def edit_section_with_anchor(
    prd_path: Path,
    anchor_text: str,
    new_content: str,
) -> bool:
    """Edit a PRD section using unique anchor text.

    Args:
        prd_path: Path to PRD.md
        anchor_text: Unique anchor text to locate section
        new_content: New content for the section

    Returns:
        True if edit successful, False if anchor not unique
    """
    if not prd_path.exists():
        return False

    content = prd_path.read_text(encoding="utf-8")

    # Count occurrences of anchor
    count = content.count(anchor_text)
    if count != 1:
        return False  # Anchor not unique

    # Find section boundaries
    anchor_pos = content.find(anchor_text)

    # Find next heading after anchor
    heading_pattern = re.compile(r"^#+\s+", re.MULTILINE)
    next_heading = heading_pattern.search(content, anchor_pos + len(anchor_text))

    if next_heading:
        # Replace content between anchor and next heading
        new_content_full = (
            content[:anchor_pos] + new_content + "\n\n" + content[next_heading.start() :]
        )
    else:
        # Anchor is in last section
        new_content_full = content[:anchor_pos] + new_content

    prd_path.write_text(new_content_full, encoding="utf-8")
    return True
