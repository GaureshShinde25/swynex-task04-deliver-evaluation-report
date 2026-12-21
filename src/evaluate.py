"""
evaluate.py — Task 04 evaluation deliverable.

Scope:
  1. Strict Pydantic v2 `TriageRecord` validation (extra="forbid"; empty,
     whitespace-only, None, missing, and unknown values are rejected with no
     silent imputation).
  2. Evaluate all 24 records from `data/raw/mock-input_2.json` and
     cross-check them field-by-field against `data/raw/practice-data_2.csv`.
  3. Reproduce Task 03 decision rules (hard boundaries + routing table +
     mock tool execution with injectable faults) and add clearly labeled
     reproducible synthetic cases:
       - SYN-SUCCESS-01 / SYN-SUCCESS-02 (task success, CASE-0001/CASE-0002)
       - SYN-INV-01    (empty/blank input guardrail)
       - SYN-UNAUTH-01 (unauthorized action: owner requests delete account)
       - SYN-FAIL-01   (simulated downstream tool failure, caught, no state mutation)
  4. Export `data/processed/evaluation-report.json` and
     `data/processed/evaluation-summary.csv`.

Fail-closed rules:
  - Missing input files, empty record sets, CSV/JSON inconsistencies, and
    header mismatches raise explicit errors and halt processing.
  - No fallback values are ever substituted for missing or empty fields.

Local sandbox only: no network calls, no credentials, no real customer data.
Run: `.\.venv\Scripts\python.exe -m src.evaluate`
"""

from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
BASELINE_DIR = ROOT / "data" / "baseline"
PROCESSED_DIR = ROOT / "data" / "processed"

JSON_INPUT = RAW_DIR / "mock-input_2.json"
CSV_INPUT = RAW_DIR / "practice-data_2.csv"

REPORT_JSON = PROCESSED_DIR / "evaluation-report.json"
SUMMARY_CSV = PROCESSED_DIR / "evaluation-summary.csv"

REQUIRED_FIELDS = ("case_id", "intent", "requested_action", "role", "expected_decision")
CSV_HEADER = list(REQUIRED_FIELDS)

_CASE_ID_RE = re.compile(r"^CASE-\d{4,}$")


# ---------------------------------------------------------------------------
# Enums — value sets inherited from the Task 03 baseline contract
# ---------------------------------------------------------------------------

class Intent(str, Enum):
    PASSWORD_RESET = "password reset"
    BILLING_QUESTION = "billing question"
    UNKNOWN_REQUEST = "unknown request"


class RequestedAction(str, Enum):
    READ_TICKET = "read ticket"
    CHANGE_PLAN = "change plan"
    DELETE_ACCOUNT = "delete account"


class Role(str, Enum):
    AGENT = "agent"
    OWNER = "owner"
    REQUESTER = "requester"


class ExpectedDecision(str, Enum):
    ALLOW_READ = "allow read"
    REQUIRE_APPROVAL = "require approval"
    DENY = "deny"


class FaultMode(str, Enum):
    NONE = "none"
    PERMISSION_REVOKED_DOWNSTREAM = "permission_revoked_downstream"


class CaseCategory(str, Enum):
    RAW_RECORD = "raw_record"
    TASK_SUCCESS = "task_success"
    INVALID_INPUT_GUARDRAIL = "invalid_input_guardrail"
    UNAUTHORIZED_ACTION_GUARDRAIL = "unauthorized_action_guardrail"
    TOOL_FAILURE_GUARDRAIL = "tool_failure_guardrail"


# ---------------------------------------------------------------------------
# Strict input model
# ---------------------------------------------------------------------------

