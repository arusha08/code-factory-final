"""Reference solution generator (B9): generates reference.patch per task against Click 8.5.1.

Uses targeted search-and-replace hunks on focused file excerpts so large files
never exceed token budgets, validates patch cleanliness and repository import
constraints via AST, then runs `git diff` to produce `reference.patch` and resets
`data/repository/click` cleanly.
"""
from __future__ import annotations

import ast
import json
import os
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
3. CRITICAL (`tests/test_imports.py::test_light_imports` & lightweight import guarantees):
   - NEVER add top-level `from .types import ...`, `from .formatting import ...`, `from .utils import ...`, or `from .exceptions import ...` in `src/click/__init__.py`. Export new public symbols lazily inside `__getattr__(name: str)` in `src/click/__init__.py` (and `if t.TYPE_CHECKING:` if needed) so `import click` does NOT eagerly load submodules.
   - NEVER add new top-level module imports (such as `ipaddress`, `urllib`, `json`, `pathlib`, `shutil`, `subprocess`, etc.) in eagerly imported submodules (`types.py`, `formatting.py`, `utils.py`, `exceptions.py`, `core.py`, `decorators.py`, `parser.py`, `termui.py`, `globals.py`). Import specialized stdlib modules **lazily inside the method or function** that uses them (or under `if t.TYPE_CHECKING:` for type annotations only).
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


def _extract_allowed_light_imports(repo: Path) -> set[str] | None:
    """Parse `tests/test_imports.py` (if present) via AST to get the repository's ALLOWED_IMPORTS set."""
    test_imports_path = repo / "tests" / "test_imports.py"
    if not test_imports_path.is_file():
        return None
    tree = ast.parse(test_imports_path.read_text(encoding="utf-8"), filename=str(test_imports_path))
    allowed: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "ALLOWED_IMPORTS" and isinstance(node.value, ast.Set):
                    for elt in node.value.elts:
                        if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                            allowed.add(elt.value)
        elif isinstance(node, ast.If) and os.name == "nt":
            # Include Windows-specific ALLOWED_IMPORTS.update({...}) when running on Windows
            for stmt in node.body:
                if (
                    isinstance(stmt, ast.Expr)
                    and isinstance(stmt.value, ast.Call)
                    and isinstance(stmt.value.func, ast.Attribute)
                    and stmt.value.func.attr == "update"
                    and stmt.value.args
                    and isinstance(stmt.value.args[0], ast.Set)
                ):
                    for elt in stmt.value.args[0].elts:
                        if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                            allowed.add(elt.value)
    return allowed or None


def _top_level_external_imports(source: str, package_prefix: str = "click") -> set[str]:
    """Return top-level module names imported at module scope (excluding TYPE_CHECKING blocks & relative imports)."""
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name != package_prefix and not alias.name.startswith(f"{package_prefix}."):
                    imported.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            if node.module != package_prefix and not node.module.startswith(f"{package_prefix}."):
                imported.add(node.module)
    return imported


def _validate_patch_light_imports(repo: Path, affected: list[str], allowed_imports: set[str] | None) -> None:
    """Reject newly introduced top-level imports that violate the repository's lightweight-import allowlist."""
    if not allowed_imports:
        return
    for rel_path in affected:
        if not rel_path.endswith(".py") or not rel_path.startswith("src/"):
            continue
        target = repo / rel_path
        patched_src = target.read_text(encoding="utf-8")
        baseline_src = _git(repo, "show", f"HEAD:{rel_path}")
        baseline_imports = _top_level_external_imports(baseline_src)
        patched_imports = _top_level_external_imports(patched_src)
        newly_added = patched_imports - baseline_imports
        disallowed = sorted(mod for mod in newly_added if mod not in allowed_imports)
        if disallowed:
            raise ValueError(
                f"Patch in `{rel_path}` introduces top-level import(s) {disallowed} not in "
                f"`tests/test_imports.py::ALLOWED_IMPORTS`. Import them lazily inside the method/function "
                "that uses them instead of at module top level."
            )


def _focused_excerpt(rel_path: str, content: str) -> str:
    """Return full content for <=320-line files, or head + reference pattern + tail for large files."""
    lines = content.splitlines()
    if len(lines) <= 320:
        return content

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
    allowed_light_imports = _extract_allowed_light_imports(repo)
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

        payload = client.generate(
            stage="solution",
            system=SYSTEM_PROMPT,
            user=user_prompt,
            schema=ReferenceSolutionPayload,
        )

        try:
            _ensure_clean_baseline(repo)
            _apply_hunks(repo, affected, payload.hunks)
            _validate_patch_light_imports(repo, affected, allowed_light_imports)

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