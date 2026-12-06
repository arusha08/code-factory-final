"""Automated Validation & Self-Repair Loop (B11).

Validates every generated task against Click 8.5.1:
1. Nop check (unpatched baseline): feature tests MUST fail.
2. Oracle check (reference.patch applied): feature tests + targeted existing Click regression tests MUST pass.
3. Bounded self-repair (up to `max_retries`): feeds structured `failure_details` to the LLM
   to fix `reference.patch` (preserving test independence) and re-validates.
4. Emits canonical `validation_result.json` conforming to `contracts/validation_result.schema.json`
   (using `failure_details`, never `failure_excerpt`).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import jsonschema

from task_factory.generation.solution_generator import (
    ReferenceSolutionPayload,
    SYSTEM_PROMPT as SOLUTION_SYSTEM_PROMPT,
    _apply_hunks,
    _ensure_clean_baseline,
    _focused_excerpt,
    _git,
)
from task_factory.utils.llm_client import LLMClient

TASKS_ROOT = Path("data/tasks")
REPO_DIR = Path("data/repository/click")
VAL_SCHEMA_PATH = Path("contracts/validation_result.schema.json")
CLICK_PYTHON = Path(".venv-click/Scripts/python.exe")

REGRESSION_TEST_MAP = {
    "src/click/types.py": ["tests/test_types.py", "tests/test_options.py", "tests/test_arguments.py"],
    "src/click/formatting.py": ["tests/test_formatting.py", "tests/test_info_dict.py"],
    "src/click/utils.py": ["tests/test_utils.py", "tests/test_compat.py"],
    "src/click/exceptions.py": ["tests/test_basic.py", "tests/test_context.py"],
}


def _validate_validation_result(data: dict, schema: dict) -> None:
    validator = jsonschema.Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
    if errors:
        formatted = "; ".join(
            f"{'.'.join(str(p) for p in err.path) or '<root>'}: {err.message}"
            for err in errors
        )
        raise ValueError(f"ValidationResult failed canonical schema validation: {formatted}")


def _parse_pytest_summary(output: str) -> tuple[int, int, int, list[str]]:
    passed = failed = skipped = 0
    m_pass = re.search(r"(\d+)\s+passed", output)
    m_fail = re.search(r"(\d+)\s+failed", output)
    m_err = re.search(r"(\d+)\s+error", output)
    m_skip = re.search(r"(\d+)\s+skipped", output)
    if m_pass:
        passed = int(m_pass.group(1))
    if m_fail:
        failed += int(m_fail.group(1))
    if m_err:
        failed += int(m_err.group(1))
    if m_skip:
        skipped = int(m_skip.group(1))

    failing_tests = re.findall(r"^FAILED\s+(\S+)", output, flags=re.MULTILINE)
    if not failing_tests:
        failing_tests = re.findall(r"^ERROR\s+(\S+)", output, flags=re.MULTILINE)
    return passed, failed, skipped, failing_tests


def _run_local_pytest(
    *,
    repo: Path,
    click_python: Path,
    patch_path: Path | None,
    feature_test_paths: list[Path],
    extra_repo_tests: list[str],
    log_path: Path,
) -> dict:
    """Execute pytest inside `.venv-click` with guaranteed cleanup of patches and staged tests."""
    _ensure_clean_baseline(repo)
    staged_dir = repo / "tests" / "task_factory_generated"
    start = time.perf_counter()

    try:
        if patch_path is not None:
            subprocess.run(
                ["git", "apply", str(patch_path.resolve())],
                cwd=repo,
                check=True,
                capture_output=True,
                text=True,
            )

        staged_dir.mkdir(parents=True, exist_ok=True)
        staged_rel_paths: list[str] = []
        for tf in feature_test_paths:
            dest = staged_dir / tf.name
            shutil.copy2(tf, dest)
            staged_rel_paths.append(f"tests/task_factory_generated/{tf.name}")

        targets = staged_rel_paths + [t for t in extra_repo_tests if (repo / t).is_file()]
        cmd = [str(click_python.resolve()), "-m", "pytest", "-q", "--tb=short", *targets]
        proc = subprocess.run(
            cmd,
            cwd=repo,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        duration = round(time.perf_counter() - start, 3)
        combined = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")

        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(combined, encoding="utf-8")

        passed, failed, skipped, failing_tests = _parse_pytest_summary(combined)
        status = "passed" if proc.returncode == 0 and failed == 0 else "failed"
        if proc.returncode not in (0, 1) and passed == 0 and failed == 0:
            status = "error"

        failure_details = None
        if status != "passed":
            failure_details = {
                "exit_code": proc.returncode,
                "failing_tests": failing_tests,
                "output_tail": combined[-3500:],
            }

        return {
            "status": status,
            "exit_code": proc.returncode,
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "duration_seconds": duration,
            "failing_tests": failing_tests,
            "log_path": log_path.as_posix(),
            "failure_details": failure_details,
        }
    finally:
        if staged_dir.exists():
            shutil.rmtree(staged_dir, ignore_errors=True)
        _git(repo, "checkout", "--", ".")
        _git(repo, "clean", "-fd", "tests/task_factory_generated")


def _repair_patch(
    *,
    client: LLMClient,
    repo: Path,
    spec: dict,
    current_patch_text: str,
    failure_details: dict,
    attempt: int,
) -> str:
    """Ask the LLM to repair `reference.patch` given `failure_details` (never touching feature tests)."""
    affected = spec["affected_areas"]
    file_blocks: list[str] = []
    for rel in affected:
        content = (repo / rel).read_text(encoding="utf-8")
        excerpt = _focused_excerpt(rel, content)
        file_blocks.append(f"=== FILE: {rel} ===\n```python\n{excerpt}\n```")

    ac_text = "\n".join(f"- {ac['id']}: {ac['description']}" for ac in spec["acceptance_criteria"])
    user_prompt = (
        f"REPAIR ATTEMPT {attempt} FOR TASK: {spec['task_id']}\n"
        f"TITLE: {spec['title']}\n\n"
        f"EXPECTED BEHAVIOR:\n{spec['expected_behavior']}\n\n"
        f"ACCEPTANCE CRITERIA:\n{ac_text}\n\n"
        f"PREVIOUS PATCH THAT FAILED VALIDATION:\n```diff\n{current_patch_text}\n```\n\n"
        f"STRUCTURED FAILURE DETAILS FROM PYTEST:\n```json\n{json.dumps(failure_details, indent=2)}\n```\n\n"
        f"ORIGINAL CLICK 8.5.1 FILE EXCERPTS:\n\n" + "\n\n".join(file_blocks) + "\n\n"
        "Provide corrected `search_block` -> `replace_block` hunks against the ORIGINAL Click 8.5.1 files "
        "so all feature tests and existing Click tests pass with zero warnings."
    )

    payload = client.generate(
        stage="solution",
        system=SOLUTION_SYSTEM_PROMPT,
        user=user_prompt,
        schema=ReferenceSolutionPayload,
    )

    try:
        _ensure_clean_baseline(repo)
        _apply_hunks(repo, affected, payload.hunks)
        new_diff = _git(repo, "diff")
        if not new_diff.strip():
            raise RuntimeError("Repair generated an empty diff.")
        return new_diff
    finally:
        _git(repo, "checkout", "--", ".")


def validate_and_repair_all(
    tasks_root: Path = TASKS_ROOT,
    repo_dir: Path = REPO_DIR,
    click_python: Path = CLICK_PYTHON,
    schema_path: Path = VAL_SCHEMA_PATH,
    config_path: str = "config/model_config.yaml",
    max_retries: int = 3,
    force: bool = False,
) -> dict:
    repo = repo_dir.resolve()
    if not click_python.is_file():
        raise FileNotFoundError(f"Target Click interpreter not found: {click_python}")
    val_schema = json.loads(schema_path.read_text(encoding="utf-8"))
    client = LLMClient(config_path=config_path)

    summary_tasks: list[dict] = []

    for gen_res_path in sorted(tasks_root.glob("*/generation_result.json")):
        gen_res = json.loads(gen_res_path.read_text(encoding="utf-8"))
        task_id = gen_res["task_id"]
        val_out_path = tasks_root / task_id / "validation_result.json"

        # Skip tasks that already passed validation unless force=True
        if not force and val_out_path.is_file():
            existing_val = json.loads(val_out_path.read_text(encoding="utf-8"))
            if existing_val.get("status") == "passed":
                fb = gen_res.get("feedback") or {}
                print(
                    f"[{task_id}] Already validated -> Oracle=passed ({existing_val['passed']} passed) | skipping",
                    file=sys.stderr,
                    flush=True,
                )
                summary_tasks.append({
                    "task_id": task_id,
                    "nop_status": fb.get("nop_status", "failed"),
                    "nop_failed": fb.get("ac_count", 0),
                    "oracle_status": "passed",
                    "oracle_passed": existing_val["passed"],
                    "oracle_failed": existing_val["failed"],
                    "repair_attempts": fb.get("repair_attempts", 0),
                    "validation_result_path": val_out_path.as_posix(),
                })
                continue

        spec = json.loads(Path(gen_res["spec_path"]).read_text(encoding="utf-8"))
        patch_path = Path(gen_res["solution_patch_path"])
        test_paths = [Path(p) for p in gen_res["feature_test_paths"]]

        extra_tests: list[str] = ["tests/test_imports.py"]
        for area in spec.get("affected_areas", []):
            for t in REGRESSION_TEST_MAP.get(area, []):
                if t not in extra_tests:
                    extra_tests.append(t)

        # 1. Nop check (patch_path=None): new feature tests MUST fail on unpatched Click 8.5.1
        nop_log = tasks_root / task_id / "logs" / "nop_validation.log"
        nop_res = _run_local_pytest(
            repo=repo,
            click_python=click_python,
            patch_path=None,
            feature_test_paths=test_paths,
            extra_repo_tests=[],
            log_path=nop_log,
        )
        _validate_validation_result(nop_res, val_schema)
        nop_log_text = nop_log.read_text(encoding="utf-8") if nop_log.is_file() else ""
        if "ERROR collecting " in nop_log_text or "Interrupted:" in nop_log_text:
            raise RuntimeError(
                f"[{task_id}] Nop validation failed during pytest collection/import instead of test execution! "
                "Ensure generated feature tests import new symbols inside test functions, not at module top level."
            )
        if nop_res["status"] == "passed":
            raise RuntimeError(
                f"[{task_id}] Nop validation unexpectedly PASSED on unpatched Click 8.5.1!"
            )

        # 2. Oracle check + bounded repair loop (up to max_retries)
        oracle_res: dict = {}
        repair_attempts = 0
        for attempt in range(max_retries + 1):
            oracle_log = tasks_root / task_id / "logs" / f"oracle_attempt_{attempt}.log"
            oracle_res = _run_local_pytest(
                repo=repo,
                click_python=click_python,
                patch_path=patch_path,
                feature_test_paths=test_paths,
                extra_repo_tests=extra_tests,
                log_path=oracle_log,
            )
            _validate_validation_result(oracle_res, val_schema)

            if oracle_res["status"] == "passed":
                break

            if attempt < max_retries:
                repair_attempts += 1
                print(
                    f"[{task_id}] Oracle failed (attempt {attempt + 1}/{max_retries + 1}): "
                    f"{oracle_res['failing_tests']} -> running repair...",
                    file=sys.stderr,
                    flush=True,
                )
                current_diff = patch_path.read_text(encoding="utf-8")
                repaired_diff = _repair_patch(
                    client=client,
                    repo=repo,
                    spec=spec,
                    current_patch_text=current_diff,
                    failure_details=oracle_res["failure_details"] or {},
                    attempt=repair_attempts,
                )
                with patch_path.open("w", encoding="utf-8", newline="\n") as f:
                    f.write(repaired_diff)

        with val_out_path.open("w", encoding="utf-8", newline="\n") as f:
            json.dump(oracle_res, f, indent=2, ensure_ascii=False)
            f.write("\n")

        gen_res["feedback"]["nop_status"] = nop_res["status"]
        gen_res["feedback"]["oracle_status"] = oracle_res["status"]
        gen_res["feedback"]["repair_attempts"] = repair_attempts
        with gen_res_path.open("w", encoding="utf-8", newline="\n") as f:
            json.dump(gen_res, f, indent=2, ensure_ascii=False)
            f.write("\n")

        print(
            f"[{task_id}] Nop={nop_res['status']} ({nop_res['failed']} failed) | "
            f"Oracle={oracle_res['status']} ({oracle_res['passed']} passed, {oracle_res['failed']} failed) | "
            f"Repairs={repair_attempts}",
            file=sys.stderr,
            flush=True,
        )
        summary_tasks.append({
            "task_id": task_id,
            "nop_status": nop_res["status"],
            "nop_failed": nop_res["failed"],
            "oracle_status": oracle_res["status"],
            "oracle_passed": oracle_res["passed"],
            "oracle_failed": oracle_res["failed"],
            "repair_attempts": repair_attempts,
            "validation_result_path": val_out_path.as_posix(),
        })

    return {
        "schema_version": "1.0",
        "llm_summary": client.summary(),
        "tasks_validated": len(summary_tasks),
        "all_passed": all(t["oracle_status"] == "passed" for t in summary_tasks),
        "tasks": summary_tasks,
    }


if __name__ == "__main__":
    force_flag = "--force" in sys.argv[1:]
    summary = validate_and_repair_all(force=force_flag)
    print(json.dumps(summary, indent=2))