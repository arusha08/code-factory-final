
from __future__ import annotations

import shutil
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET

from pathlib import Path


CLICK_BASE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
CLICK_REPOSITORY_URLS = {
    "https://github.com/pallets/click",
    "https://github.com/pallets/click.git",
}
DEFAULT_IMAGE = "click-task-env:8.5.1"


def _result(
    *,
    status: str,
    exit_code: int | None,
    duration: float,
    log_path: Path,
    failure_details: dict | None = None,
    failing_tests: list[str] | None = None,
    passed: int = 0,
    failed: int = 0,
    skipped: int = 0,
) -> dict:
    return {
        "status": status,
        "exit_code": exit_code,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "duration_seconds": round(duration, 3),
        "failing_tests": failing_tests or [],
        "log_path": str(log_path),
        "failure_details": failure_details,
    }


def _parse_junit(junit_path: Path) -> dict:
    root = ET.parse(junit_path).getroot()

    test_cases = root.findall(".//testcase")

    passed = 0
    failed = 0
    skipped = 0
    failing_tests = []
    feature_failures = []
    regression_failures = []

    for case in test_cases:
        name = case.attrib.get("name", "unknown")
        classname = case.attrib.get("classname", "")
        file_name = case.attrib.get("file", "")
        identifier = f"{classname}::{name}"

        failure = case.find("failure")
        error = case.find("error")
        skip = case.find("skipped")

        if failure is not None or error is not None:
            failed += 1
            failing_tests.append(identifier)

            if "task_factory_generated" in file_name or (
                "task_factory_generated" in classname
            ):
                feature_failures.append(identifier)
            else:
                regression_failures.append(identifier)

        elif skip is not None:
            skipped += 1
        else:
            passed += 1

    return {
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "failing_tests": failing_tests,
        "feature_test_failures": feature_failures,
        "regression_test_failures": regression_failures,
    }


def run_tests_in_container(
    *,
    repo_url: str,
    base_commit: str,
    patch_path: str | None,
    test_files: list[str],
    timeout_seconds: int = 600,
    image: str = DEFAULT_IMAGE,
    output_dir: str = "output/validation",
) -> dict:
    """Run Click regression and generated feature tests in a fresh container."""

    started = time.monotonic()

    run_dir = Path(output_dir).resolve() / f"run_{uuid.uuid4().hex[:10]}"
    input_dir = run_dir / "input"
    results_dir = run_dir / "results"

    input_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)

    log_path = run_dir / "runner.log"
    junit_path = results_dir / "junit.xml"

    def finish_error(message: str, exit_code: int | None = None) -> dict:
        log_path.write_text(message + "\n", encoding="utf-8")
        return _result(
            status="error",
            exit_code=exit_code,
            duration=time.monotonic() - started,
            log_path=log_path,
            failure_details={"runner_error": message},
        )

    # Check that this runner is being used with the intended repository.
    if repo_url.rstrip("/") not in CLICK_REPOSITORY_URLS:
        return finish_error(f"Unsupported repository URL: {repo_url}")

    if base_commit != CLICK_BASE_COMMIT:
        return finish_error(
            f"Unexpected base commit: {base_commit}. "
            f"Expected {CLICK_BASE_COMMIT}."
        )

    # Stage generated tests for mounting into Click's tests directory.
    if not test_files:
        return finish_error("At least one generated test file is required.")

    seen_names = set()

    for file_name in test_files:
        source = Path(file_name).resolve()

        if not source.is_file():
            return finish_error(f"Test file does not exist: {source}")

        if source.suffix != ".py":
            return finish_error(f"Expected a Python test file: {source}")

        if source.name in seen_names:
            return finish_error(
                f"Duplicate test filename: {source.name}"
            )

        seen_names.add(source.name)
        shutil.copy2(source, input_dir / source.name)

    # Stage an optional reference patch.
    if patch_path is not None:
        patch = Path(patch_path).resolve()

        if not patch.is_file():
            return finish_error(f"Patch file does not exist: {patch}")

        patch_bytes = patch.read_bytes().replace(bytes((13, 10)), bytes((10,)))
        (input_dir / 'patch.diff').write_bytes(patch_bytes)

    # Check the image's actual Git commit before applying anything.
    shell_script = f"""
set -e

actual_commit="$(git rev-parse HEAD 2>/dev/null)" || {{
    echo "RUNNER_SETUP_ERROR: Git commit unavailable inside image."
    exit 90
}}

if [ "$actual_commit" != "{CLICK_BASE_COMMIT}" ]; then
    echo "RUNNER_SETUP_ERROR: Image contains unexpected commit: $actual_commit"
    exit 91
fi

if [ -f /task-input/patch.diff ]; then
    if ! git apply --check /task-input/patch.diff; then
        echo "RUNNER_SETUP_ERROR: Reference patch cannot be applied."
        exit 92
    fi

    if ! git apply /task-input/patch.diff; then
        echo "RUNNER_SETUP_ERROR: Reference patch application failed."
        exit 93
    fi
fi

mkdir -p tests/task_factory_generated
cp /task-input/*.py tests/task_factory_generated/

python -m pytest tests -q --junitxml=/results/junit.xml
"""

    command = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "-v",
        f"{input_dir}:/task-input:ro",
        "-v",
        f"{results_dir}:/results",
        image,
        "sh",
        "-lc",
        shell_script,
    ]

    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )

    except subprocess.TimeoutExpired as exc:
        output = (exc.stdout or "") + "\n" + (exc.stderr or "")
        log_path.write_text(output, encoding="utf-8", errors="replace")

        return _result(
            status="error",
            exit_code=None,
            duration=time.monotonic() - started,
            log_path=log_path,
            failure_details={
                "runner_error": f"Container timed out after {timeout_seconds} seconds."
            },
        )

    except FileNotFoundError:
        return finish_error(
            "Docker CLI was not found. Check that Docker Desktop is running."
        )

    output = (completed.stdout or "") + "\n" + (completed.stderr or "")
    log_path.write_text(output, encoding="utf-8", errors="replace")

    # Setup failures are different from ordinary test failures.
    if "RUNNER_SETUP_ERROR:" in output:
        return _result(
            status="error",
            exit_code=completed.returncode,
            duration=time.monotonic() - started,
            log_path=log_path,
            failure_details={"runner_error": output[-5000:]},
        )

    if not junit_path.is_file():
        return _result(
            status="error",
            exit_code=completed.returncode,
            duration=time.monotonic() - started,
            log_path=log_path,
            failure_details={
                "runner_error": "Pytest did not produce a JUnit XML report.",
                "failure_excerpt": "\n".join(output.splitlines()[-50:]),
            },
        )

    try:
        summary = _parse_junit(junit_path)
    except (ET.ParseError, OSError) as exc:
        return _result(
            status="error",
            exit_code=completed.returncode,
            duration=time.monotonic() - started,
            log_path=log_path,
            failure_details={"runner_error": f"Could not parse JUnit XML: {exc}"},
        )

    status = "passed" if completed.returncode == 0 else "failed"

    return _result(
        status=status,
        exit_code=completed.returncode,
        duration=time.monotonic() - started,
        log_path=log_path,
        passed=summary["passed"],
        failed=summary["failed"],
        skipped=summary["skipped"],
        failing_tests=summary["failing_tests"],
        failure_details={
            "feature_test_failures": summary["feature_test_failures"],
            "regression_test_failures": summary["regression_test_failures"],
            "failure_excerpt": "\n".join(output.splitlines()[-50:]),
            "junit_path": str(junit_path),
        },
    )
