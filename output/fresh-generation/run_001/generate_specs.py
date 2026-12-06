import json
from pathlib import Path
import task_factory.specification.task_spec_generator as sg

root = Path.cwd()
out = root / "output/fresh-generation/run_001"
selected_path = out / "selected_candidates.json"
tasks_root = out / "tasks"

selected = json.loads(selected_path.read_text(encoding="utf-8"))
candidates = selected["selected_candidates"]

task_ids = {
    "CAND_001": "click-cand-001-ip-address-type",
    "CAND_003": "click-cand-003-secret-type",
}

sg.TASK_ID_MAP = task_ids
sg.CANDIDATE_CLARIFICATIONS = {
    "CAND_001": (
        "Create a new Click parameter type for IPv4 and IPv6 addresses. "
        "Follow existing ParamType conventions, conversion and BadParameter "
        "error handling. Implement the supplied acceptance criteria without "
        "changing unrelated APIs."
    ),
    "CAND_003": (
        "Create a Click parameter value wrapper that prevents accidental "
        "disclosure through string representations and error messages. "
        "Follow existing type conventions, preserve the underlying value "
        "for legitimate programmatic use, and implement the supplied "
        "acceptance criteria without claiming to secure external copies."
    ),
}

result = sg.generate_task_specs(
    selected_path=selected_path,
    inventory_path=out / "repo_inventory.json",
    schema_path=root / "contracts/task_spec.schema.json",
    tasks_root=tasks_root,
    config_path="config/model_config.yaml",
)

print("GENERATION RESULT:")
print(json.dumps(result, indent=2, default=str))

for candidate_id, task_id in task_ids.items():
    spec = tasks_root / task_id / "task_spec.json"
    print(candidate_id, task_id, "| SPEC EXISTS:", spec.exists())
    if spec.exists():
        data = json.loads(spec.read_text(encoding="utf-8"))
        print("  Title:", data.get("title"))
        print("  Affected areas:", data.get("affected_areas"))
