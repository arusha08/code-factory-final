"""Repository scanner: discovers source files, tests, docs and project metadata.

Read-only. It never modifies the repository it scans.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tomllib
from pathlib import Path

DOC_SUFFIXES = {".md", ".rst", ".txt"}
CHANGELOG_NAMES = ("CHANGES.md", "CHANGES.rst", "CHANGELOG.md", "CHANGELOG.rst")
IGNORED_DIRS = {"__pycache__", ".git", ".venv", ".tox", ".pytest_cache", ".mypy_cache", "node_modules"}


def _rel(path: Path, root: Path) -> str:
    """Path relative to the repository root, with forward slashes."""
    return path.relative_to(root).as_posix()


def _files(folder: Path, suffixes: set[str]) -> list[Path]:
    """All files under `folder` with one of the suffixes, skipping junk folders."""
    if not folder.is_dir():
        return []
    found = []
    for p in sorted(folder.rglob("*")):
        if not p.is_file() or p.suffix not in suffixes:
            continue
        if set(p.relative_to(folder).parts) & IGNORED_DIRS:
            continue
        found.append(p)
    return found


def _line_count(path: Path) -> int:
    with path.open("r", encoding="utf-8", errors="replace") as f:
        return sum(1 for _ in f)


def _git(repo: Path, *args: str) -> str | None:
    """Run a read-only git command; return its output or None on failure."""
    try:
        out = subprocess.run(
            ["git", *args], cwd=repo, capture_output=True,
            text=True, check=True, timeout=30,
        )
        return out.stdout.strip()
    except (subprocess.SubprocessError, FileNotFoundError):
        return None


def _read_pyproject(repo: Path) -> dict:
    path = repo / "pyproject.toml"
    if not path.is_file():
        return {}
    with path.open("rb") as f:
        return tomllib.load(f)


def _find_package_dir(repo: Path) -> Path | None:
    """First folder under src/ that is a Python package."""
    src = repo / "src"
    if src.is_dir():
        for child in sorted(src.iterdir()):
            if child.is_dir() and (child / "__init__.py").exists():
                return child
    return None


def scan_repository(repo_path: str) -> dict:
    """Discover relevant source files, tests and project metadata."""
    repo = Path(repo_path).resolve()
    if not repo.is_dir():
        raise FileNotFoundError(f"Repository path not found: {repo}")

    pyproject = _read_pyproject(repo)
    project = pyproject.get("project", {})
    package_dir = _find_package_dir(repo)

    source_files = []
    if package_dir:
        for p in _files(package_dir, {".py"}):
            source_files.append({
                "path": _rel(p, repo),
                "line_count": _line_count(p),
                "is_private": p.name.startswith("_") and p.name != "__init__.py",
            })

    test_files = []
    for p in _files(repo / "tests", {".py"}):
        test_files.append({
            "path": _rel(p, repo),
            "is_test_module": p.name.startswith("test_") or p.name.endswith("_test.py"),
        })

    doc_files = [_rel(p, repo) for p in _files(repo / "docs", DOC_SUFFIXES)]
    changelog = next((n for n in CHANGELOG_NAMES if (repo / n).is_file()), None)

    pytest_config = (
        pyproject.get("tool", {}).get("pytest", {}).get("ini_options", {})
    )

    return {
        "schema_version": "1.0",
        "repo_path": str(repo),
        "package_dir": _rel(package_dir, repo) if package_dir else None,
        "source_files": source_files,
        "test_files": test_files,
        "doc_files": doc_files,
        "changelog": changelog,
        "project": {
            "name": project.get("name"),
            "requires_python": project.get("requires-python"),
            "dependencies": project.get("dependencies", []),
            "dependency_groups": pyproject.get("dependency-groups", {}),
            "pytest_config": pytest_config,
        },
        "git": {
            "head_commit": _git(repo, "rev-parse", "HEAD"),
            "tag": _git(repo, "describe", "--tags", "--exact-match"),
            "is_clean": _git(repo, "status", "--porcelain") == "",
        },
    }


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "data/repository/click"
    result = scan_repository(target)
    summary = {
        "package_dir": result["package_dir"],
        "source_files": len(result["source_files"]),
        "test_modules": sum(t["is_test_module"] for t in result["test_files"]),
        "support_test_files": sum(not t["is_test_module"] for t in result["test_files"]),
        "doc_files": len(result["doc_files"]),
        "changelog": result["changelog"],
        "project": result["project"],
        "git": result["git"],
    }
    print(json.dumps(summary, indent=2))