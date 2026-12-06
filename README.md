# Video Demo Runbook — PromptPirates

**Project:** Innodata Coding Task Factory  
**Hackathon:** Innodata Frontier AI Hackathon 2026  
**Track:** Track 1 — Coding Task Factory  
**Repository:** `pallets/click`  
**Baseline commit:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb`

This runbook describes the demonstration sequence for the final submission.

The video should show how the factory moves from repository analysis to task generation, validation, and Harbor packaging. It should also show the evidence preserved in the project.

There are two separate groups of results:

- Five primary benchmark tasks with Harbor evaluation evidence.
- One supplementary fresh live generation run for `click-ipaddress-type`.

Keep these two groups separate throughout the demonstration.

## 1. Prepare the Environment

Open PowerShell in the extracted project directory.

For the final verification workspace, the project was located at:

```powershell
Set-Location "C:\Dev\code-factory-final"
```

Activate the virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

Check the installed tools:

```powershell
python --version
docker --version
harbor --version
```

Docker Desktop should be running before showing container-based validation.

If the Harbor executable is blocked by Windows application control, the Python entry point used in the development environment is:

```powershell
python -c "from harbor.cli.main import app; app()"
```

Do not show API keys, environment-variable values, or other credentials in the recording.

## 2. Introduce the Project and Baseline

Start by explaining the problem the Coding Task Factory addresses.

A coding benchmark task needs more than a feature request. It needs a repository-grounded specification, a reference implementation, independent feature tests, and evidence that the task works under both NOP and Oracle evaluation.

The factory automates these stages and packages accepted tasks for Harbor.

Show the selected repository and pinned baseline:

```text
Repository: pallets/click
Version: Click 8.5.1
Commit: cf19179e8e2fd54c601378cec9e0d21bb12b6fb
```

If the Click worktree is available in the extracted project, verify its commit and working-tree status:

```powershell
git -C .\click-worktree rev-parse HEAD
git -C .\click-worktree status --short
```

Explain that all five primary benchmark tasks are based on this same pinned repository state.

## 3. Explain the Factory Workflow

Briefly introduce the main pipeline stages:

1. Repository analysis and inventory creation.
2. Candidate discovery.
3. Candidate evaluation and system selection.
4. Task specification generation.
5. Repository-grounded specification validation.
6. Reference patch generation.
7. Blind feature-test generation.
8. NOP and Oracle validation.
9. Harbor task packaging.

Show the relevant project directory:

```text
src/task_factory/
```

The main implementation is organised into modules for discovery, specification, generation, validation, packaging, and orchestration.

The main pipeline implementation is:

```text
src/task_factory/pipeline.py
```

The purpose of this section is to explain how the stages fit together. Avoid claiming that a particular historical artifact is being generated live unless you actually execute that stage during the recording.

## 4. Show the Supplementary Fresh Live Run

The newer supplementary live generation run is preserved under:

```text
data/fresh_run/
```

It produced the task:

```text
click-ipaddress-type
```

This run demonstrates the generation workflow separately from the five primary Harbor benchmark tasks.

Show the preserved files:

```powershell
Get-ChildItem .\data\fresh_run -Force
```

Show the generated task artifacts:

```powershell
Get-ChildItem .\data\fresh_run\tasks\click-ipaddress-type -Recurse -File |
    Select-Object FullName
```

Show the task specification:

```powershell
Get-Content .\data\fresh_run\tasks\click-ipaddress-type\task_spec.json
```

Run or show the recorded specification validation:

```powershell
python -m task_factory.specification.spec_validator data/fresh_run/tasks
```

The recorded validation result was:

```text
specs_checked: 1
all_valid: true
errors: []
```

The fresh run recorded:

- Four live Gemini calls.
- Zero cache hits.
- Zero repair attempts.

These metrics belong only to this supplementary run.

## 5. Demonstrate NOP Validation

NOP validation checks the task against the original repository without applying the reference implementation.

The feature tests should collect successfully and then fail during execution because the requested feature is not yet implemented.

For the supplementary `click-ipaddress-type` run, the recorded result was:

<text>**NOP: 6 feature tests collected; 6 failed during execution.**</text>

There were no pytest collection errors.

The missing `IPAddressType` implementation is what causes the expected feature-test failures.

Show the preserved NOP log:

```powershell
Get-Content .\data\fresh_run\tasks\click-ipaddress-type\logs\nop_validation.log
```

When explaining the result, make the distinction clear:

- The tests were collected successfully.
- The six feature tests executed.
- They failed because the feature was absent.
- This is the expected NOP behaviour.

Do not describe this run as a test-collection failure.

## 6. Demonstrate Oracle Validation

Oracle validation applies the generated reference implementation and checks whether the feature tests and existing repository tests pass.

For the supplementary `click-ipaddress-type` run, the recorded Oracle result was:

<text>**Oracle: 799 passed, 0 failed.**</text>

Show the relevant Oracle validation result or log from:

```text
data/fresh_run/tasks/click-ipaddress-type/
```

The key point is that the same feature tests that fail against the unpatched baseline pass when the reference implementation is applied.

Keep the Oracle result associated with this supplementary task. Do not use it as the Oracle total for the five primary tasks.

## 7. Show the Five Primary Benchmark Tasks

The five primary task specifications and their task-level artifacts are stored under:

```text
data/tasks/
```

The task IDs are:

| Task ID | Feature |
|---|---|
| `click-email-param-type` | Email parameter type |
| `click-find-file-upwards` | Find a file in parent directories |
| `click-format-dl` | Definition-list formatting |
| `click-format-table` | Table formatting |
| `click-validation-error-collection` | Validation error collection |

Explain that the factory generated five distinct feature-development tasks against the same Click baseline.

The post-fix integrated validation evidence is stored under:

```text
output/integrated-pipeline-run/
```

The recorded integrated NOP feature-test results are:

| Task | Feature tests failing |
|---|---:|
| Email parameter type | 7/7 |
| Find file upwards | 8/8 |
| Definition-list formatting | 6/6 |
| Table formatting | 8/8 |
| Validation error collection | 7/7 |

The existing baseline regression tests passed in the recorded integrated NOP runs.

The Oracle results are also preserved in the integrated validation evidence.

**Important:** Use the post-fix integrated logs when discussing these results. Older task-level logs may contain evidence from before the NOP collection fix and should not be presented as the final integrated results.

## 8. Show Harbor Packaging and Evaluation

The five primary Harbor task packages are located under:

```text
output/harbor-tasks/
```

Show the package structure of one task:

```powershell
Get-ChildItem .\output\harbor-tasks -Recurse -File |
    Select-Object -First 30 FullName
