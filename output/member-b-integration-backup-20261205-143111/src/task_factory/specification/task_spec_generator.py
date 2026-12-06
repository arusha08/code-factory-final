"""Task specification generator (B8): expands selected candidates into canonical task_spec.json files.

Validates every output directly against contracts/task_spec.schema.json (Draft 2020-12).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import jsonschema
from pydantic import BaseModel, Field

from task_factory.utils.llm_client import LLMClient

SELECTED_PATH = Path("data/intermediate/selected_candidates.json")
INVENTORY_PATH = Path("data/inventory/repo_inventory.json")
SCHEMA_PATH = Path("contracts/task_spec.schema.json")
TASKS_ROOT = Path("data/tasks")

REPO_URL = "https://github.com/pallets/click"
BASE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"

def _task_id_for_candidate(candidate: dict) -> str:
    """Create a stable task ID from the candidate's proposed API."""
    symbols = candidate.get("new_symbols") or []
    raw_name = symbols[0].get("name", "") if symbols else ""
    if not raw_name:
        raw_name = candidate.get("title", "")

    raw_name = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\\1-\\2", raw_name)
    raw_name = re.sub(r"([a-z0-9])([A-Z])", r"\\1-\\2", raw_name)
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", raw_name).strip("-").lower()
    if not slug:
        raise ValueError(f"Cannot create task ID from candidate: {candidate.get('candidate_id')}")
    return f"click-{slug}"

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
        description="Implementation and compatibility constraints (e.g., stdlib-only, filterwarnings=error, exports)"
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
- Specify exact edge-case behavior (empty inputs, invalid inputs, boundary values) and exact exception classes raised.
- Write 5 to 7 concrete acceptance criteria (`AC1`, `AC2`, ...) that test observable public behavior only (never private helper names).
- Treat the selected candidate's proposed symbols and signatures as the API source of truth."""


def _validate_against_canonical_schema(spec_dict: dict, schema: dict) -> None:
    validator = jsonschema.Draft202012Validator(
        schema, format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER
    )
    errors = sorted(validator.iter_errors(spec_dict), key=lambda e: list(e.path))
    if errors:
        formatted = "; ".join(
            f"{'.'.join(str(p) for p in err.path) or '<root>'}: {err.message}"
            for err in errors
        )
        raise ValueError(f"TaskSpec failed canonical schema validation: {formatted}")


def generate_task_specs(
    selected_path: Path = SELECTED_PATH,
    inventory_path: Path = INVENTORY_PATH,
    schema_path: Path = SCHEMA_PATH,
    tasks_root: Path = TASKS_ROOT,
    config_path: str = "config/model_config.yaml",
) -> dict:
    selected_doc = json.loads(selected_path.read_text(encoding="utf-8"))
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    canonical_schema = json.loads(schema_path.read_text(encoding="utf-8"))

    client = LLMClient(config_path=config_path)
    generated_specs: list[dict] = []
    used_task_ids: set[str] = set()

    for cand in selected_doc["selected_candidates"]:
        cand_id = cand["candidate_id"]
        task_id = _task_id_for_candidate(cand)
        if task_id in used_task_ids:
            raise ValueError(f"Duplicate generated task ID: {task_id}")
        used_task_ids.add(task_id)

        target_info = []
        file_lookup = {f["path"]: f for f in inventory["modules"][0]["files"]}
        for rel in cand["target_files"]:
            fmeta = file_lookup.get(rel, {})
            target_info.append(
                f"- {rel} ({fmeta.get('line_count', '?')} lines): {fmeta.get('purpose', '')}"
            )

        user_prompt = (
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
            "API SOURCE OF TRUTH: The candidate title, problem summary, "
            "proposed API summary, and proposed symbols/signatures above "
            "define this task. Follow that candidate API faithfully. Do not "
            "substitute a different feature, symbol, signature, or behavior "
            "from another candidate or historical task. Resolve unspecified "
            "details consistently with the proposed API and repository.\n\n"
            "Produce the complete, unambiguous task specification."
        )

        llm_spec = client.generate(
            stage="spec",
            system=SYSTEM_PROMPT,
            user=user_prompt,
            schema=GeneratedSpecPayload,
        )

        # Normalize AC IDs strictly to AC1..ACn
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

        _validate_against_canonical_schema(canonical_spec, canonical_schema)

        spec_file = tasks_root / task_id / "task_spec.json"
        spec_file.parent.mkdir(parents=True, exist_ok=True)
        with spec_file.open("w", encoding="utf-8", newline="\n") as f:
            json.dump(canonical_spec, f, indent=2, ensure_ascii=False)
            f.write("\n")

        generated_specs.append({
            "candidate_id": cand_id,
            "task_id": task_id,
            "title": canonical_spec["title"],
            "acceptance_criteria_count": len(acs),
            "affected_areas": canonical_spec["affected_areas"],
            "spec_path": spec_file.as_posix(),
            "schema_valid": True,
        })

    return {
        "schema_version": "1.0",
        "llm_summary": client.summary(),
        "tasks_generated": len(generated_specs),
        "tasks": generated_specs,
    }


if __name__ == "__main__":
    summary = generate_task_specs()
    print(json.dumps(summary, indent=2))
