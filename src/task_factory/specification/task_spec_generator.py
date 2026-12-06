"""Task specification generator (B8): expands selected candidates into canonical task_spec.json files.

Inspects the pinned target repository for ground-truth conventions (Python version,
export mechanism, `__all__` usage, existing modules) and validates every generated
specification against both `contracts/task_spec.schema.json` and `spec_validator.py`
before downstream patch/test generation.
"""
from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field

from task_factory.discovery.novelty_and_selector import _derive_unique_task_id
from task_factory.specification.spec_validator import (
    DEFAULT_REPO_DIR,
    inspect_repo_conventions,
    validate_task_spec,
)
from task_factory.utils.llm_client import LLMClient

SELECTED_PATH = Path("data/intermediate/selected_candidates.json")
INVENTORY_PATH = Path("data/inventory/repo_inventory.json")
SCHEMA_PATH = Path("contracts/task_spec.schema.json")
TASKS_ROOT = Path("data/tasks")

REPO_URL = "https://github.com/pallets/click"
BASE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"

TASK_ID_MAP = {
    "CAND_002": "click-email-param-type",
    "CAND_004": "click-format-table",
    "CAND_006": "click-format-dl",
    "CAND_008": "click-find-file-upwards",
    "CAND_010": "click-validation-error-collection",
}

CANDIDATE_CLARIFICATIONS = {
    "CAND_002": (
        "MANDATORY DESIGN CLARIFICATIONS FOR CAND_002 (Email):\n"
        "- Do NOT claim full RFC 5321/5322 compliance. Define exact, deterministic validation rules:\n"
        "  1. Reject non-strings if not already a string (or convert/validate cleanly), reject empty/whitespace-only strings, and reject strings containing whitespace or control characters.\n"
        "  2. Require exactly one '@' separating a non-empty local part (1..64 chars) and a non-empty domain part (1..253 chars).\n"
        "  3. Local part: allow ASCII letters, digits, and `!#$%&'*+-/=?^_`{|}~.` without leading, trailing, or consecutive dots.\n"
        "  4. Domain part: must contain at least one '.' separating non-empty labels (1..63 chars each, alphanumeric and hyphens only, no leading/trailing hyphen on any label, TLD at least 2 alphabetic characters).\n"
        "- Export both `EmailParamType` (subclass of `click.ParamType` with `name = 'email'`) and singleton instance `EMAIL = EmailParamType()` (matching Click's `STRING`, `INT`, `FLOAT`, `BOOL`, `UUID` convention) in `click.types` and `click.__init__`.\n"
        "- On invalid input, call `self.fail(...)` raising `click.BadParameter` with a clear message."
    ),
    "CAND_004": (
        "MANDATORY DESIGN CLARIFICATIONS FOR CAND_004 (format_table):\n"
        "- Signature: `format_table(rows: Sequence[Sequence[Any]], headers: Sequence[str] | None = None, padding: int = 2, align: Sequence[str] | None = None) -> str` in `click.formatting` and exported in `click.__init__`.\n"
        "- Empty input behavior: if both `rows` is empty and `headers` is None or empty, return `''` (empty string). If `headers` is provided and `rows` is empty, render only the header row.\n"
        "- Ragged / inconsistent row lengths: deterministically pad shorter rows with empty strings `''` to match the maximum column count across `headers` and all `rows` (never raise IndexError on ragged rows).\n"
        "- Column widths are computed from the maximum `len(str(cell))` in each column; columns are separated by `' ' * padding` with no trailing whitespace on output lines, joined by `'\\n'`."
    ),
    "CAND_006": (
        "MANDATORY DESIGN CLARIFICATIONS FOR CAND_006 (format_dl):\n"
        "- Reuse Click's existing `HelpFormatter.write_dl()` implementation in `src/click/formatting.py` rather than duplicating definition-list layout/wrapping logic.\n"
        "- Signature: `format_dl(rows: Sequence[tuple[str, str]], col_max: int = 30, col_spacing: int = 2, width: int | None = None) -> str` in `click.formatting` and exported in `click.__init__`.\n"
        "- Internally instantiate `HelpFormatter(width=width)` (defaulting to Click's standard `HelpFormatter` width when `width is None`), call `formatter.write_dl(rows, col_max=col_max, col_spacing=col_spacing)`, and return `formatter.getvalue().rstrip('\\n')` (or `''` when `rows` is empty)."
    ),
    "CAND_008": (
        "MANDATORY DESIGN CLARIFICATIONS FOR CAND_008 (find_file_upwards):\n"
        "- Signature: `find_file_upwards(filename: str, start_dir: str | os.PathLike[str] | None = None, stop_dir: str | os.PathLike[str] | None = None) -> str | None` in `click.utils` and exported in `click.__init__`.\n"
        "- Exact filename matching ONLY (no glob/wildcard expansion). Reject empty `filename` or filenames containing path separators (`/` or `\\\\`) with `ValueError`.\n"
        "- Search-start and stop behavior: default `start_dir` to `os.getcwd()`, resolve `start_dir` to an absolute path (if `start_dir` points to a file, start from its parent directory), and walk upwards parent-by-parent checking `(current / filename).is_file()` until reaching `stop_dir` (inclusive, if provided) or the filesystem root (`parent == current`). Return the matched file path as `str`, or `None` if not found."
    ),
    "CAND_010": (
        "MANDATORY DESIGN CLARIFICATIONS FOR CAND_010 (ValidationErrorCollection):\n"
        "- Inherit directly from `click.UsageError` in `src/click/exceptions.py` and export in `click.__init__`.\n"
        "- Constructor: `ValidationErrorCollection(errors: Sequence[str | click.UsageError], message: str | None = None, ctx: Context | None = None)`.\n"
        "- Store `self.errors: list[click.UsageError]` (converting plain `str` items into `click.UsageError(item, ctx=ctx)` while preserving `UsageError`/`BadParameter` instances).\n"
        "- Formatting & exit behavior: inherit `exit_code = 2` from `UsageError`. Format `self.message` (and `format_message()`) deterministically as a header line (`message or f'{len(self.errors)} validation error(s):'`) followed by bulleted/numbered lines for each error's formatted message, so Click's standard `CliRunner` exception handling prints all collected errors and exits with code 2."
    ),
}

