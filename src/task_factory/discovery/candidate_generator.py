"""Candidate generator (B6): proposes novel, low-risk feature candidates from repo_inventory.json."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from task_factory.discovery.schemas import CandidateBatch
from task_factory.utils.llm_client import LLMClient

INVENTORY_PATH = Path("data/inventory/repo_inventory.json")
OUTPUT_PATH = Path("data/intermediate/generated_candidates.json")

SYSTEM_PROMPT = """You are a senior Python library architect designing benchmark feature tasks for the `click` CLI library (version 8.5.1).

Your task is to propose 12 genuinely useful, novel, self-contained feature additions for `click` that:
1. DO NOT already exist in `click` 8.5.1 (check the provided existing public APIs and recent changelog entries carefully).
2. Are ADDITIVE and LOW REGRESSION RISK:
   - Prefer adding new `ParamType` subclasses in `src/click/types.py`, new formatting/terminal helpers in `src/click/formatting.py` or `src/click/termui.py`, or new utility functions in `src/click/utils.py` (exported cleanly in `src/click/__init__.py`).
   - AVOID modifying core argument/option parsing internals (`Command`, `Option`, `Parameter`, `prompt`, `get_pager_file`, `echo_via_pager`), which have high recent churn and heavy test constraints.
3. Have clear, deterministic, verifiable behavior suitable for automated unit testing with `click.testing.CliRunner` (no network calls, no external services, stdlib-only dependencies).
4. Are substantial enough to require real engineering (validation edge cases, helpful `BadParameter` / `ClickException` error messages, clean type annotations, proper exports) rather than trivial one-liners.
5. Are diverse across categories (`param_type`, `formatting_ui`, `utility`, `exception_handling`, `decorator_extension`).

Use sequential IDs `CAND_001` through `CAND_012`. Ensure every `target_files` path matches an actual file path listed in the repository inventory."""


def build_discovery_prompt(inventory: dict) -> str:
    """Build a deterministic, compact context prompt from repo_inventory.json."""
    repo = inventory["repository"]
    source_files = [
        f"{f['path']} ({f['line_count']} lines): {f['purpose'] or 'No module docstring'}"
        for f in inventory["modules"][0]["files"]
        if not f["is_private"]
    ]

    apis_summary = []
    for api in inventory["public_apis"]:
        churn = api.get("recent_churn", 0)
        sig = api.get("signature") or api.get("value_type") or ""
        apis_summary.append(
            f"- {api['name']} ({api['kind']}, {api['source_file']}, recent_churn={churn}): {sig}"
        )

    ext_points = [
        f"- {ep['location']} [risk={ep['risk_level']}]: {ep['description']}"
        for ep in inventory["extension_points"]
    ]

    recent_entries = []
    for rel in inventory.get("recent_changes", [])[:5]:
        ver = rel.get("version") or "unknown"
        for entry in rel.get("entries", [])[:8]:
            recent_entries.append(f"- [{ver}] {entry['text'][:180]}")

    testing_notes = "\n".join(f"- {n}" for n in inventory.get("testing", {}).get("notes", []))

    return (
        f"TARGET REPOSITORY: {repo['name']} (tag {repo['tag']}, commit {repo['base_commit']})\n"
        f"PYTHON REQUIREMENT: {inventory.get('testing', {}).get('requires_python', '>=3.10')}\n"
        f"RUNTIME DEPENDENCIES: {inventory.get('testing', {}).get('runtime_dependencies', [])}\n\n"
        f"TESTING CONSTRAINTS:\n{testing_notes}\n\n"
        f"PUBLIC SOURCE FILES:\n" + "\n".join(source_files) + "\n\n"
        f"EXTENSION POINTS:\n" + "\n".join(ext_points) + "\n\n"
        f"EXISTING PUBLIC APIS (64 total — do NOT duplicate; avoid high recent_churn):\n"
        + "\n".join(apis_summary)
        + "\n\nRECENT CHANGELOG HIGHLIGHTS (do NOT propose features already added):\n"
        + "\n".join(recent_entries)
        + "\n\nGenerate 12 distinct, high-quality feature candidates (`CAND_001` to `CAND_012`)."
    )


def generate_candidates(
    inventory_path: Path = INVENTORY_PATH,
    output_path: Path = OUTPUT_PATH,
    config_path: str = "config/model_config.yaml",
) -> dict:
    if not inventory_path.is_file():
        raise FileNotFoundError(f"Inventory not found at {inventory_path}. Run inventory_builder first.")

    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    user_prompt = build_discovery_prompt(inventory)

    client = LLMClient(config_path=config_path)
    batch = client.generate(
        stage="discovery",
        system=SYSTEM_PROMPT,
        user=user_prompt,
        schema=CandidateBatch,
    )

    payload = {
        "schema_version": "1.0",
        "repository": {
            "name": inventory["repository"]["name"],
            "base_commit": inventory["repository"]["base_commit"],
            "tag": inventory["repository"]["tag"],
        },
        "llm_summary": client.summary(),
        "candidate_count": len(batch.candidates),
        "candidates": [c.model_dump() for c in batch.candidates],
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
        f.write("\n")

    return payload


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Generate feature candidates from repo inventory.")
    parser.add_argument("--inventory", type=Path, default=INVENTORY_PATH)
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    parser.add_argument("--config", default="config/model_config.yaml")
    args = parser.parse_args()

    result = generate_candidates(
        inventory_path=args.inventory,
        output_path=args.output,
        config_path=args.config,
    )
    summary = {
        "candidate_count": result["candidate_count"],
        "llm_summary": result["llm_summary"],
        "candidates": [
            {
                "id": c["candidate_id"],
                "title": c["title"],
                "category": c["category"],
                "difficulty": c["difficulty"],
                "new_symbols": [s["name"] for s in c["new_symbols"]],
                "target_files": c["target_files"],
            }
            for c in result["candidates"]
        ],
        "written_to": args.output.as_posix(),
    }
    print(json.dumps(summary, indent=2))