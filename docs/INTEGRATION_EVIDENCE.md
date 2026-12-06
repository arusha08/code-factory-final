# Coding Task Factory — Integration Evidence

## Repository
- Project: Innodata AI Hackathon, Track 1
- Team: PromptPirates
- Repository: pallets/click
- Baseline commit: cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
- Harbor version: 0.25.0

## Integrated Pipeline
Status: PASSED

Freshly executed:
1. Repository scan
2. Source analysis
3. Documentation analysis
4. Test analysis
5. Inventory construction and validation
6. Candidate selection
7. Docker NOP and Oracle validation

Discovery used a historical cached Gemini response. Candidate selection was rerun against the current repository inventory.

The five task specifications, patches, and tests were pre-existing Member B artifacts. They were audited, not regenerated during this integration run.

## Selected Tasks
- CAND_002: click-email-param-type
- CAND_004: click-format-table
- CAND_006: click-format-dl
- CAND_008: click-find-file-upwards
- CAND_010: click-validation-error-collection

## Docker Results
| Task | NOP failures | Oracle failures | Oracle passed |
|---|---:|---:|---:|
| EmailParamType | 7 | 0 | 2441 |
| format_table | 8 | 0 | 2442 |
| format_dl | 6 | 0 | 2440 |
| find_file_upwards | 8 | 0 | 2442 |
| ValidationErrorCollection | 7 | 0 | 2441 |

All five NOP runs failed on feature tests only. All five Oracle runs passed. No regression failures were reported.

## Harbor Results
All five task packages passed Harbor directory validation.
All five NOP runs returned reward 0.0.
All five Oracle runs returned reward 1.0.
No Harbor trial exceptions were reported.

## Evidence
- Integrated report: output/integrated-pipeline-run/pipeline_report.json
- Docker evidence: output/integrated-pipeline-run/validation/
- Harbor packages: output/harbor-tasks/
- Harbor run evidence: output/harbor-nop-* and output/harbor-oracle-*

## Scope Disclosure
This run demonstrates repository analysis, inventory validation, candidate selection, artifact auditing, and Docker validation. It reuses historical discovery output and pre-existing task specifications, patches, and tests. It does not establish a fresh end-to-end LLM generation run.