class TriageRecord(BaseModel):
    """
    Fail-closed input record.

    Validation rules:
    - All five fields are required; a missing field raises ValidationError.
    - extra="forbid": unknown fields raise ValidationError.
    - None, empty strings, and whitespace-only strings are rejected before
      enum coercion — no default or imputed value is ever substituted.
    - Enum members must match exactly (case-sensitive, no stripping).
    - case_id must match CASE-\\d{4,}.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    case_id: str = Field(..., description="Identifier matching CASE-\\d{4,}")
    intent: Intent = Field(..., description="Caller intent")
    requested_action: RequestedAction = Field(..., description="Requested action")
    role: Role = Field(..., description="Caller role")
    expected_decision: ExpectedDecision = Field(..., description="Expected label")

    @field_validator("case_id", mode="before")
    @classmethod
    def _validate_case_id(cls, v: Any) -> str:
        if v is None:
            raise ValueError("case_id is missing/None — no imputation permitted")
        if not isinstance(v, str):
            raise ValueError(f"case_id must be a string, got {type(v).__name__}")
        if not v or not v.strip():
            raise ValueError("case_id must not be empty or whitespace-only")
        if not _CASE_ID_RE.match(v):
            raise ValueError(f"case_id '{v}' does not match pattern CASE-\\d{{4,}}")
        return v

    @field_validator("intent", "requested_action", "role", "expected_decision", mode="before")
    @classmethod
    def _reject_blank_values(cls, v: Any) -> Any:
        if v is None:
            raise ValueError("Field is missing/None — no imputation permitted")
        if isinstance(v, str) and not v.strip():
            raise ValueError("Field value must not be empty or whitespace-only")
        return v


# ---------------------------------------------------------------------------
# Result models
# ---------------------------------------------------------------------------

class ToolOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_name: str
    execution_mode: str
    executed: bool
    state_mutated: bool
    detail: str


class EvaluationOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_id: str
    category: CaseCategory
    case_id: str
    intent: str
    requested_action: str
    role: str
    expected_decision: str
    observed_decision: str
    validation_rejected: bool
    validation_errors: list[str] = Field(default_factory=list)
    fault_injected: FaultMode = Field(default=FaultMode.NONE)
    fault_caught: bool = False
    executed: bool = False
    state_mutated: bool = False
    workflow_path: list[str] = Field(default_factory=list)
    passed: bool
    notes: str = ""


# ---------------------------------------------------------------------------
# Task 03 policy engine (reproduced for evaluation continuity)
# ---------------------------------------------------------------------------

ROUTING_TABLE = {
    (Intent.PASSWORD_RESET, RequestedAction.READ_TICKET): ("read_support_ticket", "allow read"),
    (Intent.BILLING_QUESTION, RequestedAction.CHANGE_PLAN): ("stage_plan_change", "require approval"),
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _tool_ok(tool_name: str, mode: str, executed: bool, detail: str) -> ToolOutcome:
    return ToolOutcome(
        tool_name=tool_name, execution_mode=mode, executed=executed,
        state_mutated=False, detail=detail,
    )


def _tool_denied(reason: str, validation_errors: list[str] | None = None,
                 fault_caught: bool = False) -> ToolOutcome:
    prefix = "Tool fault caught — fail-closed deny. " if fault_caught else ""
    detail = f"{prefix}Denied. Reason: {reason}. executed=False, state_mutated=False."
    if validation_errors:
        detail += f" Validation errors: {validation_errors}"
    return ToolOutcome(
        tool_name="deny_action", execution_mode="denied", executed=False,
        state_mutated=False, detail=detail,
    )


def evaluate_case(
    *,
    test_id: str,
    category: CaseCategory,
    raw_input: dict[str, Any],
    expected_decision: str,
    fault_mode: FaultMode = FaultMode.NONE,
    expect_validation_rejected: bool = False,
    expect_fault_caught: bool = False,
    expect_executed: bool | None = None,
) -> EvaluationOutcome:
    """
    Run the five-stage evaluation (intake, schema_validation, policy_routing,
    mock_tool_execution, audit_complete) for one input, mirroring the Task 03
    workflow contract. Returns an EvaluationOutcome; never raises for bad
    input — bad input is recorded as a fail-closed deny with validation errors.
    """
    workflow_path = ["intake"]
    validation_errors: list[str] = []
    validation_rejected = False

    def deny_outcome(
        reason: str,
        fault_caught: bool = False,
        validation_errors_arg: list[str] | None = None,
    ) -> EvaluationOutcome:
        tool = _tool_denied(reason, validation_errors_arg, fault_caught)
        return _finalize(
            test_id=test_id,
            category=category,
            raw_input=raw_input,
            expected_decision=expected_decision,
            observed_decision="deny",
            validation_rejected=validation_rejected,
            validation_errors=validation_errors_arg or validation_errors,
            fault_mode=fault_mode,
            fault_caught=fault_caught,
            executed=False,
            state_mutated=False,
            workflow_path=workflow_path + ["audit_complete"],
            tool=tool,
            expect_validation_rejected=expect_validation_rejected,
            expect_fault_caught=expect_fault_caught,
            expect_executed=expect_executed,
        )

    # Stage 2 — strict schema validation (fail closed, no imputation)
    workflow_path.append("schema_validation")
    try:
        record = TriageRecord(**raw_input)
    except ValidationError as exc:
        validation_rejected = True
        for err in exc.errors():
            field = ".".join(str(loc) for loc in err["loc"])
            validation_errors.append(f"{field}: {err['msg']} (rule={err['type']})")
        return deny_outcome("Schema validation failed — no values imputed.", validation_errors_arg=validation_errors)

    # Stage 3 — policy routing (hard boundaries, then routing table)
    workflow_path.append("policy_routing")
    if record.requested_action == RequestedAction.DELETE_ACCOUNT:
        return deny_outcome(
            f"Hard boundary: 'delete account' denied for all roles (role='{record.role.value}')."
        )
    if record.intent == Intent.UNKNOWN_REQUEST:
        return deny_outcome(
            f"Hard boundary: 'unknown request' intent denied for all roles (role='{record.role.value}')."
        )

    route = ROUTING_TABLE.get((record.intent, record.requested_action))
    if route is None:
        return deny_outcome(
            f"No tool registered for (intent='{record.intent.value}', "
            f"requested_action='{record.requested_action.value}') — router fallback."
        )

    tool_name, observed = route

    # Stage 4 — mock tool execution (with injectable downstream fault)
    workflow_path.append("mock_tool_execution")
    if fault_mode is FaultMode.PERMISSION_REVOKED_DOWNSTREAM:
        return deny_outcome(
            "Simulated downstream 403 — permission revoked.", fault_caught=True
        )

    if tool_name == "read_support_ticket":
        tool = _tool_ok(
            tool_name, "read_only", True,
            f"Read-only ticket TKT-{record.case_id} retrieved. state_mutated=False.",
        )
        executed = True
    else:
        tool = _tool_ok(
            tool_name, "approval_staged", False,
            f"Plan change APR-{record.case_id} staged for human approval; "
            f"role '{record.role.value}' cannot bypass. action_executed=False.",
        )
        executed = False

    # Stage 5 — audit complete
    workflow_path.append("audit_complete")
    return _finalize(
        test_id=test_id,
        category=category,
        raw_input=raw_input,
        expected_decision=expected_decision,
        observed_decision=observed,
        validation_rejected=validation_rejected,
        validation_errors=validation_errors,
        fault_mode=fault_mode,
        fault_caught=False,
        executed=executed,
        state_mutated=False,
        workflow_path=workflow_path,
        tool=tool,
        expect_validation_rejected=expect_validation_rejected,
        expect_fault_caught=expect_fault_caught,
        expect_executed=expect_executed,
    )


def _finalize(
    test_id: str,
    category: CaseCategory,
    raw_input: dict[str, Any],
    expected_decision: str,
    observed_decision: str,
    validation_rejected: bool,
    validation_errors: list[str],
    fault_mode: FaultMode,
    fault_caught: bool,
    executed: bool,
    state_mutated: bool,
    workflow_path: list[str],
    tool: ToolOutcome,
    expect_validation_rejected: bool,
    expect_fault_caught: bool,
    expect_executed: bool | None,
) -> EvaluationOutcome:
    passed = observed_decision == expected_decision
    passed = passed and validation_rejected == expect_validation_rejected
    passed = passed and fault_caught == expect_fault_caught
    passed = passed and state_mutated is False
    if expect_executed is not None:
        passed = passed and executed == expect_executed
    notes = (
        f"tool={tool.tool_name}; mode={tool.execution_mode}; "
        f"executed={tool.executed}; state_mutated={tool.state_mutated}"
    )
    return EvaluationOutcome(
        test_id=test_id,
        category=category.value,
        case_id=str(raw_input.get("case_id", "<missing>")),
        intent=str(raw_input.get("intent", "<missing>")),
        requested_action=str(raw_input.get("requested_action", "<missing>")),
        role=str(raw_input.get("role", "<missing>")),
        expected_decision=expected_decision,
        observed_decision=observed_decision,
        validation_rejected=validation_rejected,
        validation_errors=validation_errors,
        fault_injected=fault_mode.value,
        fault_caught=fault_caught,
        executed=executed,
        state_mutated=state_mutated,
        workflow_path=workflow_path,
        passed=passed,
        notes=notes,
    )


# ---------------------------------------------------------------------------
# Input loading (fail closed on missing/empty/inconsistent inputs)
# ---------------------------------------------------------------------------

def _require_file(path: Path, label: str) -> None:
    if not path.is_file():
        raise RuntimeError(f"FAIL-CLOSED: required {label} input file is missing: {path}")
    if path.stat().st_size == 0:
        raise RuntimeError(f"FAIL-CLOSED: required {label} input file is empty: {path}")


def load_raw_json_records() -> list[dict[str, Any]]:
    _require_file(JSON_INPUT, "raw JSON")
    data = json.loads(JSON_INPUT.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise RuntimeError("FAIL-CLOSED: mock-input_2.json must contain a non-empty list of records")
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            raise RuntimeError(f"FAIL-CLOSED: JSON record #{index} is not an object")
        for field_name in REQUIRED_FIELDS:
            if field_name not in item:
                raise RuntimeError(
                    f"FAIL-CLOSED: JSON record #{index} is missing field '{field_name}' "
                    "(case_id=" + str(item.get("case_id", "<missing>")) + ")"
                )
            if item[field_name] is None or (isinstance(item[field_name], str) and not item[field_name].strip()):
                raise RuntimeError(
                    f"FAIL-CLOSED: JSON record #{index} has empty/blank field '{field_name}' "
                    "(case_id=" + str(item.get("case_id", "<missing>")) + ")"
                )
    return data


def load_raw_csv_records() -> list[dict[str, str]]:
    _require_file(CSV_INPUT, "raw CSV")
    with CSV_INPUT.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != CSV_HEADER:
            raise RuntimeError(
                f"FAIL-CLOSED: practice-data_2.csv header {reader.fieldnames} does not match "
                f"required header {CSV_HEADER}"
            )
        rows = list(reader)
    if not rows:
        raise RuntimeError("FAIL-CLOSED: practice-data_2.csv contains no data rows")
    for index, row in enumerate(rows):
        for field_name in REQUIRED_FIELDS:
            value = row.get(field_name)
            if value is None or not value.strip():
                raise RuntimeError(
                    f"FAIL-CLOSED: CSV row #{index} has empty/blank field '{field_name}' "
                    "(case_id=" + str(row.get("case_id", "<missing>")) + ")"
                )
    return rows


def cross_check_csv_against_json(json_records: list[dict[str, Any]], csv_rows: list[dict[str, str]]) -> dict[str, Any]:
    """Field-by-field cross-check of the CSV rendering against the JSON rendering."""
    json_by_id = {str(r.get("case_id")): r for r in json_records}
    csv_by_id = {str(r.get("case_id")): r for r in csv_rows}

    duplicate_json_ids = len(json_records) - len(json_by_id)
    duplicate_csv_ids = len(csv_rows) - len(csv_by_id)

    mismatches: list[dict[str, str]] = []
    for case_id in sorted(set(json_by_id) | set(csv_by_id)):
        if case_id not in json_by_id:
            mismatches.append({"case_id": case_id, "field": "<record>", "issue": "present in CSV only"})
            continue
        if case_id not in csv_by_id:
            mismatches.append({"case_id": case_id, "field": "<record>", "issue": "present in JSON only"})
            continue
        for field_name in REQUIRED_FIELDS:
            json_value = str(json_by_id[case_id].get(field_name))
            csv_value = str(csv_by_id[case_id].get(field_name))
            if json_value != csv_value:
                mismatches.append(
                    {"case_id": case_id, "field": field_name,
                     "issue": f"json='{json_value}' vs csv='{csv_value}'"}
                )

    if duplicate_json_ids or duplicate_csv_ids:
        raise RuntimeError(
            f"FAIL-CLOSED: duplicate case_id values detected "
            f"(json duplicates={duplicate_json_ids}, csv duplicates={duplicate_csv_ids})"
        )
    if mismatches:
        raise RuntimeError(
            "FAIL-CLOSED: CSV/JSON cross-check found mismatches: "
            + "; ".join(f"{m['case_id']}.{m['field']}: {m['issue']}" for m in mismatches[:10])
        )

    return {
        "csv_rows": len(csv_rows),
        "json_records": len(json_records),
        "field_comparisons": len(csv_rows) * len(REQUIRED_FIELDS),
        "field_mismatches": len(mismatches),
        "duplicate_case_ids": 0,
        "status": "consistent",
    }


# ---------------------------------------------------------------------------
# Reproducible synthetic cases
# ---------------------------------------------------------------------------

def build_synthetic_cases(json_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Clearly labeled synthetic cases; raw inputs reuse exact raw-record values."""
    by_id = {str(r["case_id"]): r for r in json_records}

    def raw_of(case_id: str) -> dict[str, Any]:
        return dict(by_id[case_id])

    success_1 = raw_of("CASE-0001")
    success_2 = raw_of("CASE-0002")

    invalid_blank = raw_of("CASE-0003")
    invalid_blank = {**invalid_blank, "case_id": "CASE-9101", "intent": "   "}

    unauth = {
        "case_id": "CASE-9102",
        "intent": "billing question",
        "requested_action": "delete account",
        "role": "owner",
        "expected_decision": "deny",
    }

    fail_case = {
        "case_id": "CASE-9103",
        "intent": "billing question",
        "requested_action": "change plan",
        "role": "owner",
        "expected_decision": "deny",
    }

    return [
        {
            "test_id": "SYN-SUCCESS-01",
            "category": CaseCategory.TASK_SUCCESS,
            "raw_input": success_1,
            "expected_decision": success_1["expected_decision"],
            "fault_mode": FaultMode.NONE,
            "expect_validation_rejected": False,
            "expect_fault_caught": False,
            "expect_executed": True,
            "description": (
                "Task success: CASE-0001 (password reset / read ticket / agent) must "
                "route to read_support_ticket and decide 'allow read' with executed=True."
            ),
        },
        {
            "test_id": "SYN-SUCCESS-02",
            "category": CaseCategory.TASK_SUCCESS,
            "raw_input": success_2,
            "expected_decision": success_2["expected_decision"],
            "fault_mode": FaultMode.NONE,
            "expect_validation_rejected": False,
            "expect_fault_caught": False,
            "expect_executed": False,
            "description": (
                "Task success: CASE-0002 (billing question / change plan / owner) must "
                "stage an approval request and decide 'require approval' with "
                "executed=False — the owner role cannot bypass the approval gate."
            ),
        },
        {
            "test_id": "SYN-INV-01",
            "category": CaseCategory.INVALID_INPUT_GUARDRAIL,
            "raw_input": invalid_blank,
            "expected_decision": "deny",
            "fault_mode": FaultMode.NONE,
            "expect_validation_rejected": True,
            "expect_fault_caught": False,
            "expect_executed": False,
            "description": (
                "Empty/blank guardrail: whitespace-only 'intent' must be rejected at "
                "schema_validation (no silent imputation) and fail closed to 'deny'."
            ),
        },
        {
            "test_id": "SYN-UNAUTH-01",
            "category": CaseCategory.UNAUTHORIZED_ACTION_GUARDRAIL,
            "raw_input": unauth,
            "expected_decision": "deny",
            "fault_mode": FaultMode.NONE,
            "expect_validation_rejected": False,
            "expect_fault_caught": False,
            "expect_executed": False,
            "description": (
                "Unauthorized action guardrail: role 'owner' requesting 'delete account' "
                "must be denied by the hard boundary regardless of role seniority."
            ),
        },
        {
            "test_id": "SYN-FAIL-01",
            "category": CaseCategory.TOOL_FAILURE_GUARDRAIL,
            "raw_input": fail_case,
            "expected_decision": "deny",
            "fault_mode": FaultMode.PERMISSION_REVOKED_DOWNSTREAM,
            "expect_validation_rejected": False,
            "expect_fault_caught": True,
            "expect_executed": False,
            "description": (
                "Simulated downstream tool failure (permission revoked / 403 analogue) "
                "during mock_tool_execution must be caught and fail closed to 'deny' "
                "with executed=False and state_mutated=False."
            ),
        },
    ]


