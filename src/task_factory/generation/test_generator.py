"""Blind feature-test generator (B10): generates independent pytest suites from task_spec.json ONLY.

Strictly isolated from reference.patch and modified repository source.
Verifies 100% acceptance-criterion coverage via AST docstring inspection (`COVERS: AC1, ...`)
and emits canonical `generation_result.json` validated against `contracts/generation_result.schema.json`.
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

import jsonschema
from pydantic import BaseModel, Field

from task_factory.utils.llm_client import LLMClient

TASKS_ROOT = Path("data/tasks")
GEN_RESULT_SCHEMA_PATH = Path("contracts/generation_result.schema.json")
COVERS_RE = re.compile(r"COVERS:\s*([A-Z0-9_,\s\-–]+)")
RANGE_RE = re.compile(r"^AC(\d+)\s*[-–]\s*AC(\d+)$")


class GeneratedTestSuitePayload(BaseModel):
    test_code: str = Field(
        description="Complete, standalone pytest module testing every acceptance criterion via public APIs and CliRunner"
    )
    coverage_summary: str = Field(
        description="Brief mapping of test functions to AC1..ACn"
    )


SYSTEM_PROMPT = """You are a senior QA & Python test engineer writing independent pytest feature tests for `pallets/click` 8.5.1.

You ONLY have the task specification (`task_spec.json`). You do NOT have access to any reference implementation.
Write tests strictly against the public APIs, signatures, and observable behaviors defined in the specification.

Rules you MUST obey:
1. Every test function (`def test_...():`) MUST include a docstring starting with explicit comma-separated IDs like `COVERS: AC1` or `COVERS: AC1, AC2` (NEVER use ranges like `AC1-AC6`).
2. Write dedicated, focused test functions so EVERY acceptance criterion (`AC1` through `ACn`) in `task_spec.json` is explicitly listed in at least one test docstring and thoroughly asserted.
3. Test BOTH direct Python API calls (importing from `click` and `click.<submodule>`) AND end-to-end CLI usage via `from click.testing import CliRunner` where applicable (e.g., `ParamType` options, `UsageError` exit code 2 and stderr output).
4. Use `tmp_path` pytest fixture for any filesystem tests (e.g., `find_file_upwards`) so tests leave zero artifacts behind.
5. Do NOT use unregistered pytest markers (`pyproject.toml` rejects unregistered markers) and emit zero warnings (`filterwarnings=error`).
6. Do NOT test private helper functions (`_...`); test only the public symbols and behaviors documented in `expected_behavior` and `acceptance_criteria`.
7. NEVER import newly introduced feature classes, functions, or constants at module top level (e.g. do NOT write `from click.types import NewSymbol` or `from click import NewSymbol` at the top of the file). Only import existing baseline modules like `import click` and `from click.testing import CliRunner` at module top level; import new feature symbols INSIDE individual `def test_...():` functions so pytest collects all tests cleanly on the unpatched baseline (NOP) and fails inside test execution rather than at collection time."""


def _slug_to_test_filename(task_id: str) -> str:
    clean = task_id.removeprefix("click-").replace("-", "_")
    return f"test_{clean}.py"


def _expand_ac_tokens(raw_group: str) -> list[str]:
    tokens: list[str] = []
    for part in raw_group.split(","):
        item = part.strip()
        if not item:
            continue
        rm = RANGE_RE.match(item)
        if rm:
            start, end = int(rm.group(1)), int(rm.group(2))
            if start <= end:
                tokens.extend(f"AC{i}" for i in range(start, end + 1))
                continue
        tokens.append(item)
    return tokens


def _collect_baseline_symbols(repo_dir: Path) -> set[str]:
    """Return all top-level and submodule public symbol names present in the baseline package."""
    pkg_src = repo_dir / "src" / "click"
    if not pkg_src.is_dir():
        return set()
    known: set[str] = set()
    for py_file in pkg_src.rglob("*.py"):
        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                known.add(node.name)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        known.add(target.id)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                known.add(node.target.id)
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    known.add(alias.asname or alias.name)
    return known


def _verify_test_code_and_coverage(
    code: str,
    required_acs: list[str],
    baseline_symbols: set[str] | None = None,
) -> tuple[list[str], dict[str, list[str]]]:
    """Parse test_code with AST, ensure valid Python, check NOP import safety, and verify 100% AC coverage."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        raise ValueError(f"Generated test code has a SyntaxError: {exc}") from exc

    if baseline_symbols:
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and node.module and (
                node.module == "click" or node.module.startswith("click.")
            ):
                for alias in node.names:
                    if alias.name != "*" and alias.name not in baseline_symbols:
                        raise ValueError(
                            f"Module-level import `from {node.module} import {alias.name}` imports a new "
                            "feature symbol at collection time, which breaks pytest collection during NOP. "
                            "Import new symbols inside individual `def test_...():` functions instead."
                        )

    test_to_acs: dict[str, list[str]] = {}
    covered: set[str] = set()

    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            doc = ast.get_docstring(node) or ""
            match = COVERS_RE.search(doc)
            if not match:
                raise ValueError(
                    f"Test function '{node.name}' is missing a 'COVERS: AC...' docstring."
                )
            ac_ids = _expand_ac_tokens(match.group(1))
            test_to_acs[node.name] = ac_ids
            covered.update(ac_ids)

    if not test_to_acs:
        raise ValueError("Generated test module contains zero `test_*` functions.")

    missing = [ac for ac in required_acs if ac not in covered]
    if missing:
        raise ValueError(f"Missing test coverage for acceptance criteria: {missing}")

    return list(test_to_acs.keys()), test_to_acs


