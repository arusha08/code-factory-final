"""Unified Workstream B End-to-End Pipeline Orchestrator (B12).

Coordinates reference patch generation (B9), blind feature-test generation (B10),
and automated Nop/Oracle validation & self-repair (B11) in a single reproducible CLI
(`--mode auto|live|replay`). Preserves already-validated task artifacts unless
`--force-regenerate` is explicitly requested.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from task_factory.generation.solution_generator import generate_reference_patches
from task_factory.generation.test_generator import generate_feature_tests
from task_factory.validation.repair_loop import validate_and_repair_all

TASKS_ROOT = Path("data/tasks")


def _all_artifacts_exist_and_valid(tasks_root: Path = TASKS_ROOT) -> bool:
    if not tasks_root.is_dir():
        return False
    task_dirs = sorted(p for p in tasks_root.iterdir() if p.is_dir())
    if not task_dirs:
        return False
    for tdir in task_dirs:
        spec_p = tdir / "task_spec.json"
        patch_p = tdir / "reference.patch"
        gen_p = tdir / "generation_result.json"
        val_p = tdir / "validation_result.json"
        test_files = list((tdir / "tests").glob("test_*.py"))
        if not (spec_p.is_file() and patch_p.is_file() and gen_p.is_file() and val_p.is_file() and test_files):
            return False
        val_data = json.loads(val_p.read_text(encoding="utf-8"))
        if val_data.get("status") != "passed" or val_data.get("failed", 1) != 0:
            return False
    return True


def run_workstream_b_pipeline(
    *,
    mode: str = "auto",
    tasks_root: Path = TASKS_ROOT,
    config_path: str = "config/model_config.yaml",
    force_regenerate: bool = False,
    force_validate: bool = False,
) -> dict:
    os.environ["LLM_MODE"] = mode

    if not force_regenerate and _all_artifacts_exist_and_valid(tasks_root):
        print(
            f"=== [B9/B10] Validated patches & feature tests already present in {tasks_root.as_posix()} (mode={mode}) -> reusing ===",
            file=sys.stderr,
            flush=True,
        )
        sol_summary = {
            "schema_version": "1.0",
            "status": "reused_validated_artifacts",
            "llm_summary": {"mode": mode, "provider_calls": 0, "cache_hits": 0},
            "patches_generated": len(list(tasks_root.glob("*/reference.patch"))),
        }
        test_summary = {
            "schema_version": "1.0",
            "status": "reused_validated_artifacts",
            "llm_summary": {"mode": mode, "provider_calls": 0, "cache_hits": 0},
            "test_suites_generated": len(list(tasks_root.glob("*/tests/test_*.py"))),
        }
    else:
        print(f"=== [B9] Generating reference patches in {tasks_root.as_posix()} (mode={mode}) ===", file=sys.stderr, flush=True)
        sol_summary = generate_reference_patches(tasks_root=tasks_root, config_path=config_path)

        print(f"=== [B10] Generating blind feature tests in {tasks_root.as_posix()} (mode={mode}) ===", file=sys.stderr, flush=True)
        test_summary = generate_feature_tests(tasks_root=tasks_root, config_path=config_path)

    print(f"=== [B11] Validating & verifying all tasks in {tasks_root.as_posix()} (mode={mode}) ===", file=sys.stderr, flush=True)
    val_summary = validate_and_repair_all(tasks_root=tasks_root, config_path=config_path, force=force_validate)

    total_calls = (
        sol_summary["llm_summary"]["provider_calls"]
        + test_summary["llm_summary"]["provider_calls"]
        + val_summary["llm_summary"]["provider_calls"]
    )
    total_hits = (
        sol_summary["llm_summary"]["cache_hits"]
        + test_summary["llm_summary"]["cache_hits"]
        + val_summary["llm_summary"]["cache_hits"]
    )

    return {
        "schema_version": "1.0",
        "mode": mode,
        "tasks_root": tasks_root.as_posix(),
        "total_provider_calls": total_calls,
        "total_cache_hits": total_hits,
        "all_tasks_passed": val_summary["all_passed"],
        "stages": {
            "B9_solution_generation": sol_summary,
            "B10_feature_test_generation": test_summary,
            "B11_validation_and_repair": val_summary,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Workstream B automated task factory pipeline.")
    parser.add_argument(
        "--mode",
        choices=["auto", "live", "replay"],
        default="auto",
        help="LLM execution mode (auto=cache->provider, replay=strictly offline cache)",
    )
    parser.add_argument("--tasks-root", type=Path, default=TASKS_ROOT)
    parser.add_argument("--config", default="config/model_config.yaml")
    parser.add_argument("--force-regenerate", action="store_true")
    parser.add_argument("--force-validate", action="store_true")
    args = parser.parse_args()

    result = run_workstream_b_pipeline(
        mode=args.mode,
        tasks_root=args.tasks_root,
        config_path=args.config,
        force_regenerate=args.force_regenerate,
        force_validate=args.force_validate,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()