```

A Harbor task package contains the task instructions, environment definition, reference solution, tests, and task configuration.

The recorded Harbor version was:

```text
0.25.0
```

The Harbor NOP and Oracle evaluation outputs are stored under:

```text
output/harbor-nop-*
output/harbor-oracle-*
```

The recorded reward results for all five primary tasks are:

| Evaluation | Reward |
|---|---:|
| NOP | 0.0 |
| Oracle | 1.0 |

Explain the interpretation:

- NOP receives zero reward because the requested feature is absent.
- Oracle receives full reward because the reference implementation satisfies the task tests.

If you show a reward file, open the actual `verifier/reward.txt` from the corresponding Harbor evaluation directory.

Do not infer a reward from the task name or a summary alone.

## 9. Keep Historical Evidence Separate

The submission contains two different fresh-generation evidence paths.

**Newer live end-to-end run:**

```text
data/fresh_run/
```

This contains the supplementary `click-ipaddress-type` generation run.

**Older task-level Docker run:**

```text
output/fresh-generation/run_001/
```

This earlier run is retained as historical validation evidence. It is not the same run as the newer end-to-end workflow.

Do not combine the metrics from these two directories.

The five primary Harbor benchmark tasks are a third, separate evidence group. Keep all three groups distinct when presenting results.

## 10. Suggested Video Sequence

A clear recording can follow this order:

| Section | What to show |
|---|---|
| Introduction | Problem and purpose of the Coding Task Factory |
| Repository | Click repository and pinned baseline commit |
| Architecture | Main pipeline stages and source modules |
| Candidate discovery | Repository inventory and candidate selection |
| Fresh generation | Supplementary `click-ipaddress-type` artifacts |
| NOP validation | Six tests collected and failed during execution |
| Oracle validation | 799 passed, zero failed |
| Primary tasks | Five benchmark task IDs and integrated NOP results |
| Harbor | Task package structure and NOP/Oracle rewards |
| Conclusion | Where the source, generated tasks, and evidence are stored |

Keep the video focused on the actual project and its evidence. A short explanation of each stage is more useful than reading long specification files on screen.

## 11. Optional Reproduction Commands

If you want to inspect the main pipeline's supported options, run:

```powershell
python -m task_factory.pipeline --help
```

Use the options supported by the checked-out project version.

To run the project tests:

```powershell
pytest -v tests/
```

To validate the supplementary fresh-run specifications:

```powershell
python -m task_factory.specification.spec_validator data/fresh_run/tasks
```

The standard Harbor evaluation pattern for an individual task package is:

```powershell
harbor run -p <task_directory> -a nop -k 1 -o <nop_output_directory> --no-delete -y
```

```powershell
harbor run -p <task_directory> -a oracle -k 1 -o <oracle_output_directory> --no-delete -y
```

These commands start new evaluations. Do not run them over the preserved output directories during the video unless you deliberately intend to create new evidence.

If performing another generation run, use a separate output directory so the submitted evidence remains intact.

## 12. Final Recording Checklist

- [ ] The project is opened from the final extracted directory.
- [ ] No API keys or credentials are visible.
- [ ] The correct Click baseline commit is shown.
- [ ] The factory workflow is explained accurately.
- [ ] Candidate discovery and system selection are distinguished from manual task selection.
- [ ] The supplementary `click-ipaddress-type` run is identified separately.
- [ ] NOP is described as six tests collected and failed during execution.
- [ ] Oracle is described as 799 passed and zero failed for the supplementary run.
- [ ] All five primary task IDs are shown.
- [ ] Integrated NOP results are shown as 7, 8, 6, 8, and 7 feature-test failures.
- [ ] Harbor NOP reward is shown as 0.0 for all five primary tasks.
- [ ] Harbor Oracle reward is shown as 1.0 for all five primary tasks.
- [ ] Older `output/fresh-generation/run_001/` evidence is labelled historical.
- [ ] No metrics from separate runs are combined.
- [ ] The video does not claim that a historical artifact was generated live during recording.

**End of demonstration.**
