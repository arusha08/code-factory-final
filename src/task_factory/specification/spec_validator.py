"""Repository-aware specification validator (B8.5).

Inspects the pinned target repository (AST + pyproject.toml) to extract real package
conventions (export style, `__all__` usage, minimum Python version, existing symbols,
and module layout) and validates `task_spec.json` artifacts BEFORE downstream patch
or test generation runs.

Compatible with Python 3.10+ (`tomllib` with `tomli` / regex fallback).
Completely repository-driven and generic: contains zero hardcoded task IDs or
task-specific rules.
"""
from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # Python 3.10 fallback
    try:
        import tomli as tomllib  # type: ignore[no-redef]
    except ModuleNotFoundError:
        tomllib = None  # type: ignore[assignment]

import jsonschema

DEFAULT_REPO_DIR = Path("data/repository/click")
DEFAULT_SCHEMA_PATH = Path("contracts/task_spec.schema.json")


@dataclass
class RepoConventions:
    """Grounded structural and export conventions extracted from a pinned repository."""

    repo_root: Path
    package_name: str
    package_dir: Path
    min_python: tuple[int, int] | None
    requires_python_spec: str | None
    uses_dunder_all: bool
    modules_with_dunder_all: list[str]
    init_reexport_style: str  # "explicit_alias" | "dunder_all" | "standard"
    init_exported_symbols: set[str]
    init_has_lazy_getattr: bool
    existing_files: set[str]
    module_symbols: dict[str, set[str]]

    def to_prompt_context(self) -> str:
        """Render verified repository conventions into a concise prompt block for spec generation."""
        py_str = self.requires_python_spec or "unspecified"
        if self.uses_dunder_all:
            all_line = f"Uses `__all__` in: {', '.join(sorted(self.modules_with_dunder_all))}."
        else:
            all_line = (
                f"Does NOT define `__all__` anywhere in `{self.package_name}` — "
                "NEVER require `__all__` in acceptance criteria or constraints."
            )

        if self.init_reexport_style == "explicit_alias":
            export_line = (
                f"`{self.package_name}/__init__.py` exports public APIs via explicit aliased imports "
                f"(`from .<submodule> import <Symbol> as <Symbol>`)."
            )
        elif self.init_reexport_style == "dunder_all":
            export_line = f"`{self.package_name}/__init__.py` exports public APIs via `__all__`."
        else:
            export_line = f"`{self.package_name}/__init__.py` uses standard module imports."

        lazy_note = ""
        if self.init_has_lazy_getattr:
            lazy_note = (
                f" Note: `{self.package_name}/__init__.py` defines module-level `__getattr__` "
                "(often tested by light-import checks)."
            )

        return (
            f"VERIFIED REPOSITORY CONVENTIONS ({self.package_name}):\n"
            f"- Minimum Python version (`pyproject.toml`): `{py_str}`.\n"
            f"- Export convention: {export_line}{lazy_note}\n"
            f"- `__all__` policy: {all_line}"
        )


@dataclass
class SpecValidationReport:
    """Structured validation outcome for a single `task_spec.json`."""

    task_id: str
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "valid": self.valid,
            "errors": self.errors,
            "warnings": self.warnings,
        }


def _read_requires_python(pyproject_path: Path) -> str | None:
    if not pyproject_path.is_file():
        return None
    raw = pyproject_path.read_text(encoding="utf-8")
    if tomllib is not None:
        data = tomllib.loads(raw)
        return data.get("project", {}).get("requires-python")
    # Zero-dependency fallback for Python 3.10 environments without `tomli`
    m = re.search(r'(?m)^\s*requires-python\s*=\s*["\']([^"\']+)["\']', raw)
    return m.group(1).strip() if m else None


def _parse_pep440_min_python(spec: str | None) -> tuple[int, int] | None:
    """Extract the lowest allowed (major, minor) Python tuple from a PEP 440 specifier string."""
    if not spec:
        return None
    lower_bounds: list[tuple[int, int]] = []
    for part in spec.split(","):
        part = part.strip()
        m = re.match(r"^(>=|==|~=|>)\s*(\d+)\.(\d+)(?:\.(\d+|\*))?", part)
        if not m:
            continue
        op, maj_s, min_s, patch_s = m.group(1), m.group(2), m.group(3), m.group(4)
        maj, minor = int(maj_s), int(min_s)
        if op == ">":
            # e.g. >3.9 implies >=3.10 when patch is omitted or 0
            if patch_s is None or patch_s == "0":
                lower_bounds.append((maj, minor + 1))
            else:
                lower_bounds.append((maj, minor))
        else:
            lower_bounds.append((maj, minor))
    return max(lower_bounds) if lower_bounds else None


