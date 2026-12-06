# PROMPTPIRATES — INNODATA FRONTIER AI HACKATHON 2026
# Ordered Walkthrough Runner matching Parts 1–9 of the Final Demo Script
# Run from project root with (hackathon_env) active.

$ErrorActionPreference = "Continue"

function Invoke-DemoStep {
    param(
        [string]$Part,
        [string]$StepLabel,
        [string]$SayHint,
        [string]$Command
    )
    Write-Host "`n======================================================================" -ForegroundColor Cyan
    Write-Host "[$Part] $StepLabel" -ForegroundColor Cyan
    Write-Host "SAY: $SayHint" -ForegroundColor Yellow
    Write-Host "======================================================================" -ForegroundColor Cyan
    Read-Host "Press Enter to run"
    Write-Host "PS> $Command" -ForegroundColor DarkGray
    Invoke-Expression $Command
}

# --- BEFORE RECORDING / PART 1 & PART 2: README & Baseline ---
Invoke-DemoStep -Part "Part 1-2" `
    -StepLabel "Open README.md & check pinned Click 8.5.1 baseline" `
    -SayHint "LLMs generate. Deterministic code verifies. Pinned baseline gives a reproducible starting point." `
    -Command 'if (Get-Command code -ErrorAction SilentlyContinue) { code .\README.md }; Get-Content .\README.md -TotalCount 60; git -C .\data\repository\click rev-parse HEAD; git -C .\data\repository\click status --short'

# --- PART 3: System Architecture (pipeline.py, candidate_generator.py, spec_validator.py) ---
Invoke-DemoStep -Part "Part 3" `
    -StepLabel "Pipeline orchestration (src/task_factory/pipeline.py)" `
    -SayHint "Central orchestration point dividing workflow into defined stages." `
    -Command 'if (Get-Command code -ErrorAction SilentlyContinue) { code .\src\task_factory\pipeline.py }; Get-Content .\src\task_factory\pipeline.py -TotalCount 65'

Invoke-DemoStep -Part "Part 3" `
    -StepLabel "Candidate discovery & selection (src/task_factory/discovery/candidate_generator.py)" `
    -SayHint "Candidate selection is performed by the system, not manually chosen." `
    -Command 'if (Get-Command code -ErrorAction SilentlyContinue) { code .\src\task_factory\discovery\candidate_generator.py }; Get-ChildItem .\src\task_factory\discovery; Get-Content .\src\task_factory\discovery\candidate_generator.py -TotalCount 60'

Invoke-DemoStep -Part "Part 3" `
    -StepLabel "Specification contract check (src/task_factory/specification/spec_validator.py)" `
    -SayHint "Specs are checked against contracts and repo conventions before later stages." `
    -Command 'if (Get-Command code -ErrorAction SilentlyContinue) { code .\src\task_factory\specification\spec_validator.py }; Get-ChildItem .\src\task_factory\specification; Get-Content .\src\task_factory\specification\spec_validator.py -TotalCount 60'

# --- PART 4: Fresh End-to-End Generation Evidence (click-ipaddress-type) ---
Invoke-DemoStep -Part "Part 4" `
    -StepLabel "Fresh run inventory & candidates (repo_inventory.json, generated/selected_candidates.json)" `
    -SayHint "Supplementary fresh live run (4 live Gemini calls, 0 cache hits); recorded selection artifact." `
    -Command 'if (Get-Command code -ErrorAction SilentlyContinue) { code .\data\fresh_run\inventory\repo_inventory.json .\data\fresh_run\intermediate\generated_candidates.json .\data\fresh_run\intermediate\selected_candidates.json }; Get-ChildItem .\data\fresh_run\inventory, .\data\fresh_run\intermediate; Get-Content .\data\fresh_run\intermediate\selected_candidates.json -TotalCount 45'

Invoke-DemoStep -Part "Part 4" `
    -StepLabel "Fresh task spec (task_spec.json)" `
    -SayHint "Requested behavior and six acceptance criteria for click-ipaddress-type." `
    -Command 'if (Get-Command code -ErrorAction SilentlyContinue) { code .\data\fresh_run\tasks\click-ipaddress-type\task_spec.json }; Get-Content .\data\fresh_run\tasks\click-ipaddress-type\task_spec.json -TotalCount 55'

