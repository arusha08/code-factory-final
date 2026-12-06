from pathlib import Path
import json
import shutil
import sys
import time

from jsonschema import validate

from task_factory.analysis.repo_scanner import scan_repository
from task_factory.analysis.source_analyzer import analyze_source
from task_factory.analysis.docs_analyzer import analyze_docs_and_changelog
from task_factory.analysis.test_analyzer import analyze_tests
from task_factory.analysis.inventory_builder import build_inventory
from task_factory.discovery.novelty_and_selector import evaluate_candidates
from task_factory.validation.docker_runner import run_tests_in_container

ROOT = Path.cwd()
REPO = ROOT / "data/repository/click"
TASKS = ROOT / "data/tasks"
OUT = ROOT / "output/integrated-pipeline-run"
CACHED_CANDIDATES = ROOT / "output/integration-smoke/reused_cached_candidates.json"

OUT.mkdir(parents=True, exist_ok=True)
(OUT / "analysis").mkdir(exist_ok=True)
(OUT / "validation").mkdir(exist_ok=True)

def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

print("1/6 REPOSITORY SCAN")
scan = scan_repository(str(REPO))
save(OUT / "analysis/scan.json", scan)

print("2/6 SOURCE, DOCS AND TEST ANALYSIS")
source = analyze_source(str(REPO), scan)
public_names = {item["name"] for item in source["public_api"]}
docs = analyze_docs_and_changelog(str(REPO), scan, public_names)
tests = analyze_tests(str(REPO), scan, public_names)

save(OUT / "analysis/source_analysis.json", source)
save(OUT / "analysis/docs_analysis.json", docs)
save(OUT / "analysis/test_analysis.json", tests)

print("3/6 INVENTORY BUILD AND VALIDATION")
inventory = build_inventory(str(REPO), scan, source, tests, docs)
save(OUT / "analysis/repo_inventory.json", inventory)

print("4/6 HISTORICAL DISCOVERY RESPONSE + FRESH SELECTION")
if not CACHED_CANDIDATES.is_file():
    raise FileNotFoundError(CACHED_CANDIDATES)

candidates = json.loads(CACHED_CANDIDATES.read_text(encoding="utf-8"))
if not candidates.get("candidates"):
    raise ValueError("Cached candidate response is empty")

candidate_copy = OUT / "analysis/reused_cached_candidates.json"
shutil.copy2(CACHED_CANDIDATES, candidate_copy)

selection = evaluate_candidates(
    candidates_path=candidate_copy,
    inventory_path=OUT / "analysis/repo_inventory.json",
    source_path=OUT / "analysis/source_analysis.json",
    docs_path=OUT / "analysis/docs_analysis.json",
    repo_path=REPO,
    top_k=5,
)
save(OUT / "analysis/selected_candidates.json", selection)

print("5/6 EXISTING TASK ARTIFACT AUDIT")
spec_schema = json.loads((ROOT / "contracts/task_spec.schema.json").read_text(encoding="utf-8"))
gen_schema = json.loads((ROOT / "contracts/generation_result.schema.json").read_text(encoding="utf-8"))

task_ids = [
    "click-email-param-type",
    "click-format-table",
    "click-format-dl",
    "click-find-file-upwards",
    "click-validation-error-collection",
]

for task_id in task_ids:
    task_dir = TASKS / task_id
    spec_path = task_dir / "task_spec.json"
    patch_path = task_dir / "reference.patch"
    gen_path = task_dir / "generation_result.json"

    for required in [spec_path, patch_path, gen_path]:
        if not required.is_file():
            raise FileNotFoundError(required)

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    gen = json.loads(gen_path.read_text(encoding="utf-8"))
    validate(instance=spec, schema=spec_schema)
    validate(instance=gen, schema=gen_schema)

    test_paths = gen["feature_test_paths"]
    if not test_paths or not all(Path(p).is_file() for p in test_paths):
        raise ValueError(f"{task_id}: missing generated tests")

    if not patch_path.read_text(encoding="utf-8").strip():
        raise ValueError(f"{task_id}: empty reference patch")

print("6/6 DOCKER NOP + ORACLE VALIDATION")
validation_summary = {}

for task_id in task_ids:
    task_dir = TASKS / task_id
    spec = json.loads((task_dir / "task_spec.json").read_text(encoding="utf-8"))
    gen = json.loads((task_dir / "generation_result.json").read_text(encoding="utf-8"))
    test_paths = gen["feature_test_paths"]

    task_results = {}
    for mode, patch in [
        ("nop", None),
        ("oracle", str(task_dir / "reference.patch")),
    ]:
        print(f"  {task_id} / {mode.upper()}", flush=True)
        result = run_tests_in_container(
            repo_url=spec["repository_url"],
            base_commit=spec["base_commit"],
            patch_path=patch,
            test_files=test_paths,
            output_dir=str(OUT / "validation" / task_id / mode),
        )
        save(OUT / "validation" / task_id / f"{mode}_result.json", result)
        task_results[mode] = {
            "status": result["status"],
            "passed": result["passed"],
            "failed": result["failed"],
            "skipped": result["skipped"],
            "regression_failures": result.get("failure_details", {}).get("regression_test_failures", []),
            "log_path": result["log_path"],
        }

        if mode == "nop":
            if result["status"] != "failed":
                raise RuntimeError(f"{task_id}: NOP expected to fail, got {result['status']}")
            if task_results[mode]["regression_failures"]:
                raise RuntimeError(f"{task_id}: NOP has regression failures")
        else:
            if result["status"] != "passed" or result["failed"] != 0:
                raise RuntimeError(f"{task_id}: Oracle validation failed")
            if task_results[mode]["regression_failures"]:
                raise RuntimeError(f"{task_id}: Oracle has regression failures")

    validation_summary[task_id] = task_results

report = {
    "status": "passed",
    "pipeline_type": "integrated_reuse_and_validation",
    "discovery_provenance": "historical_cached_response_reused",
    "spec_patch_test_provenance": "preexisting_member_b_artifacts_audited_not_regenerated",
    "fresh_stages": [
        "repository_scan",
        "source_analysis",
        "documentation_analysis",
        "test_analysis",
        "inventory_build_and_self_validation",
        "candidate_selection",
        "docker_nop_oracle_validation",
    ],
    "selected_candidate_count": selection["selected_count"],
    "selected_candidate_ids": [c["candidate_id"] for c in selection["selected_candidates"]],
    "task_count": len(task_ids),
    "validation": validation_summary,
}
save(OUT / "pipeline_report.json", report)

print("\n========== INTEGRATED PIPELINE SUMMARY ==========")
print(json.dumps(report, indent=2))
print(f"\nREPORT: {OUT / 'pipeline_report.json'}")