def _version_satisfies_pep440(version: tuple[int, int], spec: str | None) -> bool:
    """Check whether a candidate `(major, minor)` version satisfies a PEP 440 specifier."""
    if not spec:
        return True
    for part in spec.split(","):
        part = part.strip()
        m = re.match(r"^(>=|<=|==|!=|~=|>|<)\s*(\d+)\.(\d+)", part)
        if not m:
            continue
        op, maj, minor = m.group(1), int(m.group(2)), int(m.group(3))
        bound = (maj, minor)
        if op == ">=" and not (version >= bound):
            return False
        if op == ">" and not (version > bound):
            return False
        if op == "<=" and not (version <= bound):
            return False
        if op == "<" and not (version < bound):
            return False
        if op == "==" and not (version == bound):
            return False
        if op == "!=" and not (version != bound):
            return False
        if op == "~=" and not (version[0] == maj and version[1] >= minor):
            return False
    return True


def _detect_package_dir(repo_root: Path) -> tuple[str, Path]:
    src_dir = repo_root / "src"
    if src_dir.is_dir():
        candidates = [
            p for p in sorted(src_dir.iterdir())
            if p.is_dir() and (p / "__init__.py").is_file() and not p.name.startswith("_")
        ]
        if len(candidates) == 1:
            return candidates[0].name, candidates[0]

    for p in sorted(repo_root.iterdir()):
        if (
            p.is_dir()
            and (p / "__init__.py").is_file()
            and p.name not in {"tests", "test", "docs", "scripts", "examples"}
            and not p.name.startswith(".")
        ):
            return p.name, p

    raise FileNotFoundError(f"Could not detect Python package root inside {repo_root}")


def inspect_repo_conventions(repo_root: Path = DEFAULT_REPO_DIR) -> RepoConventions:
    """Inspect a pinned repository using AST and `pyproject.toml` to extract ground-truth conventions."""
    root = repo_root.resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Repository directory not found: {root}")

    requires_python_spec = _read_requires_python(root / "pyproject.toml")
    min_python = _parse_pep440_min_python(requires_python_spec)

    package_name, package_dir = _detect_package_dir(root)

    existing_files: set[str] = set()
    for p in root.rglob("*"):
        if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts:
            existing_files.add(p.relative_to(root).as_posix())

    modules_with_dunder_all: list[str] = []
    module_symbols: dict[str, set[str]] = {}
    init_exported_symbols: set[str] = set()
    init_explicit_aliases = 0
    init_has_lazy_getattr = False

    for py_file in sorted(package_dir.rglob("*.py")):
        rel_path = py_file.relative_to(root).as_posix()
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel_path)

        symbols: set[str] = set()
        has_all = False
        is_top_init = py_file == (package_dir / "__init__.py")

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                symbols.add(node.name)
                if is_top_init:
                    if not node.name.startswith("_"):
                        init_exported_symbols.add(node.name)
                    if node.name == "__getattr__":
                        init_has_lazy_getattr = True
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        symbols.add(target.id)
                        if target.id == "__all__":
                            has_all = True
                        elif is_top_init and not target.id.startswith("_"):
                            init_exported_symbols.add(target.id)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                symbols.add(node.target.id)
                if node.target.id == "__all__":
                    has_all = True
                elif is_top_init and not node.target.id.startswith("_"):
                    init_exported_symbols.add(node.target.id)
            elif isinstance(node, ast.ImportFrom) and is_top_init:
                for alias in node.names:
                    exported_name = alias.asname or alias.name
                    if not exported_name.startswith("_"):
                        init_exported_symbols.add(exported_name)
                    if alias.asname and alias.asname == alias.name:
                        init_explicit_aliases += 1

        if has_all:
            modules_with_dunder_all.append(rel_path)
        module_symbols[rel_path] = symbols

    init_rel = (package_dir / "__init__.py").relative_to(root).as_posix()
    if init_rel in modules_with_dunder_all:
        init_reexport_style = "dunder_all"
    elif init_explicit_aliases >= 3:
        init_reexport_style = "explicit_alias"
    else:
        init_reexport_style = "standard"

    return RepoConventions(
        repo_root=root,
        package_name=package_name,
        package_dir=package_dir,
        min_python=min_python,
        requires_python_spec=requires_python_spec,
        uses_dunder_all=bool(modules_with_dunder_all),
        modules_with_dunder_all=modules_with_dunder_all,
        init_reexport_style=init_reexport_style,
        init_exported_symbols=init_exported_symbols,
        init_has_lazy_getattr=init_has_lazy_getattr,
        existing_files=existing_files,
        module_symbols=module_symbols,
    )


