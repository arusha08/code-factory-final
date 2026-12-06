"""Reference solution generator (B9): generates reference.patch per task against Click 8.5.1.

Uses targeted search-and-replace hunks on focused file excerpts so large files
never exceed token budgets, then runs `git diff` to produce `reference.patch`
and resets `data/repository/click` cleanly.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from pydantic import BaseModel, Field

from task_factory.utils.llm_client import LLMClient

TASKS_ROOT = Path("data/tasks")
REPO_DIR = Path("data/repository/click")
EXPECTED_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"


class CodeHunk(BaseModel):
    file_path: str = Field(description="Relative path in Click repo, e.g. 'src/click/types.py'")
    search_block: str = Field(
        description="Exact verbatim multi-line snippet copied from the shown file excerpt (must match uniquely)"
    )
    replace_block: str = Field(
        description="Replacement snippet containing the original context lines plus the new code"
    )


class ReferenceSolutionPayload(BaseModel):
    hunks: list[CodeHunk] = Field(
        description="Ordered list of exact search-and-replace hunks across files in affected_areas"
    )
    implementation_notes: str = Field(
        description="Brief summary of changes made and how each AC is satisfied"
    )


SYSTEM_PROMPT = """You are a senior maintainer of `pallets/click` implementing a new feature on Click 8.5.1.

Return small, exact `search_block` -> `replace_block` hunks.