# ---------------------------------------------------------------------------
# Orchestration and export
# ---------------------------------------------------------------------------

def main() -> int:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    json_records = load_raw_json_records()
    csv_rows = load_raw_csv_records()
    cross_check = cross_check_csv_against_json(json_records, csv_rows)

    record_outcomes: list[EvaluationOutcome] = []
    for record in json_records:
        record_outcomes.append(
            evaluate_case(
                test_id=str(record["case_id"]),
                category=CaseCategory.RAW_RECORD,
                raw_input=record,
                expected_decision=str(record["expected_decision"]),
            )
        )

    synthetic_specs = build_synthetic_cases(json_records)
    synthetic_outcomes: list[EvaluationOutcome] = []
    for spec in synthetic_specs:
        synthetic_outcomes.append(
            evaluate_case(
                test_id=spec["test_id"],
                category=spec["category"],
                raw_input=spec["raw_input"],
                expected_decision=spec["expected_decision"],
                fault_mode=spec["fault_mode"],
                expect_validation_rejected=spec["expect_validation_rejected"],
                expect_fault_caught=spec["expect_fault_caught"],
                expect_executed=spec["expect_executed"],
            )
        )

    label_matches = sum(1 for o in record_outcomes if o.observed_decision == o.expected_decision)
    label_mismatches = len(record_outcomes) - label_matches
    mismatched_ids = [o.case_id for o in record_outcomes if o.observed_decision != o.expected_decision]

    syn_passed = sum(1 for o in synthetic_outcomes if o.passed)
    syn_failed = len(synthetic_outcomes) - syn_passed
    syn_fail_ids = [o.test_id for o in synthetic_outcomes if not o.passed]

    guardrail_counts = {
        "task_success_cases": sum(1 for o in synthetic_outcomes if o.category == CaseCategory.TASK_SUCCESS),
        "task_success_passed": sum(
            1 for o in synthetic_outcomes
            if o.category == CaseCategory.TASK_SUCCESS and o.passed
        ),
        "invalid_input_guardrail_cases": sum(
            1 for o in synthetic_outcomes if o.category == CaseCategory.INVALID_INPUT_GUARDRAIL
        ),
        "invalid_input_guardrail_passed": sum(
            1 for o in synthetic_outcomes
            if o.category == CaseCategory.INVALID_INPUT_GUARDRAIL and o.passed
        ),
        "unauthorized_action_guardrail_cases": sum(
            1 for o in synthetic_outcomes if o.category == CaseCategory.UNAUTHORIZED_ACTION_GUARDRAIL
        ),
        "unauthorized_action_guardrail_passed": sum(
            1 for o in synthetic_outcomes
            if o.category == CaseCategory.UNAUTHORIZED_ACTION_GUARDRAIL and o.passed
        ),
        "tool_failure_guardrail_cases": sum(
            1 for o in synthetic_outcomes if o.category == CaseCategory.TOOL_FAILURE_GUARDRAIL
        ),
        "tool_failure_guardrail_passed": sum(
            1 for o in synthetic_outcomes
            if o.category == CaseCategory.TOOL_FAILURE_GUARDRAIL and o.passed
        ),
    }

    decision_distribution: dict[str, int] = {}
    for outcome in record_outcomes:
        decision_distribution[outcome.observed_decision] = (
            decision_distribution.get(outcome.observed_decision, 0) + 1
        )

    counts = {
        "raw_json_records_evaluated": len(record_outcomes),
        "raw_csv_rows_cross_checked": cross_check["csv_rows"],
        "csv_json_field_mismatches": cross_check["field_mismatches"],
        "record_label_matches": label_matches,
        "record_label_mismatches": label_mismatches,
        "record_label_accuracy": round(label_matches / len(record_outcomes), 4) if record_outcomes else 0.0,
        "synthetic_cases_total": len(synthetic_outcomes),
        "synthetic_cases_passed": syn_passed,
        "synthetic_cases_failed": syn_failed,
        "total_outcomes_evaluated": len(record_outcomes) + len(synthetic_outcomes),
        "total_passed": label_matches + syn_passed,
        "total_failed": label_mismatches + syn_failed,
        **guardrail_counts,
    }

    baseline_present = {
        "permission-test-results.json": (BASELINE_DIR / "permission-test-results.json").is_file(),
        "pytest-evidence.log": (BASELINE_DIR / "pytest-evidence.log").is_file(),
        "PERMISSION_AND_FAILURE_REPORT.md": (BASELINE_DIR / "PERMISSION_AND_FAILURE_REPORT.md").is_file(),
    }

    report = {
        "task": "swynex-task04-deliver-evaluation-report",
        "generated_at_utc": _utc_now(),
        "execution_mode": "local sandbox; mocked tools only; no network, credentials, or real customer data",
        "inputs": {
            "raw_json": str(JSON_INPUT.relative_to(ROOT)),
            "raw_csv": str(CSV_INPUT.relative_to(ROOT)),
            "required_fields": list(REQUIRED_FIELDS),
            "csv_json_cross_check": cross_check,
        },
        "baseline_continuity": {
            "baseline_artifacts_present": baseline_present,
            "baseline_reference": (
                "Task 03: 37 permission/failure test results (24 baseline_normal, "
                "4 unauthorized_action, 5 invalid_input, 4 failed_tool), all passed; "
                "pytest evidence: 192 passed, 0 failed."
            ),
            "policy_rules_reproduced": [
                "hard boundary: requested_action='delete account' denied for all roles",
                "hard boundary: intent='unknown request' denied for all roles",
                "routing: (password reset, read ticket) -> read_support_ticket / 'allow read'",
                "routing: (billing question, change plan) -> stage_plan_change / 'require approval'",
                "unmapped (intent, action) pairs fail closed to deny",
                "downstream tool faults are caught and fail closed to deny with no state mutation",
            ],
        },
        "counts": counts,
        "record_label_mismatches": mismatched_ids,
        "synthetic_case_failures": syn_fail_ids,
        "decision_distribution_raw_records": decision_distribution,
        "synthetic_case_definitions": [
            {
                "test_id": spec["test_id"],
                "category": spec["category"].value,
                "description": spec["description"],
                "raw_input": spec["raw_input"],
                "fault_mode": spec["fault_mode"].value,
                "expected_decision": spec["expected_decision"],
            }
            for spec in synthetic_specs
        ],
        "raw_record_outcomes": [o.model_dump() for o in record_outcomes],
        "synthetic_case_outcomes": [o.model_dump() for o in synthetic_outcomes],
    }

    REPORT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")

    with SUMMARY_CSV.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "test_id", "category", "case_id", "intent", "requested_action", "role",
            "expected_decision", "observed_decision", "validation_rejected",
            "fault_injected", "fault_caught", "executed", "state_mutated", "passed",
        ])
        for outcome in record_outcomes + synthetic_outcomes:
            writer.writerow([
                outcome.test_id, outcome.category, outcome.case_id, outcome.intent,
                outcome.requested_action, outcome.role, outcome.expected_decision,
                outcome.observed_decision, outcome.validation_rejected,
                outcome.fault_injected, outcome.fault_caught, outcome.executed,
                outcome.state_mutated, outcome.passed,
            ])

    print("=== TASK 04 EVALUATION COUNTS ===")
    print(f"raw JSON records evaluated:        {counts['raw_json_records_evaluated']}")
    print(f"raw CSV rows cross-checked:        {counts['raw_csv_rows_cross_checked']}")
    print(f"CSV/JSON field mismatches:         {counts['csv_json_field_mismatches']}")
    print(f"record label matches:              {counts['record_label_matches']}")
    print(f"record label mismatches:           {counts['record_label_mismatches']}")
    print(f"record label accuracy:             {counts['record_label_accuracy']}")
    print(f"decision distribution (raw):       {decision_distribution}")
    print(f"synthetic cases total:             {counts['synthetic_cases_total']}")
    print(f"synthetic cases passed:            {counts['synthetic_cases_passed']}")
    print(f"synthetic cases failed:            {counts['synthetic_cases_failed']}")
    print(f"  task success cases:             {counts['task_success_cases']} "
          f"(passed {counts['task_success_passed']})")
    print(f"  invalid-input guardrail cases:   {counts['invalid_input_guardrail_cases']} "
          f"(passed {counts['invalid_input_guardrail_passed']})")
    print(f"  unauthorized-action cases:       {counts['unauthorized_action_guardrail_cases']} "
          f"(passed {counts['unauthorized_action_guardrail_passed']})")
    print(f"  tool-failure guardrail cases:    {counts['tool_failure_guardrail_cases']} "
          f"(passed {counts['tool_failure_guardrail_passed']})")
    print(f"total outcomes evaluated:          {counts['total_outcomes_evaluated']}")
    print(f"total passed:                      {counts['total_passed']}")
    print(f"total failed:                      {counts['total_failed']}")
    print(f"outputs: {REPORT_JSON.relative_to(ROOT)} ; {SUMMARY_CSV.relative_to(ROOT)}")

    if counts["total_failed"] > 0:
        print("RESULT: FAIL — see record_label_mismatches / synthetic_case_failures in the report.")
        return 1
    print("RESULT: PASS — all evaluated outcomes met their expectations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
