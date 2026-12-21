---
inclusion: always
---
# Task Constraints — swynex-task04-deliver-evaluation-report

These rules are enforced for every Kiro session in this workspace.

## 1. Immutable Data Directories

Never modify, overwrite, delete, or rewrite any file inside:

- `data/raw/` — reserved for untouched Task 04 original input files (`practice-data_2.csv`, `mock-input_2.json`, `data-dictionary_2.csv`, `validation-template_2.csv`)
- `data/baseline/` — reserved for Task 03 baseline artifacts (`permission-test-results.json`, `pytest-evidence.log`, `PERMISSION_AND_FAILURE_REPORT.md`)

All derived outputs, evaluation artifacts, logs, and reports must be written exclusively to `data/processed/`.

## 2. Fail-Closed on Missing or Empty Inputs

Never silently replace, default, or skip a missing or empty input value.
If a required field is absent or empty, raise an explicit error and halt processing.
No silent coercion, no fallback defaults, no "best-effort" substitution.

## 3. Local Sandbox Execution Only

Zero external API calls, outbound network requests, real credentials, or real customer data are permitted.
All tool and workflow behavior must be simulated or mocked within the local sandbox.
No network client may perform real I/O during task execution.

## 4. Runtime & Dependency Requirements

- Python 3.11 or higher
- Pydantic v2 (`pydantic>=2.0.0`)
- pytest (`pytest>=8.0.0`)
- All dependencies must be installable from `requirements.txt`
