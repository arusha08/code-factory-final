"""Test analyzer: inventories the repository's existing tests. Read-only."""
from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from task_factory.analysis._env import target_python

NODE_ID = re.compile(r"^[^\s:]+\.py::")
SUMMARY_DESELECTED = re.compile(r"(\d+)/(\d+) tests collected \((\d+) deselected\)")
SUMMARY_PLAIN = re.compile(r"(\d+) tests? collected")


def _collect_counts(repo: Path) -> tuple[Counter, dict]:
    """Ask pytest to list tests (without running them); count per test file."""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(repo / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [target_python(), "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
        cwd=repo, env=env, capture_output=True, text=True, timeout=600,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            "pytest collection failed:\n" + proc.stdout[-3000:] + proc.stderr[-1000:]
        )

    counts: Counter = Counter()
    for line in proc.stdout.splitlines():
        if NODE_ID.match(line):
            counts[line.split("::", 1)[0].replace("\\", "/")] += 1

    stats = {"selected": sum(counts.values()), "all": None, "deselected": 0}
    for line in reversed(proc.stdout.splitlines()):
        m = SUMMARY_DESELECTED.search(line)
        if m:
            stats = {"selected": int(m[1]), "all": int(m[2]), "deselected": int(m[3])}
            break
        m = SUMMARY_PLAIN.search(line)
        if m:
            stats = {"selected": int(m[1]), "all": int(m[1]), "deselected": 0}
            break
    return counts, stats


def _is_click_module(name: str | None) -> bool:
    return bool(name) and (name == "click" or name.startswith("click."))


def _analyze_test_module(path: Path) -> dict:
    """Test function names and the Click names a test file refers to.

    Recognises: `from click import X [as Y]`, `from click.mod import X`,
    `import click [as c]`, and attribute chains such as
    `click.formatting.wrap_text(...)` or `formatting.wrap_text(...)` where the
    chain starts at something imported from click.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    tests: set[str] = set()
    referenced: set[str] = set()
    module_roots: set[str] = set()   # local names standing for click or a click submodule
    imported: dict[str, str] = {}    # local name -> original name imported from click

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _is_click_module(alias.name):
                    module_roots.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if _is_click_module(node.module):
                for alias in node.names:
                    bound = alias.asname or alias.name
                    imported[bound] = alias.name
                    module_roots.add(bound)
                    referenced.add(alias.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("test"):
                tests.add(node.name)

    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            if node.id in imported:
                referenced.add(imported[node.id])
        elif isinstance(node, ast.Attribute):
            chain = []
            current: ast.AST = node
            while isinstance(current, ast.Attribute):
                chain.append(current.attr)
                current = current.value
            if isinstance(current, ast.Name) and current.id in module_roots:
                referenced.update(chain)
                if current.id in imported:
                    referenced.add(imported[current.id])

    return {"test_functions": sorted(tests), "referenced_names": sorted(referenced)}


def analyze_tests(repo_path: str, scan_results: dict, public_names: set[str] | None = None) -> dict:
    """Inventory the existing test suite."""
    repo = Path(repo_path).resolve()
    counts, stats = _collect_counts(repo)

    files = []
    for entry in scan_results["test_files"]:
        if not entry["is_test_module"]:
            continue
        info = _analyze_test_module(repo / entry["path"])
        names = info["referenced_names"]
        if public_names is not None:
            names = [n for n in names if n in public_names]
        files.append({
            "test_file": entry["path"],
            "test_count": counts.get(entry["path"], 0),
            "test_functions": info["test_functions"],
            "referenced_api": names,
        })

    return {
        "schema_version": "1.0",
        "collected_total": stats["selected"],
        "all_tests_including_deselected": stats["all"],
        "deselected_by_default": stats["deselected"],
        "test_files": files,
        "uncollected_modules": [f["test_file"] for f in files if f["test_count"] == 0],
    }


if __name__ == "__main__":
    from task_factory.analysis.repo_scanner import scan_repository

    target = sys.argv[1] if len(sys.argv) > 1 else "data/repository/click"
    scan = scan_repository(target)

    public_names = None
    source_json = Path("data/intermediate/source_analysis.json")
    if source_json.is_file():
        data = json.loads(source_json.read_text(encoding="utf-8"))
        public_names = {a["name"] for a in data["public_api"]}

    result = analyze_tests(target, scan, public_names)
    out_path = Path("data/intermediate/test_analysis.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

    by_count = sorted(result["test_files"], key=lambda f: -f["test_count"])
    sample = next((f for f in result["test_files"] if f["test_file"].endswith("test_options.py")), None)
    summary = {
        "interpreter": target_python(),
        "test_modules": len(result["test_files"]),
        "collected_total": result["collected_total"],
        "deselected_by_default": result["deselected_by_default"],
        "largest_files": [(f["test_file"], f["test_count"]) for f in by_count[:5]],
        "uncollected_modules": result["uncollected_modules"],
        "sample_test_options": sample and {
            "test_count": sample["test_count"],
            "first_functions": sample["test_functions"][:5],
            "referenced_api": sample["referenced_api"][:12],
        },
        "repo_still_clean": scan_repository(target)["git"]["is_clean"],
        "written_to": str(out_path),
    }
    print(json.dumps(summary, indent=2))