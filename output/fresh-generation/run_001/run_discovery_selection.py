from pathlib import Path
import json
from task_factory.analysis.repo_scanner import scan_repository
from task_factory.analysis.source_analyzer import analyze_source
from task_factory.analysis.test_analyzer import analyze_tests
from task_factory.analysis.docs_analyzer import analyze_docs_and_changelog
from task_factory.analysis.inventory_builder import build_inventory, validate_inventory
from task_factory.discovery.candidate_generator import generate_candidates
from task_factory.discovery.novelty_and_selector import evaluate_candidates

ROOT = Path.cwd()
REPO = ROOT / "data/repository/click"
OUT = ROOT / "output/fresh-generation/run_001"

def save(path, data):
    path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")

print("1/5 Repository scan")
scan = scan_repository(str(REPO))
print("2/5 Source, test and documentation analysis")
source = analyze_source(str(REPO), scan)
public_names = {x["name"] for x in source.get("public_api", [])}
tests = analyze_tests(str(REPO), scan, public_names)
docs = analyze_docs_and_changelog(str(REPO), scan, public_names)

print("3/5 Build and validate inventory")
inventory = build_inventory(str(REPO), scan, source, tests, docs)
errors = validate_inventory(inventory, REPO)
if errors:
    raise RuntimeError("Inventory validation failed: " + "; ".join(map(str, errors)))

inv_path = OUT / "repo_inventory.json"
source_path = OUT / "source_analysis.json"
docs_path = OUT / "docs_analysis.json"
save(inv_path, inventory)
save(source_path, source)
save(docs_path, docs)

print("4/5 Live LLM candidate discovery")
candidates_path = OUT / "candidates.json"
discovery = generate_candidates(
    inventory_path=inv_path,
    output_path=candidates_path,
    config_path="config/model_config.yaml",
)
print("Discovered:", len(discovery.get("candidates", [])))

print("5/5 Automatic candidate evaluation and selection")
evaluation = evaluate_candidates(
    candidates_path=candidates_path,
    inventory_path=inv_path,
    source_path=source_path,
    docs_path=docs_path,
    repo_path=REPO,
    top_k=2,
)
save(OUT / "candidate_evaluation.json", evaluation)

selected = evaluation.get("selected_candidates", [])
if len(selected) != 2:
    raise RuntimeError(
        f"Expected 2 automatically selected candidates; got {len(selected)}. "
        "Inspect candidate_evaluation.json"
    )

for c in selected:
    print("\nSELECTED:", c.get("candidate_id"), "|", c.get("title"))
    print("Score:", c.get("score"))
    print("Target files:", c.get("target_files", []))

save(OUT / "selected_candidates.json", {
    "selected_count": len(selected),
    "selected_candidates": selected,
})
print("\nSELECTION COMPLETE:", OUT / "selected_candidates.json")
