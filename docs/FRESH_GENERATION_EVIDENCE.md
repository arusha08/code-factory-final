# Fresh Generation Evidence - IPAddressType

## Scope
Candidate: CAND_001
Task: click-cand-001-ip-address-type
Run: output/fresh-generation/run_001/

These are direct Docker test-runner results, not proof of complete end-to-end pipeline execution.

## Patch normalization fix
File: src/task_factory/validation/docker_runner.py

Correct expression:
patch_bytes = patch.read_bytes().replace(bytes((13, 10)), bytes((10,)))

Backup:
src/task_factory/validation/docker_runner.py.before_newline_fix

## Oracle — patch applied
Log: output/fresh-generation/run_001/diagnostic-after-fix/run_45c7d866df/runner.log

- 2,441 passed
- 0 failed
- 24 skipped
- 31,000 deselected
- 1 xfailed

## NOP — patch omitted
Log: output/fresh-generation/run_001/nop-after-fix/run_95851e017f/runner.log

- 2,434 passed
- 7 failed
- 24 skipped
- 31,000 deselected
- 1 xfailed

All seven generated feature tests failed under NOP:
1. test_ip_address_type_mutual_exclusive
2. test_ip_address_type_convert_valid
3. test_ip_address_type_convert_invalid_raises
4. test_ip_address_type_v4_only
5. test_ip_address_type_v6_only
6. test_ip_address_type_object_inputs
7. test_ip_address_type_exports_and_cli

## Interpretation
The Oracle run passed the executed test suite. The NOP run shows that all seven generated feature tests detect the missing implementation.

This establishes task-level patch/test effectiveness. It does not independently establish that the entire automated generation pipeline runs end to end without manual intervention.

The task and logs remain under output/fresh-generation/run_001/.