Rules you MUST obey:
1. Modify ONLY the files listed in `affected_areas`.
2. Every `search_block` MUST be an exact, character-for-character multi-line substring copied from the provided file excerpt that occurs ONCE in that file. Include 3-6 lines of surrounding context in `search_block` and keep those context lines in `replace_block`.
3. CRITICAL (`tests/test_imports.py::test_light_imports`): Click 8.5.1 enforces lazy imports in `src/click/__init__.py`! NEVER add top-level `from .types import ...`, `from .formatting import ...`, `from .utils import ...`, or `from .exceptions import ...` in `src/click/__init__.py`. Instead, export new public symbols lazily inside `__getattr__(name: str)` in `src/click/__init__.py` (and `if t.TYPE_CHECKING:` if needed) so `import click` does NOT eagerly load submodules!
4. Use Python 3.10+ stdlib only (no third-party dependencies).
5. Emit zero DeprecationWarning / SyntaxWarning / ResourceWarning (`pytest` runs with `filterwarnings=error`).
6. Satisfy every detail of `expected_behavior`, `acceptance_criteria`, and `constraints`."""
def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return proc.stdout


def _ensure_clean_baseline(repo: Path) -> None:
    head = _git(repo, "rev-parse", "HEAD").strip()
    if head != EXPECTED_COMMIT:
        raise RuntimeError(f"Expected commit {EXPECTED_COMMIT}, found {head}")
    status = _git(repo, "status", "--porcelain").strip()
    if status:
        raise RuntimeError(f"Repository {repo} is not clean:\n{status}")


def _focused_excerpt(rel_path: str, content: str) -> str:
    """Return full content for <=320-line files, or head + reference pattern + tail for large files."""
    lines = content.splitlines()
    if len(lines) <= 320:
        return content

    # Include top (imports + base classes, lines 1..140) and bottom (last 140 lines, exports/helpers)
    head = "\n".join(lines[:140])
    tail = "\n".join(lines[-140:])
    return (
        f"{head}\n\n"
        f"# ... [lines 141..{len(lines) - 140} omitted for brevity; place new definitions near bottom] ...\n\n"
        f"{tail}"
    )


def _apply_hunks(repo: Path, affected: list[str], hunks: list[CodeHunk]) -> None:
    if not hunks:
        raise ValueError("Model returned zero hunks.")
    for idx, hunk in enumerate(hunks, 1):
        if hunk.file_path not in affected:
            raise ValueError(
                f"Hunk {idx} targets disallowed file '{hunk.file_path}' (allowed: {affected})"
            )
        target = repo / hunk.file_path
        content = target.read_text(encoding="utf-8").replace("\r\n", "\n")
        search = hunk.search_block.replace("\r\n", "\n")
        replace = hunk.replace_block.replace("\r\n", "\n")

        count = content.count(search)
        if count == 0:
            raise ValueError(
                f"Hunk {idx} search_block not found in {hunk.file_path}:\n{search[:240]}"
            )
        if count > 1:
            raise ValueError(
                f"Hunk {idx} search_block matched {count} times in {hunk.file_path}; must be unique."
            )

        updated = content.replace(search, replace, 1)
        if not updated.endswith("\n"):
            updated += "\n"
        with target.open("w", encoding="utf-8", newline="\n") as f:
            f.write(updated)


def generate_reference_patches(
    tasks_root: Path = TASKS_ROOT,
    repo_dir: Path = REPO_DIR,
    config_path: str = "config/model_config.yaml",
) -> dict:
    repo = repo_dir.resolve()
    _ensure_clean_baseline(repo)
    client = LLMClient(config_path=config_path)
    results: list[dict] = []

    spec_paths = sorted(tasks_root.glob("*/task_spec.json"))
    for spec_path in spec_paths:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        task_id = spec["task_id"]
        affected = spec.get("affected_areas", [])
        if not affected:
            raise ValueError(f"{task_id} has no affected_areas")

        file_blocks: list[str] = []
        for rel in affected:
            target_file = repo / rel
            if not target_file.is_file():
                raise FileNotFoundError(f"Affected file not found in repo: {rel}")
            content = target_file.read_text(encoding="utf-8")
            excerpt = _focused_excerpt(rel, content)
            file_blocks.append(f"=== FILE: {rel} ===\n```python\n{excerpt}\n```")

        ac_text = "\n".join(f"- {ac['id']}: {ac['description']}" for ac in spec["acceptance_criteria"])
        constraints_text = "\n".join(f"- {c}" for c in spec.get("constraints", []))

        user_prompt = (
            f"TASK ID: {task_id}\n"
            f"TITLE: {spec['title']}\n\n"
            f"PROBLEM STATEMENT:\n{spec['problem_statement']}\n\n"
            f"EXPECTED BEHAVIOR:\n{spec['expected_behavior']}\n\n"
            f"ACCEPTANCE CRITERIA:\n{ac_text}\n\n"
            f"CONSTRAINTS:\n{constraints_text}\n\n"
            f"FILE EXCERPTS IN CLICK 8.5.1:\n\n" + "\n\n".join(file_blocks)
        )

        try:
            last_error = None

            for attempt in range(3):
                repair_prompt = user_prompt

                if attempt:
                    current_sources = []
                    for rel in affected:
                        current = (repo / rel).read_text(encoding="utf-8")
                        current_sources.append(
                            f"=== EXACT CURRENT SOURCE: {rel} ===\\n"
                            f"```python\\n{_focused_excerpt(rel, current)}\\n```"
                        )

                    repair_prompt += (
                        "\\n\\nPREVIOUS PATCH ATTEMPT FAILED. "
                        "Do not repeat the invalid search_block. "
                        "Copy every search_block character-for-character "
                        "from the exact current source below. "
                        "Use only snippets that occur exactly once. "
                        f"Previous validation error: {last_error}\\n\\n"
                        + "\\n\\n".join(current_sources)
                    )

                payload = client.generate(
                    stage="solution",
                    system=SYSTEM_PROMPT,
                    user=repair_prompt,
                    schema=ReferenceSolutionPayload,
                )

                _ensure_clean_baseline(repo)

                try:
                    _apply_hunks(repo, affected, payload.hunks)
                    break
                except ValueError as exc:
                    last_error = str(exc)
                    _git(repo, "checkout", "--", ".")
                    if attempt == 2:
                        raise RuntimeError(
                            f"Patch generation failed after 3 attempts: {last_error}"
                        ) from exc
                    print(
                        f"[{task_id}] Hunk validation failed; retry "
                        f"{attempt + 1}/2",
                        file=sys.stderr,
                        flush=True,
                    )

            diff_text = _git(repo, "diff")
            if not diff_text.strip():
                raise RuntimeError(f"Generated empty git diff for {task_id}")

            patch_path = tasks_root / task_id / "reference.patch"
            with patch_path.open("w", encoding="utf-8", newline="\n") as f:
                f.write(diff_text)

            # Verify patch applies cleanly onto fresh baseline
            _git(repo, "checkout", "--", ".")
            subprocess.run(
                ["git", "apply", "--check", str(patch_path.resolve())],
                cwd=repo,
                check=True,
                capture_output=True,
                text=True,
            )

            print(
                f"[{task_id}] Generated {patch_path.as_posix()} ({len(diff_text.splitlines())} diff lines)",
                file=sys.stderr,
                flush=True,
            )
            results.append({
                "task_id": task_id,
                "patch_path": patch_path.as_posix(),
                "diff_lines": len(diff_text.splitlines()),
                "git_apply_check": "passed",
            })
        finally:
            _git(repo, "checkout", "--", ".")

    return {
        "schema_version": "1.0",
        "llm_summary": client.summary(),
        "patches_generated": len(results),
        "patches": results,
    }


if __name__ == "__main__":
    summary = generate_reference_patches()
    print(json.dumps(summary, indent=2))