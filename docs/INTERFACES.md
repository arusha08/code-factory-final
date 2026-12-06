# Code Factory — Workstream Interfaces

**Status:** Reconciled for integration  
**Repository:** Click 8.5.1  
**Baseline commit:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`

## 1. Canonical contracts

The following JSON Schemas are authoritative. Do not independently redefine their fields in implementation code.

| File | Purpose |
|---|---|
| `contracts/repository_inventory.schema.json` | Validates repository inventory |
| `contracts/task_spec.schema.json` | Validates generated task specifications |
| `contracts/generation_result.schema.json` | Validates reference-patch and feature-test generation results |
| `contracts/validation_result.schema.json` | Validates Docker validation results |

All JSON objects must conform to their corresponding schema. Do not add undeclared properties where the schema specifies `additionalProperties: false`.

## 2. Repository baseline

- Repository: `https://github.com/pallets/click`
- Version: `8.5.1`
- Required baseline commit: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- Validation must use this exact baseline.
- Do not silently use the current upstream branch or a different Click version.

The baseline commit has been independently verified against the local repository.

## 3. Task specification

**Owner:** Workstream B

Each task specification must conform to `contracts/task_spec.schema.json`.

Required information includes:
- Unique `task_id`
- `task_type` set to `feature_development`
- Repository URL and exact baseline commit
- Clear title and problem statement
- Explicit expected behavior
- Acceptance criteria represented as objects with unique IDs such as `AC1`, `AC2`

Acceptance criteria must be objectively testable. Avoid vague criteria such as "works correctly" or "handles edge cases."

Each task must describe a distinct, meaningful feature or behavior that is not already implemented by the baseline repository.

## 4. Reference implementation and feature tests

**Owner:** Workstream B

For each task, generate:

1. A task specification.
2. A reference implementation patch against the exact baseline.
3. Feature tests that verify the task's acceptance criteria.

### Required separation

The feature-test generator must NOT receive the reference implementation patch or reference implementation source.

The tests must be derived from the task specification and expected behavior, not copied from the reference implementation.

Every acceptance criterion must be covered by at least one feature test. Identify coverage in test docstrings, for example:

```python
def test_example_behavior():
    """COVERS: AC1, AC2"""
    ...
```

Tests must verify observable behavior rather than implementation-specific details wherever possible.

### Output paths

Use the following logical paths in generation results:

- Task specifications: `data/tasks/<task_id>/task_spec.json`
- Reference patches: `data/tasks/<task_id>/reference.patch`
- Feature tests: `data/tasks/<task_id>/tests/`

The exact output paths recorded in `generation_result.json` must match the files actually produced.

## 5. Generation result contract

Each task's generation result must conform to `contracts/generation_result.schema.json`.

It records:
- `task_id`
- `spec_path`
- `solution_patch_path` (may be `null` if not yet generated)
- `feature_test_paths`
- Optional generation metadata and feedback

Do not invent additional result fields. In particular, use the exact field names defined by the schema.

## 6. Docker validation runner

**Owner:** Workstream A

Implementation:

`src/task_factory/validation/docker_runner.py`

Canonical function signature:

```python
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
    ...
```

### Runner behavior

1. Verify the repository URL and exact baseline commit.
2. Start a fresh container using the configured Click validation image.
3. Verify the checked-out repository commit.
4. If a reference patch is supplied, check and apply it.
5. Copy generated feature tests into:

   `tests/task_factory_generated/`

6. Run the repository test suite using pytest.
7. Collect the test result, logs and failure information.
8. Return a dictionary conforming to `contracts/validation_result.schema.json`.

The container runs with network access disabled. The validation image must already contain the pinned Click checkout and required test dependencies.

### Validation result fields

Use the canonical schema fields:

- `status`
- `exit_code`
- `passed`
- `failed`
- `skipped`
- `duration_seconds`
- `failing_tests`
- `log_path`
- `failure_details`

`status` must be one of `passed`, `failed`, or `error`.

Use `failure_details` for structured failure information. Do not introduce `failure_excerpt`.

### Validation interpretation

- **Reference-patch validation:** Apply the reference patch and run the generated feature tests alongside the repository suite. The feature tests should pass, and existing tests should not regress.
- **Baseline validation:** Run the repository suite without the reference patch when checking that the tests or environment do not introduce regressions. Feature tests for a new feature are not expected to pass against an unmodified baseline.
- **Failure:** A failing feature test indicates the reference implementation does not satisfy the task tests. A failure in existing repository tests indicates a possible regression.
- **Error:** Infrastructure, setup, timeout, or result-collection failures must not be reported as ordinary feature failures.

## 7. Harbor packaging

**Owner:** Workstream A, with Workstream B supplying task artifacts.

Harbor task packaging is a separate layer from the internal Code Factory contracts.

Each packaged task must contain the Harbor-required task files and configuration, including:

- `task.toml`
- `instruction.md`
- `environment/`
- `solution/`
- `tests/`

The packaging layer translates the internal task specification, reference patch and feature tests into the Harbor task structure. Do not modify the canonical internal schemas merely to match Harbor's task format.

For separate-verifier tasks:
- The verifier has its own test environment.
- Declared artifacts must be collected and made available to the verifier.
- The verifier must actually test the task's produced artifact or the intended patched repository state; merely collecting an artifact is not sufficient evidence of correctness.
- Avoid relying on runtime network access to obtain the baseline repository.

## 8. Integration sequence

For each of the five selected tasks:

1. Workstream B delivers the task specification.
2. Validate the specification against `task_spec.schema.json`.
3. Workstream B delivers the reference patch and feature tests.
4. Validate the generation result against `generation_result.schema.json`.
5. Workstream A runs reference-patch validation using the Docker runner.
6. Review failures and fix the task, patch or tests as appropriate.
7. Package the validated task for Harbor.
8. Run Harbor validation and record the result against `validation_result.schema.json`.

Do not mark a task complete merely because its specification or reference patch exists. A task is complete only after its feature tests, repository regression checks and Harbor packaging have been validated.

## 9. Important implementation rules

- Keep all five tasks pinned to the same Click baseline.
- Do not allow the feature-test generator to access the reference patch.
- Ensure every acceptance criterion has test coverage.
- Keep internal schemas and Harbor packaging formats separate.
- Preserve logs and validation outputs for reproducibility.
- Do not report a smoke test on a temporary example task as proof that the five real Click tasks are complete.
