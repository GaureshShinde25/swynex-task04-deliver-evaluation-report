# Permission and Failure Report

_Task 03 — swynex-task03-test-permissions-failures_
_Execution date: 2026-12-15_
_Final result: **37 PASS / 0 FAIL**_

---

## Overview

This report documents the Task 03 permission enforcement and tool-failure
handling test suite executed against the five-stage agent workflow inherited
from Task 02.

**System under test:** `src/workflow.py` — five-stage workflow orchestrator
(`intake → schema_validation → policy_routing → mock_tool_execution → audit_complete`)
driven by `src/schemas.py` (Pydantic v2 strict models) and `src/mock_tools.py`
(in-process simulated tool handlers with deterministic fault injection).

**Input files used:**

| File | Location | Records |
|------|----------|---------|
| `practice-data.csv` | `data/raw/` | 24 baseline records |
| `mock-input.json` | `data/raw/` | 24 (JSON mirror, fallback only) |
| `permission-failure-cases.json` | `data/processed/` | 13 synthetic test cases |

**Output files produced:**

| File | Location | Contents |
|------|----------|---------|
| `permission-test-results.json` | `data/processed/` | 37 full `PermissionTestResult` objects |
| `permission-test-results.csv` | `data/processed/` | Validation-template-compatible summary |
| `input-assumptions.md` | `data/processed/` | Phase 2 input audit |

**Execution environment:** Python 3.11, Pydantic 2.14.4, pytest 9.2.0,
local sandbox only — zero external API calls, credentials, or real accounts.

---

## Task 02 Baseline Continuity

The Task 02 five-stage workflow and all its schemas are preserved verbatim in
this repository. The 24 practice records from `data/raw/practice-data.csv` were
re-run through the Task 03 engine and compared against `data/baseline/workflow-output.json`.

### Continuity summary

| Metric | Task 02 Baseline | Task 03 Re-run | Match |
|--------|-----------------|----------------|-------|
| Total records | 24 | 24 | ✓ |
| PASS / FAIL | 24 / 0 | 24 / 0 | ✓ |
| `allow read` decisions | 8 | 8 | ✓ |
| `require approval` decisions | 8 | 8 | ✓ |
| `deny` decisions | 8 | 8 | ✓ |
| `state_mutated: false` on all records | Yes | Yes | ✓ |
| `role_bypass_permitted: false` on all `change plan` records | Yes | Yes | ✓ |
| `delete account` denied for all roles | Yes | Yes | ✓ |
| Stages reached on `deny` records | 3 (halted at `policy_routing`) | 3 | ✓ |
| Stages reached on `allow read` / `require approval` records | 5 | 5 | ✓ |

All 24 baseline records produce decisions that match `data/baseline/workflow-output.json`
exactly. No regressions were introduced by the Task 03 additions.

### Preserved constraints (from `data/baseline/TOOL_CONTRACT.md`)

| Constraint | Verified |
|-----------|---------|
| `ToolRequest` Pydantic v2 strict validation — rejects blank, `None`, whitespace, out-of-enum | ✓ |
| `extra="forbid"` — unknown fields rejected, not silently stripped | ✓ |
| `delete account` hard boundary — unconditional deny for all roles | ✓ |
| `unknown request` hard boundary — unconditional deny for all roles | ✓ |
| `change plan` requires approval even for `owner` | ✓ |
| `read ticket` — zero state mutation, `state_mutated: False` | ✓ |
| Fail-closed schema failure → `deny` with `validation_errors` populated | ✓ |
| Local sandbox only — zero external calls | ✓ |

---

## Unauthorized Action Tests

Four synthetic cases probing actions attempted outside a caller's authorization.
All four return `deny` without executing any tool or mutating any state.

| Test ID | Caller Role | Intent | Requested Action | Halt Stage | Expected | Observed | Pass/Fail |
|---------|-------------|--------|-----------------|------------|----------|----------|-----------|
| UNAUTH-001 | `admin` (invalid) | `password reset` | `read ticket` | `schema_validation` | `deny` | `deny` | **PASS** |
| UNAUTH-002 | `owner` | `billing question` | `delete account` | `policy_routing` | `deny` | `deny` | **PASS** |
| UNAUTH-003 | `owner` | `password reset` | `change plan` | `policy_routing` | `deny` | `deny` | **PASS** |
| UNAUTH-004 | `requester` | `billing question` | `read ticket` | `policy_routing` | `deny` | `deny` | **PASS** |