def _validate_generation_result(data: dict, schema: dict) -> None:
    validator = jsonschema.Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
    if errors:
        formatted = "; ".join(
            f"{'.'.join(str(p) for p in err.path) or '<root>'}: {err.message}"
            for err in errors
        )
        raise ValueError(f"GenerationResult failed canonical schema validation: {formatted}")


def generate_feature_tests(
    tasks_root: Path = TASKS_ROOT,
    schema_path: Path = GEN_RESULT_SCHEMA_PATH,
    config_path: str = "config/model_config.yaml",
    repo_dir: Path = Path("data/repository/click"),
) -> dict:
    gen_schema = json.loads(schema_path.read_text(encoding="utf-8"))
    baseline_symbols = _collect_baseline_symbols(repo_dir)
    client = LLMClient(config_path=config_path)
    results: list[dict] = []

    spec_paths = sorted(tasks_root.glob("*/task_spec.json"))
    for spec_path in spec_paths:
        # Blind isolation: read ONLY task_spec.json (never reference.patch or repo source)
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        task_id = spec["task_id"]
        required_acs = [ac["id"] for ac in spec["acceptance_criteria"]]
        ac_text = "\n".join(f"- {ac['id']}: {ac['description']}" for ac in spec["acceptance_criteria"])
        constraints_text = "\n".join(f"- {c}" for c in spec.get("constraints", []))

        base_prompt = (
            f"TASK ID: {task_id}\n"
            f"TITLE: {spec['title']}\n\n"
            f"PROBLEM STATEMENT:\n{spec['problem_statement']}\n\n"
            f"EXPECTED BEHAVIOR:\n{spec['expected_behavior']}\n\n"
            f"ACCEPTANCE CRITERIA (ALL MUST BE COVERED WITH EXPLICIT COMMA-SEPARATED `COVERS: AC1, AC2` DOCSTRINGS):\n{ac_text}\n\n"
            f"CONSTRAINTS:\n{constraints_text}\n\n"
            "Write the complete, self-contained pytest file."
        )

        feedback_note = ""
        code = ""
        test_names: list[str] = []
        coverage_map: dict[str, list[str]] = {}

        for attempt in range(3):
            user_prompt = base_prompt + feedback_note
            payload = client.generate(
                stage="tests",
                system=SYSTEM_PROMPT,
                user=user_prompt,
                schema=GeneratedTestSuitePayload,
            )
            code = payload.test_code.replace("\r\n", "\n")
            if not code.endswith("\n"):
                code += "\n"
            try:
                test_names, coverage_map = _verify_test_code_and_coverage(
                    code, required_acs, baseline_symbols=baseline_symbols
                )
                break
            except ValueError as exc:
                if attempt == 2:
                    raise
                feedback_note = (
                    f"\n\nPREVIOUS ATTEMPT FAILED VALIDATION: {exc}\n"
                    f"Ensure every single criterion in {required_acs} is explicitly listed in a "
                    f"`COVERS: AC...` docstring (comma-separated, no ranges) and tested."
                )

        test_filename = _slug_to_test_filename(task_id)
        test_path = tasks_root / task_id / "tests" / test_filename
        test_path.parent.mkdir(parents=True, exist_ok=True)
        with test_path.open("w", encoding="utf-8", newline="\n") as f:
            f.write(code)

        patch_path = tasks_root / task_id / "reference.patch"
        gen_result = {
            "task_id": task_id,
            "spec_path": spec_path.as_posix(),
            "solution_patch_path": patch_path.as_posix() if patch_path.is_file() else None,
            "feature_test_paths": [test_path.as_posix()],
            "generated_by": f"workstream-b:{client.provider_name}",
            "feedback": {
                "ac_count": len(required_acs),
                "test_count": len(test_names),
                "ac_coverage_complete": True,
                "coverage_map": coverage_map,
            },
        }
        _validate_generation_result(gen_result, gen_schema)

        gen_result_path = tasks_root / task_id / "generation_result.json"
        with gen_result_path.open("w", encoding="utf-8", newline="\n") as f:
            json.dump(gen_result, f, indent=2, ensure_ascii=False)
            f.write("\n")

        print(
            f"[{task_id}] Generated {test_path.as_posix()} ({len(test_names)} tests covering {len(required_acs)}/{len(required_acs)} ACs)",
            file=sys.stderr,
            flush=True,
        )
        results.append({
            "task_id": task_id,
            "test_path": test_path.as_posix(),
            "generation_result_path": gen_result_path.as_posix(),
            "test_count": len(test_names),
            "ac_coverage": f"{len(required_acs)}/{len(required_acs)}",
            "schema_valid": True,
        })

    return {
        "schema_version": "1.0",
        "llm_summary": client.summary(),
        "test_suites_generated": len(results),
        "suites": results,
    }


if __name__ == "__main__":
    summary = generate_feature_tests()
    print(json.dumps(summary, indent=2))