# Coding Task Factory — Reproducibility

## Baseline
Repository: https://github.com/pallets/click
Commit: cf19179e8e2fd54c601378cec9e0d21bb12b6fb1

## Reproduction
Run from the project root with the virtual environment activated.

    $env:PYTHONPATH = "$PWD\src"
    $env:LLM_MODE = "replay"
    python "output/integration-smoke/run_integrated_pipeline.py"

Report: output/integrated-pipeline-run/pipeline_report.json

## Scope
This run performs repository analysis, inventory validation, candidate selection, artifact auditing, and Docker NOP/Oracle validation.

It reuses historical discovery output and pre-existing task specifications, patches, and tests. It is not a fresh end-to-end LLM generation run.

## Task Packages
- click-email-param-type
- click-format-table
- click-format-dl
- click-find-file-upwards
- click-validation-error-collection

Harbor packages: output/harbor-tasks/