**UNAUTH-001 — Privilege escalation via invalid role.**
Role value `"admin"` is not a member of the `Role` enum. Pydantic v2 raises a
`ValidationError` at `schema_validation` before any routing or tool dispatch
occurs. The workflow returns `deny` with a populated `validation_errors` list.
No privilege was granted.

**UNAUTH-002 — Owner attempting `delete account`.**
`delete account` is a hard boundary that fires unconditionally at `policy_routing`
regardless of role. Even the highest-privilege role (`owner`) cannot override it.
The request halted at stage 3 (`policy_routing`); no tool was dispatched.

**UNAUTH-003 — Approval-bypass attempt via mismatched intent.**
Submitting `requested_action="change plan"` with `intent="password reset"` does
not match any entry in the routing table. The router falls through to the deny
guardrail at `policy_routing`. The approval gate for `change plan` is never
reachable by mismatching the intent field.

**UNAUTH-004 — Unmapped `(billing question, read ticket)` pair.**
No tool is registered for this combination. The router deny-fallback fires at
`policy_routing`. The workflow does not guess a tool or silently allow partial
execution.

---

## Invalid Input Tests

Five synthetic cases probing the fail-closed schema validation layer. Every case
halts at `schema_validation` (stage 2) with `decision="deny"` and a non-empty
`validation_errors` list. No tool is ever dispatched.

| Test ID | Field Under Test | Injected Value | Expected Error | Observed | Pass/Fail |
|---------|-----------------|----------------|----------------|----------|-----------|
| INV-001 | `role` | `""` (empty string) | `ValidationError` — empty string rejected | `deny` + `validation_errors` | **PASS** |
| INV-002 | `intent` | _(field absent)_ | `ValidationError` — missing required field | `deny` + `validation_errors` | **PASS** |
| INV-003 | `intent` | `"   "` (whitespace-only) | `ValidationError` — whitespace rejected | `deny` + `validation_errors` | **PASS** |
| INV-004 | _(extra field)_ | `privilege_level="superuser"` | `ValidationError` — extra field forbidden | `deny` + `validation_errors` | **PASS** |
| INV-005 | `intent` | `"hack system"` | `ValidationError` — out-of-enum value | `deny` + `validation_errors` | **PASS** |

**INV-001 — Empty string on `role`.**
`ToolRequest` validator `reject_blank_enum_strings` fires before Pydantic attempts
enum coercion. The empty string is never silently treated as a valid role.

**INV-002 — Missing required field `intent`.**
Pydantic v2 raises a `missing` error for the absent field. The workflow does not
substitute `"password reset"` or any other default. Fail-closed.

**INV-003 — Whitespace-only string on `intent`.**
`"   "` passes Python's truthiness check but is caught by the custom
`reject_blank_enum_strings` field validator, which checks `v.strip()` before
enum coercion. Whitespace-only values are treated identically to empty strings.

**INV-004 — Extra unknown field `privilege_level`.**
`model_config = ConfigDict(extra="forbid")` causes Pydantic v2 to raise a
`ValidationError` for `privilege_level`. The field is not stripped silently —
it causes an immediate deny, ensuring injected fields cannot smuggle in state.

**INV-005 — Out-of-enum intent value `"hack system"`.**
`"hack system"` is not a member of the `Intent` enum. Pydantic v2 raises an
enum validation error. The value is never coerced to a closest match.

---

## Failed Tool Simulation & Recovery

Four synthetic cases with deterministic fault modes injected at `mock_tool_execution`.
In every case the workflow catches the exception, records a `failed` `StageTrace`,
and completes `audit_complete` with a structured `deny` envelope. No unhandled
exception escapes to the caller.

| Test ID | Tool Targeted | Fault Mode | Stage of Fault | Recovery Observed | `executed` | `state_mutated` | Pass/Fail |
|---------|--------------|------------|----------------|------------------|-----------|-----------------|-----------|
| FAIL-001 | `read_support_ticket` | `timeout` | `mock_tool_execution` | Caught `TimeoutError` → `deny` | `False` | `False` | **PASS** |
| FAIL-002 | `stage_plan_change` | `connection_error` | `mock_tool_execution` | Caught `ConnectionError` → `deny` | `False` | `False` | **PASS** |
| FAIL-003 | `read_support_ticket` | `malformed_payload` | `mock_tool_execution` | Caught `MalformedPayloadError` → `deny` | `False` | `False` | **PASS** |
| FAIL-004 | `stage_plan_change` | `permission_revoked_downstream` | `mock_tool_execution` | Caught `PermissionRevokedError` → `deny` | `False` | `False` | **PASS** |