DEFAULT_DESIGN_CLARIFICATIONS = (
    "MANDATORY DESIGN CLARIFICATIONS:\n"
    "- Define exact, unambiguous public function/class signatures, parameter names, default values, type annotations, and return types.\n"
    "- Specify deterministic edge-case behavior (empty inputs, invalid inputs, boundary values) and exact exception classes/messages raised.\n"
    "- Ensure every new public symbol is defined in its target submodule (`click.<submodule>`) and re-exported at top level in `click.__init__` without requiring `__all__`."
)


class AcceptanceCriterionModel(BaseModel):
    id: str = Field(description="Sequential ID: 'AC1', 'AC2', 'AC3', etc.")
    description: str = Field(
        description="Concrete, objectively testable requirement verifiable via pytest without inspecting internals"
    )


class GeneratedSpecPayload(BaseModel):
    title: str = Field(description="Clear, concise feature title")
    problem_statement: str = Field(
        description="Detailed problem statement explaining the developer need in Click 8.5.1"
    )
    expected_behavior: str = Field(
        description="Complete specification of public signatures, types, return values, edge cases, errors, and exports"
    )
    acceptance_criteria: list[AcceptanceCriterionModel] = Field(
        description="5 to 7 objectively testable acceptance criteria with sequential IDs AC1..ACn"
    )
    constraints: list[str] = Field(
        description="Implementation and compatibility constraints grounded in repository conventions"
    )
    affected_areas: list[str] = Field(
        description="Exact relative file paths in Click modified by this feature"
    )
    evidence: list[str] = Field(
        description="Repository inventory evidence justifying why this feature is novel and safe to add"
    )


SYSTEM_PROMPT = """You are a principal Python library engineer writing canonical benchmark task specifications for `click` 8.5.1.

Your specification will be used independently by:
1. A reference solution generator (to implement the feature cleanly against Click 8.5.1).
2. A blind feature-test generator (which NEVER sees the reference patch and writes pytest tests solely from your specification).

Therefore, your `expected_behavior` and `acceptance_criteria` MUST be completely unambiguous, deterministic, and self-contained:
- Specify exact function/class names, parameter names, default values, type annotations, return types, and module export paths (`click.<module>` and `click.__init__`).
- Strictly follow the VERIFIED REPOSITORY CONVENTIONS provided in the prompt (for example, never require `__all__` if the repository does not use `__all__`, and never specify a Python version lower than `pyproject.toml`).
- Specify exact edge-case behavior (empty inputs, invalid inputs, boundary values) and exact exception classes raised.
- Write 5 to 7 concrete acceptance criteria (`AC1`, `AC2`, ...) that test observable public behavior only (never private helper names).
- Obey all mandatory design clarifications provided for the candidate."""


