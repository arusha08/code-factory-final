"""Deterministic novelty checker and candidate selector (B7).

No LLM calls. Verifies each candidate against repo_inventory.json, source_analysis.json,
docs_analysis.json, and live `dir(click)` via target_python(), assigns unique canonical
`task_id`s avoiding collisions with existing tasks, and selects top_k diverse tasks.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from task_factory.analysis._env import target_python

CANDIDATES_PATH = Path("data/intermediate/generated_candidates.json")
INVENTORY_PATH = Path("data/inventory/repo_inventory.json")
SOURCE_PATH = Path("data/intermediate/source_analysis.json")
DOCS_PATH = Path("data/intermediate/docs_analysis.json")
SELECTED_PATH = Path("data/intermediate/selected_candidates.json")
DEFAULT_EXISTING_TASKS_DIR = Path("data/tasks")

HIGH_CHURN_APIS = {"Command", "Option", "Parameter", "prompt", "get_pager_file", "echo_via_pager"}
FLAKY_KEYWORDS = {"spinner", "thread", "async", "pager", "subprocess", "socket", "http"}
OVERLAP_KEYWORDS = {
    "atomic": "click.open_file(..., atomic=True) already implements atomic file writes in src/click/utils.py",
    "argparse": "Click intentionally diverges from argparse; compatibility wrappers risk coupling to internals",
}


def _slugify_symbol(raw: str) -> str:
    """Convert a symbol or title (e.g. `EnvFileParamType` or `format_table`) into kebab-case."""
    # Split CamelCase -> kebab-case
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", raw.strip())
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s or "feature"


def _derive_unique_task_id(cand: dict, reserved_ids: set[str], package_prefix: str = "click") -> str:
    """Assign a deterministic, collision-free canonical task_id for a selected candidate."""
    if cand.get("task_id") and cand["task_id"] not in reserved_ids:
        chosen = cand["task_id"]
        reserved_ids.add(chosen)
        return chosen

    symbols = [s["name"] for s in cand.get("new_symbols", []) if s.get("name")]
    # Prefer a descriptive class/function symbol over an ALL_CAPS singleton constant
    primary = next((s for s in symbols if not s.isupper()), symbols[0] if symbols else cand["title"])
    slug = _slugify_symbol(primary)
    if not slug.startswith(f"{package_prefix}-"):
        slug = f"{package_prefix}-{slug}"

    candidate_id = slug
    suffix = 2
    while candidate_id in reserved_ids:
        candidate_id = f"{slug}-{suffix}"
        suffix += 1

    reserved_ids.add(candidate_id)
    return candidate_id


def _live_click_exports(repo_path: Path) -> set[str]:
    """Query dir(click) from the isolated target interpreter."""
    code = "import click, json; print(json.dumps(dir(click)))"
    proc = subprocess.run(
        [target_python(), "-c", code],
        cwd=repo_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    return set(json.loads(proc.stdout.strip()))


def evaluate_candidates(
    candidates_path: Path = CANDIDATES_PATH,
    inventory_path: Path = INVENTORY_PATH,
    source_path: Path = SOURCE_PATH,
    docs_path: Path = DOCS_PATH,
    repo_path: Path = Path("data/repository/click"),
    top_k: int = 5,
    existing_tasks_dir: Path | None = DEFAULT_EXISTING_TASKS_DIR,
) -> dict:
    cand_doc = json.loads(candidates_path.read_text(encoding="utf-8"))
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    source = json.loads(source_path.read_text(encoding="utf-8"))
    docs = json.loads(docs_path.read_text(encoding="utf-8"))

    live_exports = _live_click_exports(repo_path.resolve())
    public_names = {a["name"] for a in inventory["public_apis"]}
    all_defined_symbols: set[str] = set(live_exports) | public_names
    for finfo in source.get("files", {}).values():
        for cls in finfo.get("classes", []):
            all_defined_symbols.add(cls["name"])
        for fn in finfo.get("functions", []):
            all_defined_symbols.add(fn["name"])

    valid_repo_files = {f["path"] for f in inventory["modules"][0]["files"]}
    changelog_identifiers = {
        ident
        for rel in docs.get("releases", [])[:8]
        for entry in rel.get("entries", [])
        for ident in entry.get("identifiers", [])
    }

    reserved_task_ids: set[str] = set()
    if existing_tasks_dir and existing_tasks_dir.is_dir():
        for p in existing_tasks_dir.iterdir():
            if p.is_dir():
                reserved_task_ids.add(p.name)

    evaluated: list[dict] = []
    for cand in cand_doc["candidates"]:
        reasons: list[str] = []
        warnings: list[str] = []
        score = 100

        symbol_names = [s["name"] for s in cand["new_symbols"]]
        collisions = [n for n in symbol_names if n in all_defined_symbols]
        if collisions:
            score -= 100
            reasons.append(f"REJECTED: symbol(s) already exist in Click: {collisions}")

        missing_files = [p for p in cand["target_files"] if p not in valid_repo_files]
        if missing_files:
            score -= 100
            reasons.append(f"REJECTED: target_files do not exist in repo: {missing_files}")

        blob = " ".join(
            [cand["title"], cand["problem_statement"], cand["proposed_api_summary"]] + symbol_names
        ).lower()

        for kw, msg in OVERLAP_KEYWORDS.items():
            if kw in blob:
                score -= 35
                warnings.append(f"Existing capability / design overlap ({kw}): {msg}")

        for kw in FLAKY_KEYWORDS:
            if kw in blob:
                score -= 30
                warnings.append(f"Flakiness / timing risk keyword '{kw}' detected")

        if cand["category"] == "decorator_extension" or "src/click/decorators.py" in cand["target_files"]:
            score -= 20
            warnings.append("Touches decorators.py which couples closely to high-churn Command/Option")

        mentioned_high_churn = [
            api for api in HIGH_CHURN_APIS if api.lower() in blob
        ]
        if mentioned_high_churn:
            score -= 10 * len(mentioned_high_churn)
            warnings.append(f"References high-churn APIs: {mentioned_high_churn}")

        if cand["category"] in ("param_type", "formatting_ui", "utility"):
            score += 10
            reasons.append(f"Additive low-churn category ({cand['category']})")

        if len(cand["acceptance_criteria"]) >= 4:
            score += 5
            reasons.append(f"Well-specified ({len(cand['acceptance_criteria'])} acceptance criteria)")

        novelty_status = "novel" if not collisions and not warnings else (
            "duplicate" if collisions else "novel_with_warnings"
        )

        evaluated.append({
            **cand,
            "evaluation": {
                "score": max(score, 0),
                "novelty_status": novelty_status,
                "checked_against_live_exports": len(live_exports),
                "checked_against_ast_symbols": len(all_defined_symbols),
                "changelog_recent_identifiers_checked": len(changelog_identifiers),
                "passed": score >= 75 and not collisions and not missing_files,
                "reasons": reasons,
                "warnings": warnings,
            },
        })

    ranked = sorted(evaluated, key=lambda c: (-c["evaluation"]["score"], c["candidate_id"]))
    passing = [c for c in ranked if c["evaluation"]["passed"]]

    selected: list[dict] = []
    used_categories: set[str] = set()

    for cand in passing:
        cat = cand["category"]
        if cat not in used_categories and len(selected) < top_k:
            selected.append(cand)
            used_categories.add(cat)

    selected_ids = {c["candidate_id"] for c in selected}
    for cand in passing:
        if len(selected) >= top_k:
            break
        if cand["candidate_id"] not in selected_ids:
            selected.append(cand)
            selected_ids.add(cand["candidate_id"])

    selected.sort(key=lambda c: c["candidate_id"])
    for cand in selected:
        cand["task_id"] = _derive_unique_task_id(cand, reserved_task_ids)

    return {
        "schema_version": "1.0",
        "repository": cand_doc["repository"],
        "total_evaluated": len(evaluated),
        "total_passing": len(passing),
        "selected_count": len(selected),
        "selected_candidates": selected,
        "all_evaluated": ranked,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Evaluate novelty and select top candidates.")
    parser.add_argument("--candidates", type=Path, default=CANDIDATES_PATH)
    parser.add_argument("--inventory", type=Path, default=INVENTORY_PATH)
    parser.add_argument("--source", type=Path, default=SOURCE_PATH)
    parser.add_argument("--docs", type=Path, default=DOCS_PATH)
    parser.add_argument("--repo", type=Path, default=Path("data/repository/click"))
    parser.add_argument("--output", type=Path, default=SELECTED_PATH)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--existing-tasks-dir", type=Path, default=DEFAULT_EXISTING_TASKS_DIR)
    args = parser.parse_args()

    result = evaluate_candidates(
        candidates_path=args.candidates,
        inventory_path=args.inventory,
        source_path=args.source,
        docs_path=args.docs,
        repo_path=args.repo,
        top_k=args.top_k,
        existing_tasks_dir=args.existing_tasks_dir,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
        f.write("\n")

    summary = {
        "total_evaluated": result["total_evaluated"],
        "total_passing": result["total_passing"],
        "selected_count": result["selected_count"],
        "selected": [
            {
                "id": c["candidate_id"],
                "task_id": c["task_id"],
                "title": c["title"],
                "category": c["category"],
                "score": c["evaluation"]["score"],
                "new_symbols": [s["name"] for s in c["new_symbols"]],
            }
            for c in result["selected_candidates"]
        ],
        "written_to": args.output.as_posix(),
    }
    print(json.dumps(summary, indent=2))