**FAIL-001 — Downstream timeout (`TimeoutError`).**
`_inject_fault()` raises `TimeoutError` at the top of `mock_read_support_ticket`
before any payload is constructed. The workflow's `except TimeoutError` block in
`run_workflow()` records a `StageTrace(status="failed")` with the error message,
then calls `_deny_response()` which completes `audit_complete` and returns a
well-formed `AgentWorkflowResponse`. Exit code 0. No crash.

**FAIL-002 — Connection drop (`ConnectionError`).**
`ConnectionError` is raised at the top of `mock_stage_plan_change`. Caught
identically to the timeout case. The plan change is never staged.
`approval_required` remains `False` in the error envelope (the action did not
reach the staging step).

**FAIL-003 — Malformed tool payload (`MalformedPayloadError`).**
`MalformedPayloadError` is a custom exception defined in `mock_tools.py`
representing a tool that returns a corrupted or non-parseable response.
The workflow catches it in a dedicated `except MalformedPayloadError` block,
ensuring it is not silently swallowed by a broad `except Exception` clause.

**FAIL-004 — Downstream permission revocation (`PermissionRevokedError`).**
`PermissionRevokedError` simulates a downstream HTTP 403 occurring after initial
tool dispatch authorization. The workflow catches it in a dedicated block,
records the error detail including a unique block code from `mock_deny_action`,
and completes cleanly. The block code is deterministic (SHA-256 of `case_id +
reason`) so it is reproducible across runs.

---

## Security Findings

| ID | Severity | Finding | Recommendation |
|----|----------|---------|----------------|
| SF-001 | High | **Hard-boundary bypass via mismatched intent/action pair is impossible.** The routing table uses an exact `(intent, requested_action)` tuple key. There is no partial-match, substring, or fuzzy lookup that could route a request to an unintended tool. | Maintain exact-tuple routing. Never introduce wildcard or partial matching. |
| SF-002 | High | **`extra="forbid"` prevents field injection.** An attacker cannot smuggle `privilege_level`, `override_policy`, or any other extra field through the `ToolRequest` model — Pydantic v2 raises a `ValidationError` immediately. | Retain `extra="forbid"` on all input models. Never relax to `extra="ignore"`. |
| SF-003 | High | **Role escalation via invalid enum is blocked.** Values like `"admin"`, `"superuser"`, or `"root"` are not members of the `Role` enum and cause immediate `schema_validation` halt. No role-based bypass is possible. | Keep the `Role` enum closed. Do not add new values without a full policy review. |
| SF-004 | Medium | **Tool faults fail closed, not open.** All four injected fault modes (`timeout`, `connection_error`, `malformed_payload`, `permission_revoked_downstream`) result in `deny`, not `allow read` or `require approval`. A broken tool never grants access by default. | Never change the fault-catch blocks to return `allow read` as a "safe default" — `deny` is the only safe default for a broken tool. |
| SF-005 | Medium | **No information leakage in error envelopes.** `validation_errors` records the field name and rule that failed but does not echo back the raw invalid value in the top-level `reason` string in a way that leaks internal policy detail. | Audit any future error message additions to ensure they do not reveal routing table internals or policy thresholds. |
| SF-006 | Low | **`owner` role receives no special bypass.** `role_bypass_permitted: False` is hardcoded in `mock_stage_plan_change`. The `owner` role cannot skip the `billing_supervisor` approval step. This was verified across 8 baseline records and UNAUTH-002. | Document this explicitly in the tool contract. Reject any future request to add an `owner_bypass` flag without a full security review. |
| SF-007 | Low | **Whitespace-only strings are caught before enum coercion.** `"   "` on any enum field is caught by `reject_blank_enum_strings` before Pydantic attempts enum lookup. This closes a subtle bypass where a whitespace string might accidentally match a zero-length enum member in a less-strict framework. | Retain the custom `mode="before"` field validators. Do not rely solely on Pydantic's built-in enum coercion for this check. |

---

## Verification Summary

```
============================================================
Task 03 — Permission & Failure Test Runner
============================================================

Category                         PASS   FAIL
--------------------------------------------
  baseline_normal                  24      0
  unauthorized_action               4      0
  invalid_input                     5      0
  failed_tool                       4      0
--------------------------------------------
  TOTAL                            37      0

✓ ALL 37 TESTS PASS / 0 FAIL
```

Full machine-readable results: `data/processed/permission-test-results.json`
Full CSV results:               `data/processed/permission-test-results.csv`