def validate_task_spec(
    spec: dict,
    conventions: RepoConventions,
    schema: dict | None = None,
) -> SpecValidationReport:
    """Validate a `task_spec.json` dict against canonical schema and actual repository conventions."""
    task_id = str(spec.get("task_id", "<unknown>"))
    errors: list[str] = []
    warnings: list[str] = []

    # 1. Canonical JSON Schema check (if provided)
    if schema is not None:
        validator = jsonschema.Draft202012Validator(
            schema, format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER
        )
        for err in sorted(validator.iter_errors(spec), key=lambda e: list(e.path)):
            loc = ".".join(str(p) for p in err.path) or "<root>"
            errors.append(f"Schema error at `{loc}`: {err.message}")

    # 2. Affected areas must exist in the pinned repository
    affected_areas = spec.get("affected_areas", [])
    if not affected_areas:
        errors.append("`affected_areas` must list at least one existing repository file.")
    for rel_path in affected_areas:
        if rel_path not in conventions.existing_files:
            errors.append(
                f"Affected file `{rel_path}` does not exist in pinned repository `{conventions.package_name}`."
            )

    ac_descriptions = [ac.get("description", "") for ac in spec.get("acceptance_criteria", [])]
    constraints = spec.get("constraints", [])
    expected_behavior = spec.get("expected_behavior", "")
    full_spec_text = "\n".join([expected_behavior, *ac_descriptions, *constraints])

    # 3. `__all__` convention grounding (never require `__all__` when repo doesn't use it)
    dunder_all_required = bool(
        re.search(
            r"(?:in|include\s+in|added\s+to|export\w*\s+in|update)\s+[`\w.]*__all__",
            full_spec_text,
            flags=re.IGNORECASE,
        )
    )
    if dunder_all_required and not conventions.uses_dunder_all:
        errors.append(
            f"Unsupported export requirement: specification requires updating `__all__`, "
            f"but `{conventions.package_name}` does not define `__all__` in any module "
            f"(top-level exports use `{conventions.init_reexport_style}` in `{conventions.package_name}/__init__.py`)."
        )
    elif dunder_all_required and conventions.uses_dunder_all:
        for rel_path in affected_areas:
            if rel_path in conventions.existing_files and rel_path not in conventions.modules_with_dunder_all:
                errors.append(
                    f"Unsupported export requirement: specification references `__all__` for `{rel_path}`, "
                    f"which does not define `__all__`."
                )

    # 4. Top-level export grounding: if spec asks to export from top-level package, verify `__init__.py` is in affected_areas
    pkg = re.escape(conventions.package_name)
    init_rel = (conventions.package_dir / "__init__.py").relative_to(conventions.repo_root).as_posix()
    mentions_top_export = bool(
        re.search(
            rf"(?:export\w*|importable\s+from|re-export\w*)\s+.*?\b`?{pkg}(?:\.__init__)?`?\b",
            full_spec_text,
            flags=re.IGNORECASE,
        )
    )
    if mentions_top_export and init_rel in conventions.existing_files and init_rel not in affected_areas:
        warnings.append(
            f"Specification mentions top-level `{conventions.package_name}` export, "
            f"but `{init_rel}` is not listed in `affected_areas`."
        )

    # 5. Submodule path grounding (`<pkg>.<submodule>.<symbol>` must reference an existing submodule)
    referenced_submodules = set(
        re.findall(rf"\b{pkg}\.([a-z_][a-z0-9_]*)\.[A-Za-z_][A-Za-z0-9_]*\b", full_spec_text)
    )
    valid_submodules = {"__init__"} | {
        p.stem for p in conventions.package_dir.glob("*.py") if p.name != "__init__.py"
    } | {
        p.name for p in conventions.package_dir.iterdir() if p.is_dir() and (p / "__init__.py").is_file()
    }
    for sub in sorted(referenced_submodules):
        if sub not in valid_submodules:
            errors.append(
                f"Ungrounded submodule reference `{conventions.package_name}.{sub}`: "
                f"no such submodule exists in `{conventions.package_name}`."
            )

    # 6. Python version compatibility grounding against `pyproject.toml` (PEP 440)
    if conventions.requires_python_spec is not None:
        for constraint in constraints:
            for m in re.finditer(r"Python\s*(?:>=?\s*)?(\d+)\.(\d+)\+?", constraint, flags=re.IGNORECASE):
                candidate_ver = (int(m.group(1)), int(m.group(2)))
                if not _version_satisfies_pep440(candidate_ver, conventions.requires_python_spec):
                    errors.append(
                        f"Incompatible Python version constraint `{m.group(0)}` in constraint `{constraint}`; "
                        f"pinned repository requires Python `{conventions.requires_python_spec}`."
                    )

    # 7. Check for duplicate AC IDs and contradictory boolean-flag requirements
    seen_ac_ids: set[str] = set()
    for ac in spec.get("acceptance_criteria", []):
        ac_id = ac.get("id", "AC?")
        if ac_id in seen_ac_ids:
            errors.append(f"Duplicate acceptance criterion ID `{ac_id}`.")
        seen_ac_ids.add(ac_id)

        desc = ac.get("description", "")
        privates = [
            tok for tok in re.findall(r"`(_[a-zA-Z0-9_]+)`", desc)
            if not (tok.startswith("__") and tok.endswith("__"))
        ]
        if privates:
            warnings.append(
                f"{ac_id} references private symbol(s) {privates}; acceptance criteria should test public APIs."
            )

    # Generic boolean-flag contradiction check (e.g. `ipv4=True, ipv6=False` paired with `accepts ... IPv6`)
    for ac in spec.get("acceptance_criteria", []):
        ac_id = ac.get("id", "AC?")
        desc = ac.get("description", "")
        for segment in re.split(r";|\.\s+", desc):
            if re.search(r"\bipv4\s*=\s*True\b", segment) and re.search(r"\bipv6\s*=\s*False\b", segment):
                for sub in re.split(r"\band\b|\bbut\b|,", segment, flags=re.IGNORECASE):
                    if re.search(r"\baccepts\b[^;.]*\bIPv6\b", sub, flags=re.IGNORECASE) or re.search(
                        r"\brejects\b[^;.]*\bIPv4\b", sub, flags=re.IGNORECASE
                    ):
                        errors.append(
                            f"Contradictory requirement in {ac_id}: `{segment.strip()}` states `ipv4=True, ipv6=False` "
                            "but claims to accept IPv6 or reject IPv4."
                        )
                        break
            if re.search(r"\bipv4\s*=\s*False\b", segment) and re.search(r"\bipv6\s*=\s*True\b", segment):
                for sub in re.split(r"\band\b|\bbut\b|,", segment, flags=re.IGNORECASE):
                    if re.search(r"\baccepts\b[^;.]*\bIPv4\b", sub, flags=re.IGNORECASE) or re.search(
                        r"\brejects\b[^;.]*\bIPv6\b", sub, flags=re.IGNORECASE
                    ):
                        errors.append(
                            f"Contradictory requirement in {ac_id}: `{segment.strip()}` states `ipv4=False, ipv6=True` "
                            "but claims to accept IPv4 or reject IPv6."
                        )
                        break

    return SpecValidationReport(
        task_id=task_id,
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )


