"""Inventory builder: combines all analysis into Contract 2 (repo_inventory.json).

Read-only with respect to the repository. Deterministic: the same baseline gives
the same inventory (no timestamps, no LLM calls).
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from task_factory.analysis.docs_analyzer import RECENT_WINDOW, analyze_docs_and_changelog
from task_factory.analysis.repo_scanner import scan_repository
from task_factory.analysis.source_analyzer import analyze_source
from task_factory.analysis.test_analyzer import analyze_tests

METADATA_PATH = Path("data/inventory/repo_metadata.json")
INVENTORY_PATH = Path("data/inventory/repo_inventory.json")
COMMIT_RE = re.compile(r"[0-9a-f]{40}")


def _load_metadata() -> dict | None:
    if METADATA_PATH.is_file():
        return json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    return None


def _check_baseline(scan: dict, metadata: dict | None) -> str:
    """Make sure the repository is the clean, expected baseline; say where the commit came from."""
    git = scan["git"]
    if not git["is_clean"]:
        raise RuntimeError("The repository working tree is not clean; the baseline must be untouched.")
    if not git["head_commit"] or not COMMIT_RE.fullmatch(git["head_commit"]):
        raise RuntimeError("Could not read a full 40-character HEAD commit.")
    if metadata is None:
        return "local git HEAD (provisional: no repo_metadata.json from Member A yet)"
    expected = metadata["baseline"]["commit"]
    if expected != git["head_commit"]:
        raise RuntimeError(
            f"Baseline mismatch: repo_metadata.json says {expected} "
            f"but the repository is at {git['head_commit']}."
        )
    return "data/inventory/repo_metadata.json (Member A)"


def _build_modules(scan: dict, source: dict, tests: dict) -> list[dict]:
    public_by_file = Counter(a["source_file"] for a in source["public_api"] if a["source_file"])
    files = []
    for entry in scan["source_files"]:
        rel = entry["path"]
        info = source["files"][rel]
        files.append({
            "path": rel,
            "module": info["module"],
            "purpose": info["docstring"],
            "line_count": entry["line_count"],
            "is_private": entry["is_private"],
            "class_count": len(info["classes"]),
            "function_count": len(info["functions"]),
            "public_apis_defined": public_by_file.get(rel, 0),
        })
    files.sort(key=lambda f: f["path"])

    package_dir = scan["package_dir"]
    init_doc = source["files"].get(f"{package_dir}/__init__.py", {}).get("docstring", "")
    important = [
        f["path"]
        for f in sorted(files, key=lambda f: (-f["line_count"], f["path"]))
        if f["public_apis_defined"] > 0 and not f["is_private"]
    ]
    top_tests = [
        t["test_file"]
        for t in sorted(tests["test_files"], key=lambda t: (-t["test_count"], t["test_file"]))[:8]
    ]
    return [
        {
            "path": package_dir,
            "purpose": init_doc or "Main package implementation",
            "important_files": important,
            "files": files,
        },
        {
            "path": "tests",
            "purpose": f"Existing pytest suite ({tests['collected_total']} tests collected by default)",
            "important_files": top_tests,
        },
    ]


def _build_symbols(scan: dict, source: dict) -> list[dict]:
    """Broader AST-level symbol inventory (classes, functions, methods) including private symbols."""
    private_files = {entry["path"]: entry["is_private"] for entry in scan["source_files"]}
    symbols: list[dict] = []

    for rel in sorted(source["files"]):
        info = source["files"][rel]
        mod = info["module"]
        file_is_private = private_files.get(rel, False)

        for cls in info.get("classes", []):
            name = cls["name"]
            symbols.append({
                "name": name,
                "kind": "class",
                "module": mod,
                "source_file": rel,
                "signature": f"class {name}({', '.join(cls.get('bases', []))})" if cls.get("bases") else f"class {name}",
                "decorators": cls.get("decorators", []),
                "line_start": cls["line_start"],
                "line_end": cls["line_end"],
                "is_private": file_is_private or name.startswith("_"),
            })
            for method in cls.get("methods", []):
                mname = method["name"]
                symbols.append({
                    "name": f"{name}.{mname}",
                    "kind": "method",
                    "module": mod,
                    "source_file": rel,
                    "signature": method.get("signature"),
                    "decorators": method.get("decorators", []),
                    "line_start": method["line_start"],
                    "line_end": method["line_end"],
                    "is_private": file_is_private or name.startswith("_") or mname.startswith("_"),
                })

        for fn in info.get("functions", []):
            fname = fn["name"]
            symbols.append({
                "name": fname,
                "kind": "function",
                "module": mod,
                "source_file": rel,
                "signature": fn.get("signature"),
                "decorators": fn.get("decorators", []),
                "line_start": fn["line_start"],
                "line_end": fn["line_end"],
                "is_private": file_is_private or fname.startswith("_"),
            })

    symbols.sort(key=lambda s: (s["source_file"], s["line_start"], s["name"]))
    return symbols


def _build_features(source: dict, tests: dict, docs: dict):
    """One existing feature per public API, with evidence; plus enriched API entries."""
    api_list = sorted(source["public_api"], key=lambda a: a["name"])
    ids = {a["name"]: f"EXISTING_{i:03d}" for i, a in enumerate(api_list, 1)}

    tests_by_api: dict[str, set[str]] = defaultdict(set)
    for t in tests["test_files"]:
        for name in t["referenced_api"]:
            tests_by_api[name].add(t["test_file"])

    churn = docs["api_recent_churn"]
    features, apis = [], []
    for a in api_list:
        name = a["name"]
        doc_files = docs["api_in_docs"].get(name, [])
        versions = docs["api_in_changelog"].get(name, [])
        test_files = sorted(tests_by_api.get(name, set()))
        evidence = []
        if a["source_file"] and a["line_start"]:
            evidence.append(f"defined at {a['source_file']}:{a['line_start']}-{a['line_end']}")
        evidence.append(f"exported as {a['module']}.{name} ({a['kind']})")
        if doc_files:
            evidence.append(f"mentioned in {len(doc_files)} docs file(s), e.g. {doc_files[0]}")
        else:
            evidence.append("no docs mention found")
        if versions:
            evidence.append("mentioned in changelog releases: " + ", ".join(versions[:6]))
        evidence.append(f"referenced by {len(test_files)} existing test file(s)")

        features.append({
            "feature_id": ids[name],
            "name": name,
            "api_kind": a["kind"],
            "description": a["description"] or f"Public {a['kind']} '{name}' (no docstring).",
            "source_files": [a["source_file"]] if a["source_file"] else [],
            "test_files": test_files,
            "evidence": evidence,
        })
        enriched = dict(a)
        enriched.update({
            "feature_id": ids[name],
            "mentioned_in_docs": doc_files,
            "changelog_versions": versions,
            "recent_churn": churn.get(name, 0),
            "referenced_by_test_files": len(test_files),
        })
        apis.append(enriched)
    return features, apis, ids, tests_by_api


def _module_points(files: list[dict], source: dict, tests_by_api: dict, churn: dict) -> list[dict]:
    points = []
    for f in files:
        if f["is_private"] or f["public_apis_defined"] == 0:
            continue
        names = sorted(a["name"] for a in source["public_api"] if a["source_file"] == f["path"])
        churned = [n for n in names if churn.get(n, 0) > 0]
        ref_tests: set[str] = set()
        for n in names:
            ref_tests |= tests_by_api.get(n, set())
        ratio = len(churned) / len(names)
        risk = "low" if not churned else ("high" if ratio >= 0.4 else "medium")
        evidence = [
            "public APIs defined here: " + ", ".join(names[:12]) + (" ..." if len(names) > 12 else ""),
            (
                "changed in the last releases: " + ", ".join(churned)
                if churned
                else f"no public API here changed in the last {RECENT_WINDOW} releases"
            ),
            f"{len(ref_tests)} existing test file(s) reference these APIs",
            f"{f['line_count']} lines, {f['class_count']} classes, {f['function_count']} functions",
        ]
        points.append({
            "location": f["path"],
            "description": (
                f"{f['purpose'] or f['module']} -- {len(names)} public API(s), "
                f"{len(churned)} changed in the last {RECENT_WINDOW} releases."
            ),
            "evidence": evidence,
            "risk_level": risk,
            "recent_churn_apis": churned,
        })
    return points


def _base_name(expr: str) -> str:
    return expr.split("[")[0].split(".")[-1].strip()


def _hierarchy_points(source: dict, churn: dict) -> list[dict]:
    """Base classes with several subclasses: natural places to add another subclass."""
    defined: dict[str, tuple[str, int, int]] = {}
    for rel, info in source["files"].items():
        for c in info["classes"]:
            defined.setdefault(c["name"], (rel, c["line_start"], c["line_end"]))
    subs: dict[str, list[tuple[str, str, int, int]]] = defaultdict(list)
    for rel, info in source["files"].items():
        for c in info["classes"]:
            for b in c["bases"]:
                base = _base_name(b)
                if base in defined and base != c["name"]:
                    subs[base].append((c["name"], rel, c["line_start"], c["line_end"]))
    points = []
    ranked = sorted(subs.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    for base, children in ranked:
        if len(children) < 2:
            continue
        f, s, e = defined[base]
        count = churn.get(base, 0)
        risk = "high" if count >= 3 else ("medium" if count >= 1 else "low")
        children = sorted(children)
        points.append({
            "location": f"{f}::{base} (subclass hierarchy)",
            "description": (
                f"{base} has {len(children)} direct subclasses in the source, so behaviour "
                "can be extended by adding another subclass."
            ),
            "evidence": [
                f"{base} defined at {f}:{s}-{e}",
                "subclasses: " + ", ".join(f"{n} ({r}:{a}-{b})" for n, r, a, b in children[:8]),
            ],
            "risk_level": risk,
            "recent_churn_apis": [base] if count else [],
        })
        if len(points) >= 8:
            break
    return points


def _testing_section(scan: dict, tests: dict) -> dict:
    cfg = scan["project"]["pytest_config"]
    notes = []
    if "error" in cfg.get("filterwarnings", []):
        notes.append("filterwarnings=error: any warning raised during a test fails it.")
    if cfg.get("markers"):
        notes.append("Unregistered pytest markers are not allowed; tag tests in docstrings instead.")
    if cfg.get("addopts"):
        notes.append(f"pytest addopts in effect: {cfg['addopts']}")
    return {
        "framework": "pytest",
        "default_test_count": tests["collected_total"],
        "deselected_by_default": tests["deselected_by_default"],
        "requires_python": scan["project"]["requires_python"],
        "runtime_dependencies": scan["project"]["dependencies"],
        "pytest_config": cfg,
        "notes": notes,
    }


def validate_inventory(inv: dict, repo: Path) -> list[str]:
    """Deterministic self-check. Returns a list of problems (empty = valid)."""
    problems: list[str] = []
    for key in ("repository", "modules", "public_apis", "symbols", "existing_features",
                "test_inventory", "extension_points"):
        if key not in inv:
            problems.append(f"missing top-level key: {key}")
    if problems:
        return problems
    if not COMMIT_RE.fullmatch(inv["repository"]["base_commit"]):
        problems.append("base_commit is not a full 40-character hash")
    line_counts = {f["path"]: f["line_count"] for f in inv["modules"][0]["files"]}
    for api in inv["public_apis"]:
        src = api.get("source_file")
        if src is None:
            problems.append(f"public API {api['name']} has no source_file")
            continue
        if src not in line_counts:
            problems.append(f"public API {api['name']} points to unknown file {src}")
            continue
        ls, le = api.get("line_start"), api.get("line_end")
        if ls is None or le is None or not (1 <= ls <= le <= line_counts[src]):
            problems.append(f"public API {api['name']} has an invalid line range {ls}-{le} in {src}")
    for sym in inv["symbols"]:
        src = sym.get("source_file")
        if src not in line_counts:
            problems.append(f"symbol {sym['name']} points to unknown file {src}")
            continue
        ls, le = sym.get("line_start"), sym.get("line_end")
        if ls is None or le is None or not (1 <= ls <= le <= line_counts[src]):
            problems.append(f"symbol {sym['name']} has an invalid line range {ls}-{le} in {src}")
    ids = [f["feature_id"] for f in inv["existing_features"]]
    if len(ids) != len(set(ids)):
        problems.append("duplicate feature_id values")
    for feat in inv["existing_features"]:
        for p in feat["source_files"] + feat["test_files"]:
            if not (repo / p).is_file():
                problems.append(f"{feat['feature_id']} references missing file {p}")
    id_set = set(ids)
    for t in inv["test_inventory"]:
        if not (repo / t["test_file"]).is_file():
            problems.append(f"test_inventory references missing file {t['test_file']}")
        for fid in t["covered_features"]:
            if fid not in id_set:
                problems.append(f"test_inventory references unknown feature {fid}")
    for ep in inv["extension_points"]:
        if not ep.get("evidence"):
            problems.append(f"extension point {ep['location']} has no evidence")
    return problems


def build_inventory(
    repo_path: str, scan: dict, source: dict, tests: dict, docs: dict,
    metadata: dict | None = None,
) -> dict:
    """Assemble Contract 2 from the analysis results and self-check it."""
    commit_source = _check_baseline(scan, metadata)
    git = scan["git"]
    modules = _build_modules(scan, source, tests)
    symbols = _build_symbols(scan, source)
    features, apis, ids, tests_by_api = _build_features(source, tests, docs)
    churn = docs["api_recent_churn"]
    test_inventory = [
        {
            "test_file": t["test_file"],
            "test_count": t["test_count"],
            "covered_features": sorted(ids[n] for n in t["referenced_api"] if n in ids),
        }
        for t in sorted(tests["test_files"], key=lambda t: t["test_file"])
    ]
    extension_points = _module_points(modules[0]["files"], source, tests_by_api, churn)
    extension_points += _hierarchy_points(source, churn)
    inventory = {
        "schema_version": "1.0",
        "repository": {
            "name": scan["project"]["name"],
            "base_commit": git["head_commit"],
            "tag": git["tag"],
            "commit_source": commit_source,
        },
        "modules": modules,
        "public_apis": apis,
        "symbols": symbols,
        "existing_features": features,
        "test_inventory": test_inventory,
        "extension_points": extension_points,
        "testing": _testing_section(scan, tests),
        "documentation": [
            {"path": d["path"], "title": d["title"], "headings": d["headings"][:15]}
            for d in docs["docs"]
        ],
        "recent_changes": [
            {
                "version": r["version"],
                "released": r["released"],
                "entries": [
                    {"text": e["text"][:300], "issue_refs": e["issue_refs"], "identifiers": e["identifiers"]}
                    for e in r["entries"]
                ],
            }
            for r in docs["releases"][:RECENT_WINDOW]
        ],
    }
    problems = validate_inventory(inventory, Path(repo_path).resolve())
    if problems:
        raise ValueError("Inventory failed its self-check:\n" + "\n".join(problems))
    return inventory


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "data/repository/click"
    scan = scan_repository(target)
    source = analyze_source(target, scan)
    public = {a["name"] for a in source["public_api"]}
    tests = analyze_tests(target, scan, public)
    docs = analyze_docs_and_changelog(target, scan, public)
    inventory = build_inventory(target, scan, source, tests, docs, _load_metadata())
    _write_json(INVENTORY_PATH, inventory)

    summary = {
        "repository": inventory["repository"],
        "public_apis": len(inventory["public_apis"]),
        "symbols": len(inventory["symbols"]),
        "sample_symbols": inventory["symbols"][:4],
        "self_check": "passed",
        "written_to": str(INVENTORY_PATH),
        "file_size_kb": round(INVENTORY_PATH.stat().st_size / 1024, 1),
    }
    print(json.dumps(summary, indent=2))