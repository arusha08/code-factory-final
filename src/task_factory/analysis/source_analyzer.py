"""Source analyzer: reads the package source with `ast` and its live public API.

Read-only. The only repository code that runs is `import <package>`, inside a
separate subprocess, to list the package's public names.
"""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

from task_factory.analysis._env import target_python

# Runs in a subprocess: imports the package and lists its public names.
_DIR_SCRIPT = r'''
import importlib, inspect, json, sys
pkg = importlib.import_module(sys.argv[1])
out = []
for name in sorted(dir(pkg)):
    if name.startswith("_"):
        continue
    try:
        obj = getattr(pkg, name)
    except Exception:
        continue
    if inspect.ismodule(obj) or type(obj).__module__ == "__future__":
        continue
    if inspect.isclass(obj):
        kind = "class"
    elif inspect.isroutine(obj):
        kind = "function"
    else:
        kind = "constant"
    sig = None
    if kind != "constant":
        try:
            sig = str(inspect.signature(obj))
        except (TypeError, ValueError):
            sig = None
    doc = (inspect.getdoc(obj) or "").split(chr(10) * 2)[0].replace(chr(10), " ")[:300]
    out.append({
        "name": name,
        "kind": kind,
        "defined_in": getattr(obj, "__module__", None),
        "defined_name": getattr(obj, "__name__", name),
        "signature": sig,
        "doc": doc,
        "value_type": type(obj).__name__ if kind == "constant" else None,
    })
print(json.dumps({"package_file": pkg.__file__, "names": out}))
'''


def _doc(node: ast.AST) -> str:
    """First paragraph of the docstring, on one line, capped at 300 characters."""
    doc = ast.get_docstring(node) or ""
    return doc.split("\n\n")[0].replace("\n", " ").strip()[:300]


def _span(node: ast.AST) -> tuple[int, int]:
    """First and last line of a class/function, including its decorators."""
    start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
    return start, node.end_lineno


def _function_info(node: ast.FunctionDef | ast.AsyncFunctionDef) -> dict:
    decorators = [ast.unparse(d) for d in node.decorator_list]
    start, end = _span(node)
    returns = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    prefix = "async " if isinstance(node, ast.AsyncFunctionDef) else ""
    is_dunder = node.name.startswith("__") and node.name.endswith("__")
    return {
        "name": node.name,
        "signature": f"{prefix}{node.name}({ast.unparse(node.args)}){returns}",
        "decorators": decorators,
        "is_overload": any(d.split(".")[-1] == "overload" for d in decorators),
        "is_private": node.name.startswith("_") and not is_dunder,
        "docstring": _doc(node),
        "line_start": start,
        "line_end": end,
    }


def _module_name(rel_path: str) -> str:
    """'src/click/core.py' -> 'click.core'; 'src/click/__init__.py' -> 'click'."""
    parts = Path(rel_path).with_suffix("").parts
    if parts and parts[0] == "src":
        parts = parts[1:]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _analyze_file(path: Path, rel: str) -> dict:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
    classes, functions, variables, all_names = [], [], [], None
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            start, end = _span(node)
            classes.append({
                "name": node.name,
                "bases": [ast.unparse(b) for b in node.bases],
                "decorators": [ast.unparse(d) for d in node.decorator_list],
                "is_private": node.name.startswith("_"),
                "docstring": _doc(node),
                "line_start": start,
                "line_end": end,
                "methods": [
                    _function_info(n) for n in node.body
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                ],
            })
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append(_function_info(node))
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            if node.value is None:
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    variables.append({
                        "name": target.id,
                        "line": node.lineno,
                        "value_preview": ast.unparse(node.value)[:120],
                    })
                    if target.id == "__all__":
                        try:
                            all_names = list(ast.literal_eval(node.value))
                        except (ValueError, SyntaxError):
                            pass
    return {
        "module": _module_name(rel),
        "docstring": _doc(tree),
        "all": all_names,
        "classes": classes,
        "functions": functions,
        "variables": variables,
    }


def _public_names(repo: Path, package_name: str) -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(repo / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [target_python(), "-c", _DIR_SCRIPT, package_name],
        cwd=repo, env=env, capture_output=True, text=True, timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Could not import '{package_name}':\n{proc.stderr}")
    data = json.loads(proc.stdout)
    package_file = Path(data["package_file"]).resolve()
    if repo.resolve() not in package_file.parents:
        raise RuntimeError(
            f"Imported '{package_name}' from {package_file}, not from {repo}. "
            "Refusing to analyse the wrong copy."
        )
    return data


def _locate(entry: dict, files: dict) -> tuple[str | None, int | None, int | None]:
    """Find the source file and line range that define a public name."""
    path = next((p for p, info in files.items() if info["module"] == entry["defined_in"]), None)
    if path is None:
        return None, None, None
    info = files[path]
    for cls in info["classes"]:
        if cls["name"] == entry["defined_name"]:
            return path, cls["line_start"], cls["line_end"]
    for fn in info["functions"]:
        if fn["name"] == entry["defined_name"] and not fn["is_overload"]:
            return path, fn["line_start"], fn["line_end"]
    for var in info["variables"]:
        if var["name"] == entry["name"]:
            return path, var["line"], var["line"]
    return path, None, None


def analyze_source(repo_path: str, scan_results: dict, package_name: str = "click") -> dict:
    """Analyse source files (AST) and the live public API of the package."""
    repo = Path(repo_path).resolve()

    files = {}
    for entry in scan_results["source_files"]:
        rel = entry["path"]
        files[rel] = _analyze_file(repo / rel, rel)

    public_api = []
    for item in _public_names(repo, package_name)["names"]:
        source_file, line_start, line_end = _locate(item, files)
        public_api.append({
            "name": item["name"],
            "kind": item["kind"],
            "module": package_name,
            "signature": f"{item['name']}{item['signature']}" if item["signature"] else None,
            "description": item["doc"],
            "value_type": item["value_type"],
            "source_file": source_file,
            "line_start": line_start,
            "line_end": line_end,
        })

    return {"schema_version": "1.0", "files": files, "public_api": public_api}


if __name__ == "__main__":
    from task_factory.analysis.repo_scanner import scan_repository

    target = sys.argv[1] if len(sys.argv) > 1 else "data/repository/click"
    result = analyze_source(target, scan_repository(target))

    out_path = Path("data/intermediate/source_analysis.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

    api = result["public_api"]
    kinds: dict[str, int] = {}
    for a in api:
        kinds[a["kind"]] = kinds.get(a["kind"], 0) + 1
    summary = {
        "interpreter": target_python(),
        "files_parsed": len(result["files"]),
        "classes": sum(len(f["classes"]) for f in result["files"].values()),
        "functions": sum(len(f["functions"]) for f in result["files"].values()),
        "public_names": len(api),
        "by_kind": kinds,
        "unresolved": [a["name"] for a in api if a["source_file"] is None or a["line_start"] is None],
        "samples": [a for a in api if a["name"] in ("STRING", "option")],
        "written_to": str(out_path),
    }
    print(json.dumps(summary, indent=2))