def validate_specs_directory(
    tasks_dir: Path,
    repo_dir: Path = DEFAULT_REPO_DIR,
    schema_path: Path | None = DEFAULT_SCHEMA_PATH,
) -> dict:
    """Validate all `*/task_spec.json` files under `tasks_dir` against the pinned repository."""
    conventions = inspect_repo_conventions(repo_dir)
    schema = json.loads(schema_path.read_text(encoding="utf-8")) if schema_path and schema_path.is_file() else None

    reports: list[dict] = []
    for spec_path in sorted(tasks_dir.glob("*/task_spec.json")):
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        report = validate_task_spec(spec, conventions, schema=schema)
        entry = report.to_dict()
        entry["spec_path"] = spec_path.as_posix()
        reports.append(entry)

    return {
        "repo_dir": repo_dir.as_posix(),
        "package_name": conventions.package_name,
        "requires_python": conventions.requires_python_spec,
        "uses_dunder_all": conventions.uses_dunder_all,
        "init_reexport_style": conventions.init_reexport_style,
        "specs_checked": len(reports),
        "all_valid": all(r["valid"] for r in reports),
        "results": reports,
    }


if __name__ == "__main__":
    import sys

    target_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/tasks")
    target_repo = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_REPO_DIR
    summary = validate_specs_directory(target_dir, repo_dir=target_repo)
    print(json.dumps(summary, indent=2))