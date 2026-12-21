# swynex-task04-deliver-evaluation-report

Task 04 delivers the evaluation stage of the Swynex sandbox pipeline: it validates every raw
triage record with a strict Pydantic v2 model, evaluates decisions against the labels,
cross-checks the CSV and JSON renderings, exercises reproducible guardrail cases, and exports
machine-readable plus narrative evidence of the results.

## Tools

- Python 3.11.9 (workspace `.venv`)
- Pydantic v2 (`pydantic>=2.0.0`) — strict input validation
- pytest (`pytest>=8.0.0`) — verification suite
- PowerShell (Windows) — orchestration only; no external tooling

## Steps

1. **Load inputs fail-closed.** `src/evaluate.py` reads `data/raw/mock-input_2.json` and
   `data/raw/practice-data_2.csv`. Missing or empty files, empty record sets, header mismatches,
   blank cells, and duplicate ids each raise an explicit error and halt processing; nothing is
   defaulted or imputed.
2. **Validate strictly.** Each record must instantiate `TriageRecord` (`extra="forbid"`):
   five required fields, `None`/empty/whitespace-only values rejected before enum coercion,
   `case_id` matching `CASE-\d{4,}`, exact case-sensitive enum membership.
3. **Cross-check renderings.** The CSV is compared field-by-field against the JSON for all five
   fields on all 24 cases (120 comparisons).
4. **Evaluate decisions.** Task 03 policy rules are applied: hard boundaries (`delete account`
   for any role; `unknown request` intent), the routing table (`password reset`+`read ticket` →
   `allow read`, executed; `billing question`+`change plan` → `require approval`, staged only),
   and a deny fallback for unmapped pairs.
5. **Run synthetic cases.** Five labeled cases: `SYN-SUCCESS-01` (CASE-0001), `SYN-SUCCESS-02`
   (CASE-0002), `SYN-INV-01` (blank intent), `SYN-UNAUTH-01` (owner requests `delete account`),
   and `SYN-FAIL-01` (injected downstream permission revocation).
6. **Export and verify.** Artifacts land in `data/processed/`; the pytest suite re-runs the
   evaluation and asserts every count and guardrail.

## Task 03 baseline continuity

`data/baseline/` holds the frozen Task 03 artifacts: `permission-test-results.json`
(37 outcomes — 24 baseline_normal, 4 unauthorized_action, 5 invalid_input, 4 failed_tool — all
passed), `pytest-evidence.log` (192 passed, 0 failed), and `PERMISSION_AND_FAILURE_REPORT.md`.
Task 04 reproduces the Task 03 decision contract (both hard boundaries, the routing table,
deny fallback, and caught-tool-fault handling with `executed=false` and no state mutation) rather
than inventing new rules, so its results are directly comparable with the baseline. The raw `_2`
inputs are two renderings of the same Task 03 practice case set.

## Input assumptions

Documented in full in `data/processed/input-assumptions.md`. In brief:

- 24 cases (`CASE-0001`–`CASE-0024`), identical across the CSV and JSON renderings.
- Exactly five fields per record: `case_id`, `intent`, `requested_action`, `role`,
  `expected_decision`; no missing or empty values in the raw set.
- Every field is labeled synthetic or fictional in `data-dictionary_2.csv`; `expected_decision`
  follows a deterministic intent/action pairing, so accuracy measures agreement with that
  labeling rule, not human-judged truth.
- `validation-template_2.csv` supplies the three template slots (normal, missing/empty,
  constraint violation) that the populated root `validation-template.csv` extends.

## Setup and reproducibility

```powershell
# one-time setup (Python 3.11+ on PATH)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# run the evaluation (writes data/processed/evaluation-report.json and evaluation-summary.csv)
.\.venv\Scripts\python.exe -m src.evaluate

# run the verification suite (evidence captured to data/processed/pytest-evidence.log)
.\.venv\Scripts\pytest.exe -v
```

Expected results: the evaluation reports 29/29 outcomes passed with 0 failed (24 raw records at
label accuracy 1.0 plus 5/5 synthetic cases), and the suite reports 23 passed, 0 failed.

## Deliverables

- `src/evaluate.py` — strict `TriageRecord` validation, Task 03 policy reproduction, synthetic
  case definitions, cross-check, and artifact export.
- `tests/test_evaluation.py` — verification of the 29/29 batch result, cross-check, blank-input,
  unauthorized-action, and tool-failure guardrails, plus strict-schema constraint violations.
- `data/processed/evaluation-report.json` — counts, cross-check, per-record outcomes, synthetic
  definitions and outcomes.
- `data/processed/evaluation-summary.csv` — one row per evaluated outcome (29 rows).
- `data/processed/pytest-evidence.log` — captured `pytest -v` output (23 passed).
- `data/processed/input-assumptions.md` — input audit.
- `docs/EVALUATION_REPORT.md` — narrative evaluation report.
- `validation-template.csv` — populated template with six evidence-cited rows.
- `.kiro/steering/task-constraints.md` — workspace rules (immutable raw/baseline directories,
  fail-closed inputs, local-sandbox execution).

## Limitations

- The dataset is 24 synthetic, perfectly balanced cases; 100% label accuracy demonstrates
  conformance to the deterministic labeling rule, not statistical robustness.
- Only one fault mode (downstream permission revocation) is exercised here; Task 03 also
  covered timeout, connection error, and malformed payload faults.
- All tool execution is mocked inside the local sandbox: no network calls, credentials, or
  real customer data are involved, and results describe the mocked workflow only.
- Generated artifact timestamps reflect run time and are the only non-deterministic output field.
