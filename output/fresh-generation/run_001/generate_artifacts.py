from pathlib import Path
import json
from task_factory.generation.solution_generator import generate_reference_patches
from task_factory.generation.test_generator import generate_feature_tests

root = Path.cwd()
tasks = root / "output/fresh-generation/run_001/tasks"

print("1/2 Generating reference patches")
patch_result = generate_reference_patches(
    tasks_root=tasks,
    repo_dir=root / "data/repository/click",
    config_path="config/model_config.yaml",
)
print(json.dumps(patch_result, indent=2, default=str))

print("\n2/2 Generating independent feature tests")
test_result = generate_feature_tests(
    tasks_root=tasks,
    schema_path=root / "contracts/generation_result.schema.json",
    config_path="config/model_config.yaml",
)
print(json.dumps(test_result, indent=2, default=str))

print("\nARTIFACT CHECK")
for task in sorted(tasks.iterdir()):
    if not task.is_dir():
        continue
    patch = task / "reference.patch"
    tests = list((task / "tests").glob("*.py")) if (task / "tests").exists() else []
    print(task.name, "| patch:", patch.exists(), "| test files:", len(tests))
    if patch.exists():
        print("  patch bytes:", patch.stat().st_size)
    for test in tests:
        print("  test:", test.name, "| bytes:", test.stat().st_size)