def generate_task_specs(
    selected_path: Path = SELECTED_PATH,
    inventory_path: Path = INVENTORY_PATH,
    schema_path: Path = SCHEMA_PATH,
    tasks_root: Path = TASKS_ROOT,
    repo_dir: Path = DEFAULT_REPO_DIR,
    config_path: str = "config/model_config.yaml",
    max_spec_retries: int = 2,
) -> dict:
    selected_doc = json.loads(selected_path.read_text(encoding="utf-8"))
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    canonical_schema = json.loads(schema_path.read_text(encoding="utf-8"))
    conventions = inspect_repo_conventions(repo_dir)
    repo_context = conventions.to_prompt_context()

    client = LLMClient(config_path=config_path)
    generated_specs: list[dict] = []
    reserved_ids: set[str] = set()

    for cand in selected_doc["selected_candidates"]:
        cand_id = cand["candidate_id"]
        if cand.get("task_id"):
            task_id = cand["task_id"]
        elif cand_id in TASK_ID_MAP and TASK_ID_MAP[cand_id] not in reserved_ids:
            task_id = TASK_ID_MAP[cand_id]
        else:
            task_id = _derive_unique_task_id(cand, reserved_ids)
        reserved_ids.add(task_id)

        clarifications = CANDIDATE_CLARIFICATIONS.get(cand_id, DEFAULT_DESIGN_CLARIFICATIONS)

        target_info = []
        file_lookup = {f["path"]: f for f in inventory["modules"][0]["files"]}
        for rel in cand["target_files"]:
            fmeta = file_lookup.get(rel, {})
            target_info.append(
                f"- {rel} ({fmeta.get('line_count', '?')} lines): {fmeta.get('purpose', '')}"
            )

        base_prompt = (
            f"CANDIDATE ID: {cand_id}\n"
            f"CANONICAL TASK ID: {task_id}\n"
            f"CATEGORY: {cand['category']} | DIFFICULTY: {cand['difficulty']}\n"
            f"INITIAL TITLE: {cand['title']}\n"
            f"PROBLEM SUMMARY: {cand['problem_statement']}\n"
            f"PROPOSED API SUMMARY: {cand['proposed_api_summary']}\n"
            f"PROPOSED SYMBOLS: {json.dumps(cand['new_symbols'], indent=2)}\n"
            f"TARGET FILES:\n" + "\n".join(target_info) + "\n\n"
            f"DRAFT ACCEPTANCE CRITERIA:\n"
            + "\n".join(f"- {ac}" for ac in cand["acceptance_criteria"])
            + "\n\n"
            f"NOVELTY & INVENTORY EVIDENCE:\n"
            f"- {cand['novelty_rationale']}\n"
            + "\n".join(f"- {r}" for r in cand["evaluation"]["reasons"])
            + "\n\n"
            f"{repo_context}\n\n"
            f"{clarifications}\n\n"
            "Produce the complete, unambiguous, repository-grounded task specification."
        )

        prompt = base_prompt
        canonical_spec: dict = {}
        spec_retries_used = 0

        for attempt in range(max_spec_retries + 1):
            llm_spec = client.generate(
                stage="spec",
                system=SYSTEM_PROMPT,
                user=prompt,
                schema=GeneratedSpecPayload,
            )

            acs = [
                {"id": f"AC{idx}", "description": ac.description.strip()}
                for idx, ac in enumerate(llm_spec.acceptance_criteria, 1)
            ]

            canonical_spec = {
                "task_id": task_id,
                "task_type": "feature_development",
                "repository_url": REPO_URL,
                "base_commit": BASE_COMMIT,
                "title": llm_spec.title.strip(),
                "problem_statement": llm_spec.problem_statement.strip(),
                "expected_behavior": llm_spec.expected_behavior.strip(),
                "acceptance_criteria": acs,
                "constraints": llm_spec.constraints,
                "affected_areas": llm_spec.affected_areas,
                "evidence": llm_spec.evidence,
            }

            report = validate_task_spec(canonical_spec, conventions, schema=canonical_schema)
            if report.valid:
                break

            if attempt == max_spec_retries:
                raise ValueError(
                    f"TaskSpec `{task_id}` failed repository grounding validation after "
                    f"{max_spec_retries} retries: {'; '.join(report.errors)}"
                )

            spec_retries_used += 1
            error_bullets = "\n".join(f"- {err}" for err in report.errors)
            prompt = (
                f"{base_prompt}\n\n"
                f"PREVIOUS SPECIFICATION FAILED REPOSITORY VALIDATION:\n{error_bullets}\n\n"
                "Fix every validation error above while preserving all mandatory design clarifications."
            )

        spec_file = tasks_root / task_id / "task_spec.json"
        spec_file.parent.mkdir(parents=True, exist_ok=True)
        with spec_file.open("w", encoding="utf-8", newline="\n") as f:
            json.dump(canonical_spec, f, indent=2, ensure_ascii=False)
            f.write("\n")

        generated_specs.append({
            "candidate_id": cand_id,
            "task_id": task_id,
            "title": canonical_spec["title"],
            "acceptance_criteria_count": len(canonical_spec["acceptance_criteria"]),
            "affected_areas": canonical_spec["affected_areas"],
            "spec_path": spec_file.as_posix(),
            "schema_valid": True,
            "repo_grounded": True,
            "spec_repair_attempts": spec_retries_used,
        })

    return {
        "schema_version": "1.0",
        "llm_summary": client.summary(),
        "tasks_generated": len(generated_specs),
        "tasks": generated_specs,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Generate canonical task_spec.json files.")
    parser.add_argument("--selected", type=Path, default=SELECTED_PATH)
    parser.add_argument("--inventory", type=Path, default=INVENTORY_PATH)
    parser.add_argument("--schema", type=Path, default=SCHEMA_PATH)
    parser.add_argument("--tasks-root", type=Path, default=TASKS_ROOT)
    parser.add_argument("--repo", type=Path, default=DEFAULT_REPO_DIR)
    parser.add_argument("--config", default="config/model_config.yaml")
    args = parser.parse_args()

    summary = generate_task_specs(
        selected_path=args.selected,
        inventory_path=args.inventory,
        schema_path=args.schema,
        tasks_root=args.tasks_root,
        repo_dir=args.repo,
        config_path=args.config,
    )
    print(json.dumps(summary, indent=2))