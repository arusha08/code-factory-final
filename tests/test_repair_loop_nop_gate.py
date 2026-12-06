import sys
import json
from pathlib import Path
import pytest
from task_factory.validation import repair_loop


def test_nop_collection_error_is_rejected(tmp_path, monkeypatch):
    tasks_root = tmp_path / "tasks"
    tdir = tasks_root / "click-sample-task"
    (tdir / "tests").mkdir(parents=True)
    (tdir / "logs").mkdir(parents=True)

    spec_path = tdir / "task_spec.json"
    spec_path.write_text(json.dumps({
        "task_id": "click-sample-task",
        "affected_areas": ["src/click/types.py"],
        "acceptance_criteria": [{"id": "AC1", "description": "Works."}],
    }), encoding="utf-8")

    patch_path = tdir / "reference.patch"
    patch_path.write_text("diff --git a/src/click/types.py b/src/click/types.py\n", encoding="utf-8")

    test_path = tdir / "tests" / "test_sample.py"
    test_path.write_text("def test_one():\n    pass\n", encoding="utf-8")

    gen_res_path = tdir / "generation_result.json"
    gen_res_path.write_text(json.dumps({
        "task_id": "click-sample-task",
        "spec_path": spec_path.as_posix(),
        "solution_patch_path": patch_path.as_posix(),
        "feature_test_paths": [test_path.as_posix()],
        "feedback": {"ac_count": 1},
    }), encoding="utf-8")

    def fake_run_local_pytest(*, log_path: Path, **kwargs):
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(
            "==== ERRORS ====\n____ ERROR collecting tests/task_factory_generated/test_sample.py ____\nImportError\n",
            encoding="utf-8",
        )
        return {
            "status": "failed",
            "exit_code": 2,
            "passed": 0,
            "failed": 1,
            "skipped": 0,
            "duration_seconds": 0.1,
            "failing_tests": ["tests/task_factory_generated/test_sample.py"],
            "log_path": log_path.as_posix(),
            "failure_details": {"exit_code": 2, "failing_tests": [], "output_tail": "ImportError"},
        }

    monkeypatch.setattr(repair_loop, "_run_local_pytest", fake_run_local_pytest)
    with pytest.raises(RuntimeError, match="failed during pytest collection/import"):
        repair_loop.validate_and_repair_all(tasks_root=tasks_root, click_python=Path(sys.executable), force=True)
