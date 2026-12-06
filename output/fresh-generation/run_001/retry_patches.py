import subprocess
from pathlib import Path
from task_factory.generation.solution_generator import generate_reference_patches

root = Path.cwd()
repo = root / "data/repository/click"
tasks = root / "output/fresh-generation/run_001/tasks"

status = subprocess.run(
    ["git", "status", "--porcelain"],
    cwd=repo, capture_output=True, text=True, check=True
).stdout.strip()

if status:
    raise RuntimeError("Repository is not clean. Stopping safely:\n" + status)

print("Repository clean. Retrying fresh reference-patch generation.")
result = generate_reference_patches(
    tasks_root=tasks,
    repo_dir=repo,
    config_path="config/model_config.yaml",
)
print(result)

for task in sorted(tasks.iterdir()):
    patch = task / "reference.patch"
    print(task.name, "| patch exists:", patch.exists(),
          "| bytes:", patch.stat().st_size if patch.exists() else 0)
