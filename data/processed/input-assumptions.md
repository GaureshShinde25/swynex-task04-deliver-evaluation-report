# Input Assumptions — swynex-task04-deliver-evaluation-report

Audit date: 2026-12-15 (session sess_646d57c6-c6e4-4268-af7f-c92fdb0f6f86)
Method: local file inspection only. No external API calls, no credentials, no real customer data.

## 1. Source and provenance

- The workspace started empty. Raw inputs were seeded from the Task 03 sandbox
  (`D:\swynex-task03-test-permissions-failures\data\raw\`) under this task's `_2` filenames:
  `practice-data_2.csv`, `mock-input_2.json`, `data-dictionary_2.csv`, `validation-template_2.csv`.
  The copy was one-time and write-once; `data/raw/` is immutable from here on.
- Baseline artifacts were copied from Task 03 outputs:
  `permission-test-results.json`, `pytest-evidence.log` (both from Task 03's `data\processed\`),
  and `PERMISSION_AND_FAILURE_REPORT.md` (from Task 03's `docs\`). `data/baseline/` is immutable from here on.
- All three baseline source files were present; none were skipped.

## 2. Record counts

| File | Shape | Notes |
|---|---|---|
| `data/raw/practice-data_2.csv` | 24 data rows + 1 header | Records `CASE-0001` … `CASE-0024`, contiguous, no duplicates |
| `data/raw/mock-input_2.json` | 24 JSON objects | Top-level array; case set identical to the CSV |
| `data/raw/data-dictionary_2.csv` | 5 data rows + 1 header | One row per expected field |
| `data/raw/validation-template_2.csv` | 3 data rows + 1 header | Test slots `T01` (normal input), `T02` (missing/empty input), `T03` (constraint violation); observed/pass_fail/evidence columns are blank by design |

The CSV and JSON raw inputs carry the same 24 cases with matching field values; they are two renderings of
one synthetic case set, so 24 is the authoritative record count for evaluation.

## 3. Field inventory (5 fields)

Every raw record, in both the CSV and JSON renderings, exposes exactly these fields:

1. `case_id` — synthetic identifier, format `CASE-NNNN`, preserved as text (leading zero retained).
2. `intent` — fictional practice intent; observed values: `password reset`, `billing question`, `unknown request`.
3. `requested_action` — fictional practice action; observed values: `read ticket`, `change plan`, `delete account`.
4. `role` — fictional practice role; observed values: `agent`, `owner`, `requester`.
5. `expected_decision` — fictional expected outcome; observed values: `allow read`, `require approval`, `deny`.

The data dictionary enumerates the same five fields and no extras. No record is missing a field, and no
field value is empty, so fail-closed handling of missing/empty inputs applies to later pipeline stages,
not to these inputs.

## 4. Synthetic labeling

Per `data-dictionary_2.csv`, every field is explicitly labeled synthetic or fictional:

- `case_id` is a "Synthetic identifier" to preserve as text.
- `intent`, `requested_action`, `role`, and `expected_decision` are each marked a "fictional practice value".

Labels are deterministic rule pairings, not human-judged annotations: `password reset` + `read ticket` maps
to `allow read`, `billing question` + `change plan` maps to `require approval`, and `unknown request` +
`delete account` maps to `deny`, regardless of role. Any evaluation metric computed against these labels
measures agreement with that labeling rule. The dataset contains no real customer data, personal data,
credentials, or production identifiers.

## 5. Baseline audit (`data/baseline/`)

- `permission-test-results.json` — 37 result records; top-level `category` breakdown:
  `baseline_normal` 24, `unauthorized_action` 4, `invalid_input` 5, `failed_tool` 4.
  All 37 records have `"passed": true` and zero records have `"passed": false`.
  (Additional `category` keys such as `password_reset` appear only inside nested mock-tool payloads
  (8 occurrences) and are not top-level result categories.)
  Each record embeds a full workflow response: a five-stage path
  (`intake`, `schema_validation`, `policy_routing`, `mock_tool_execution`, `audit_complete`),
  per-stage traces, mock tool output, and an audit timestamp dated 2026-12-15.
- `pytest-evidence.log` — Task 03 suite run: 192 tests collected, `192 passed, 1 warning in 0.62s`
  on Python 3.11.9 / pytest 9.2.0; zero failures or errors.
- `PERMISSION_AND_FAILURE_REPORT.md` — narrative report whose own summary table lists 37 tests
  (24 baseline_normal, 4 unauthorized_action, 5 invalid_input, 4 failed_tool), all passing, consistent
  with the JSON and the pytest log.

Baseline expectation inherited for Task 04: 24 normal cases decide per the labeling rule above, and
fault-injection cases (unauthorized action, invalid input, failed tool) are caught and reported rather
than silently coerced.

## 6. Assumptions carried forward

- Record count for evaluation inputs is 24; baseline comparison count is 37 test outcomes.
- `expected_decision` is treated as the ground-truth label for evaluation metrics.
- Raw and baseline files are read-only references; every Task 04 output lands in `data/processed/`.
- Missing or empty values anywhere downstream must raise an explicit error (fail closed); no defaults.
- All execution stays inside the local sandbox with mocked tools only.
