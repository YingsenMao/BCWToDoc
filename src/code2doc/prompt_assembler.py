from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path
from typing import Any


class PromptAssembler:
    def __init__(self, prompts_dir: Path):
        self.prompts_dir = prompts_dir
        if not prompts_dir.exists():
            raise FileNotFoundError(f"Prompts directory not found: {prompts_dir}")

    def _load_playbook(self, playbook_name: str) -> str:
        playbook_path = self.prompts_dir / f"{playbook_name}.md"
        if not playbook_path.exists():
            raise FileNotFoundError(f"Playbook not found: {playbook_path}")
        return playbook_path.read_text(encoding="utf-8")

    def get_prompts_commit(self) -> str:
        try:
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=self.prompts_dir.parent,
                capture_output=True,
                text=True,
                check=True,
            )
            return result.stdout.strip()
        except Exception:
            return "unknown"

    def assemble(
        self,
        system_role: str,
        playbook_name: str,
        context: dict[str, Any],
        user_task: str,
        output_schema: str | None = None,
    ) -> list[dict[str, str]]:
        playbook_content = self._load_playbook(playbook_name)

        system_msg = f"""# Role
{system_role}

# Playbook
{playbook_content}

# Hard Constraints
- Follow the playbook exactly.
- If information is missing or uncertain, mark as [待确认].
- Use terminology from the glossary consistently.
- Never guess or hallucinate facts."""

        context_parts = []
        for key, value in context.items():
            if isinstance(value, list):
                context_parts.append(f"## {key}\n" + "\n".join(str(v) for v in value))
            else:
                context_parts.append(f"## {key}\n{value}")
        context_msg = "\n\n".join(context_parts) if context_parts else "No additional context."

        user_msg = f"# Task\n{user_task}"
        if output_schema:
            user_msg += f"\n\n# Output Schema\n```json\n{output_schema}\n```"

        return [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": f"# Context\n{context_msg}\n\n{user_msg}"},
        ]

    def compute_hash(self) -> str:
        hasher = hashlib.sha256()
        for playbook_file in sorted(self.prompts_dir.glob("*.md")):
            hasher.update(playbook_file.read_bytes())
        return hasher.hexdigest()[:16]
