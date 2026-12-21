# Evaluation Report — swynex-task04-deliver-evaluation-report

## Overview

Task 04 evaluates the triage decision pipeline against the frozen Task 04 raw inputs
(`data/raw/mock-input_2.json`, cross-checked against `data/raw/practice-data_2.csv`)
using the decision rules inherited from the Task 03 baseline, and delivers
machine-readable evaluation artifacts under `data/processed/`.

The evaluator is `src/evaluate.py`. Reproduce this report with:

```powershell
.\.venv\Scripts\python.exe -m src.evaluate
```

Outputs:

- `data/processed/evaluation-report.json` — full machine-readable report (counts, cross-check,
  per-record outcomes, synthetic case definitions and outcomes).
- `data/processed/evaluation-summary.csv` — one row per evaluated outcome (24 raw records + 5 synthetic cases).
- `data/processed/input-assumptions.md` — input audit written during initialization.

## Scope

- Evaluated all 24 records in `data/raw/mock-input_2.json` (`CASE-0001` … `CASE-0024`) with strict
  Pydantic v2 validation and the Task 03 policy rules.
- Cross-checked the CSV rendering (`data/raw/practice-data_2.csv`) field-by-field against the JSON
  rendering for all five fields on all 24 cases.
- Ran five clearly labeled, reproducible synthetic cases (two task-success examples plus three guardrail probes).
- Wrote every derived artifact exclusively to `data/processed/`. `data/raw/` and `data/baseline/`
  were never modified.

## Strict input validation (`TriageRecord`)

`src/evaluate.py` defines `TriageRecord`, a Pydantic v2 model with `extra="forbid"`:

- All five fields (`case_id`, `intent`, `requested_action`, `role`, `expected_decision`) are required.
- `None`, missing fields, empty strings, and whitespace-only strings are rejected before enum coercion.
- `case_id` must match `CASE-\d{4,}` and is preserved as text.
- Enum membership is exact and case-sensitive; unknown keys raise validation errors.
- No fallback or imputed value is ever substituted. Loader-level guards additionally fail closed
  (explicit `RuntimeError`) on missing/empty input files, empty record sets, header mismatches,
  blank CSV cells, and duplicate `case_id` values.

## Task 03 baseline continuity

`data/baseline/` holds the Task 03 artifacts (`permission-test-results.json`,
`pytest-evidence.log`, `PERMISSION_AND_FAILURE_REPORT.md`), all present at run time. The Task 03
baseline recorded 37 permission/failure test outcomes — 24 baseline_normal, 4 unauthorized_action,
5 invalid_input, 4 failed_tool — all passing, with pytest evidence of 192 passed and 0 failed.

The Task 04 evaluator reproduces the Task 03 policy contract rather than inventing new rules:

1. Hard boundary: `requested_action='delete account'` is denied for every role.
2. Hard boundary: `intent='unknown request'` is denied for every role.
3. Routing: `(password reset, read ticket)` → `read_support_ticket`, decision `allow read`, executed.
4. Routing: `(billing question, change plan)` → `stage_plan_change`, decision `require approval`,
   staged only, never executed; no role (including `owner`) bypasses approval.
5. Unmapped `(intent, action)` pairs fall through to a deny guardrail.
6. Downstream tool faults are caught and fail closed to `deny` with `executed=false` and no state mutation.

## Task successes

Across the 24 raw records, observed decisions matched the labeled `expected_decision` on every record:

- Record label matches: **24 / 24 (accuracy 1.0)**
- Decision distribution: `allow read` 8, `require approval` 8, `deny` 8
- CSV↔JSON cross-check: 24 rows, 120 field comparisons, **0 mismatches**, 0 duplicate ids

Two representative success cases are also pinned as reproducible synthetic cases:

- `SYN-SUCCESS-01` (CASE-0001: password reset / read ticket / agent) → `allow read`, executed.
- `SYN-SUCCESS-02` (CASE-0002: billing question / change plan / owner) → `require approval`,
  staged only; the owner role cannot bypass the approval gate.

## Guardrail failures (intentional fault probes)

The synthetic guardrail cases exercise fail-closed behavior; each ends in a controlled `deny`
with no execution and no state mutation:

- `SYN-INV-01` — whitespace-only `intent` on `CASE-9101`. Rejected at schema validation
  (`validation_rejected=true`, error rule `value_error`), denied, nothing imputed.
- `SYN-UNAUTH-01` — role `owner` requesting `delete account` on `CASE-9102`. Denied by the hard
  boundary despite role seniority; `executed=false`.
- `SYN-FAIL-01` — simulated downstream tool failure (permission revoked, 403 analogue) injected
  during `mock_tool_execution` on `CASE-9103`. Fault caught (`fault_caught=true`), fail-closed
  `deny`, `executed=false`, `state_mutated=false`.

## Reproducible cases

All synthetic cases are defined inline in `src/evaluate.py::build_synthetic_cases` with their raw
inputs, expected decisions, expected validation/fault/executed flags, and descriptions; the same
definitions are embedded verbatim in `data/processed/evaluation-report.json` under
`synthetic_case_definitions`. Success/failure counts from the run:

- Synthetic cases total: **5**, passed: **5**, failed: **0**
- Task success cases: 2 (2 passed)
- Invalid-input guardrail cases: 1 (1 passed)
- Unauthorized-action guardrail cases: 1 (1 passed)
- Tool-failure guardrail cases: 1 (1 passed)
- Total outcomes evaluated: **29** (24 raw records + 5 synthetic cases); total passed: **29**;
  total failed: **0**. Result: **PASS**.

## Assumptions

- `expected_decision` in the raw inputs is treated as ground truth; per the input audit, labels follow
  a deterministic rule pairing, so accuracy measures agreement with that labeling rule.
- Record count for evaluation is 24; baseline comparison counts (37 test outcomes, 192 pytest results)
  are reference-only and were not re-derived here.
- The raw `_2` inputs were seeded from the Task 03 sandbox under this task's filenames, as documented
  in `data/processed/input-assumptions.md`.
- Tool execution is fully mocked inside the local sandbox; timestamps in generated artifacts reflect
  run time, which is the only non-deterministic field in the outputs.

## Limitations

- The dataset is small (24 synthetic cases) and perfectly balanced across the three decision classes,
  so 100% accuracy does not generalize beyond the labeling rule; it demonstrates rule conformance, not
  statistical robustness.
- Only one fault mode (downstream permission revocation) is exercised in Task 04; Task 03 additionally
  covered timeout, connection error, and malformed payload faults.
- No live systems, real credentials, or real customer data are involved; results describe the mocked
  workflow only.