Invoke-DemoStep -Part "Part 4" `
    -StepLabel "Reference patch & blind feature tests (reference.patch, test_ipaddress_type.py)" `
    -SayHint "Patch and independent blind tests generated without inspecting reference solution." `
    -Command 'if (Get-Command code -ErrorAction SilentlyContinue) { code .\data\fresh_run\tasks\click-ipaddress-type\reference.patch .\data\fresh_run\tasks\click-ipaddress-type\tests\test_ipaddress_type.py }; Get-Content .\data\fresh_run\tasks\click-ipaddress-type\reference.patch; Get-Content .\data\fresh_run\tasks\click-ipaddress-type\tests\test_ipaddress_type.py -TotalCount 50'

Invoke-DemoStep -Part "Part 4" `
    -StepLabel "Fresh run generation result (generation_result.json)" `
    -SayHint "Saved output of a completed fresh live run: 6 acceptance criteria, 6 tests, 0 repair attempts." `
    -Command 'if (Get-Command code -ErrorAction SilentlyContinue) { code .\data\fresh_run\tasks\click-ipaddress-type\generation_result.json }; Get-Content .\data\fresh_run\tasks\click-ipaddress-type\generation_result.json'

# --- PART 5: NOP and Oracle Validation (click-ipaddress-type) ---
Invoke-DemoStep -Part "Part 5" `
    -StepLabel "NOP validation log (nop_validation.log)" `
    -SayHint "Negative control on unpatched repo: tests collected and failed during execution." `
    -Command 'if (Get-Command code -ErrorAction SilentlyContinue) { code .\data\fresh_run\tasks\click-ipaddress-type\logs\nop_validation.log }; Get-Content .\data\fresh_run\tasks\click-ipaddress-type\logs\nop_validation.log | Select-Object -Last 30'

Invoke-DemoStep -Part "Part 5" `
    -StepLabel "Oracle log & validation_result.json (799 passed, 0 failed)" `
    -SayHint "With reference patch applied: 799 passed, 0 failed, 0 skipped; exit code 0." `
    -Command 'if (Get-Command code -ErrorAction SilentlyContinue) { code .\data\fresh_run\tasks\click-ipaddress-type\logs\oracle_attempt_0.log .\data\fresh_run\tasks\click-ipaddress-type\validation_result.json }; Get-Content .\data\fresh_run\tasks\click-ipaddress-type\logs\oracle_attempt_0.log | Select-Object -Last 15; Get-Content .\data\fresh_run\tasks\click-ipaddress-type\validation_result.json'

# --- PART 6: Five Primary Benchmark Tasks ---
Invoke-DemoStep -Part "Part 6" `
    -StepLabel "Five primary tasks & integrated pipeline report" `
    -SayHint "Five primary tasks kept separate from supplementary click-ipaddress-type run." `
    -Command 'Get-ChildItem .\data\tasks -Directory; Get-ChildItem .\output\integrated-pipeline-run; Get-Content .\output\integrated-pipeline-run\pipeline_report.json -TotalCount 60'

# --- PART 7: Docker and Harbor Evaluation ---
Invoke-DemoStep -Part "Part 7" `
    -StepLabel "Docker engine check, Harbor packages & reward.txt files" `
    -SayHint "Controlled Docker environment and Harbor 0.25.0: NOP reward 0, Oracle reward 1 across all five primary tasks." `
    -Command 'docker info --format "{{.ServerVersion}}"; Get-ChildItem .\output\harbor-tasks -Directory; Get-ChildItem .\output\harbor-nop-email-final, .\output\harbor-nop-find-file-upwards, .\output\harbor-nop-format-dl, .\output\harbor-nop-format-table, .\output\harbor-nop-validation-error-collection, .\output\harbor-oracle-email-v7, .\output\harbor-oracle-find-file-upwards, .\output\harbor-oracle-format-dl, .\output\harbor-oracle-format-table, .\output\harbor-oracle-validation-error-collection -Recurse -Filter reward.txt | ForEach-Object { $_.FullName; Get-Content $_.FullName }'

# --- PART 8: Engineering Reliability & Design Decisions ---
Invoke-DemoStep -Part "Part 8" `
    -StepLabel "Generation, validation, packaging & replay modules" `
    -SayHint "Contracts, deterministic verification, preserved logs, replay support, and provider adapters." `
    -Command 'if (Get-Command code -ErrorAction SilentlyContinue) { code .\src\task_factory\generation .\src\task_factory\validation .\src\task_factory\packaging }; Get-ChildItem .\src\task_factory\generation, .\src\task_factory\validation, .\src\task_factory\packaging'

# --- PART 9: Deliverables and Conclusion ---
Invoke-DemoStep -Part "Part 9" `
    -StepLabel "README deliverables & submission output folders" `
    -SayHint "Complete repeatable factory: analysis, discovery, spec, patch, blind tests, NOP/Oracle, Docker, Harbor." `
    -Command 'Get-Content .\README.md | Select-Object -Last 45; Get-ChildItem .\output -Directory'

Write-Host "`nAll script steps finished in order." -ForegroundColor Green