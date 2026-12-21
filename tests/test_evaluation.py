r"""
test_evaluation.py — Task 04 verification suite.

Covers:
  - Full batch evaluation: 29/29 outcomes passed, 0 failed (24 raw records + 5 synthetic cases).
  - CSV/JSON cross-check of the two raw renderings (120 field comparisons, 0 mismatches).
  - Blank/whitespace input rejected fail-closed (SYN-INV-01) with no imputation.
  - Unauthorized action blocked regardless of role (SYN-UNAUTH-01).
  - Simulated downstream tool failure reported (SYN-FAIL-01) with executed=false and
    state_mutated=false.
  - Strict TriageRecord validation: extra fields forbidden; missing/None/blank values,
    bad case_id pattern, and unknown enum values all rejected.

All execution is local-sandbox only: no network, credentials, or real customer data.
Run: `.\.venv\Scripts\pytest.exe -v`
"""

from __future__ import annotations

import json

import pytest

from src import evaluate as ev


@pytest.fixture(scope="session")
def report() -> dict:
    """Run the full evaluation once, then load the generated report JSON."""
    exit_code = ev.main()
    assert exit_code == 0, "evaluation main() must exit 0 on a fully passing batch"
    return json.loads(ev.REPORT_JSON.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def synthetic_outcomes(report: dict) -> dict:
    return {o["test_id"]: o for o in report["synthetic_case_outcomes"]}


# ---------------------------------------------------------------------------
# Full batch evaluation
# ---------------------------------------------------------------------------

class TestFullBatchEvaluation:
    def test_total_outcomes_evaluated_is_29(self, report: dict) -> None:
        assert report["counts"]["total_outcomes_evaluated"] == 29

    def test_all_29_outcomes_passed_and_0_failed(self, report: dict) -> None:
        assert report["counts"]["total_passed"] == 29
        assert report["counts"]["total_failed"] == 0

    def test_batch_composition_24_raw_plus_5_synthetic(self, report: dict) -> None:
        assert report["counts"]["raw_json_records_evaluated"] == 24
        assert report["counts"]["synthetic_cases_total"] == 5
        assert len(report["raw_record_outcomes"]) == 24
        assert len(report["synthetic_case_outcomes"]) == 5

    def test_every_outcome_row_is_marked_passed(self, report: dict) -> None:
        rows = report["raw_record_outcomes"] + report["synthetic_case_outcomes"]
        assert len(rows) == 29
        assert all(row["passed"] is True for row in rows)
        assert report["record_label_mismatches"] == []
        assert report["synthetic_case_failures"] == []

    def test_raw_record_label_accuracy_is_1(self, report: dict) -> None:
        assert report["counts"]["record_label_matches"] == 24
        assert report["counts"]["record_label_mismatches"] == 0
        assert report["counts"]["record_label_accuracy"] == 1.0

    def test_decision_distribution_balanced(self, report: dict) -> None:
        assert report["decision_distribution_raw_records"] == {
            "allow read": 8, "require approval": 8, "deny": 8,
        }


# ---------------------------------------------------------------------------
# CSV/JSON cross-check
# ---------------------------------------------------------------------------

class TestCrossCheck:
    def test_cross_check_reports_consistency(self) -> None:
        json_records = ev.load_raw_json_records()
        csv_rows = ev.load_raw_csv_records()
        check = ev.cross_check_csv_against_json(json_records, csv_rows)
        assert check == {
            "csv_rows": 24,
            "json_records": 24,
            "field_comparisons": 120,
            "field_mismatches": 0,
            "duplicate_case_ids": 0,
            "status": "consistent",
        }

    def test_cross_check_embedded_in_report(self, report: dict) -> None:
        assert report["inputs"]["csv_json_cross_check"]["field_mismatches"] == 0
        assert report["inputs"]["csv_json_cross_check"]["status"] == "consistent"

    def test_record_counts_match_across_renderings(self) -> None:
        assert len(ev.load_raw_json_records()) == 24
        assert len(ev.load_raw_csv_records()) == 24


# ---------------------------------------------------------------------------
# SYN-INV-01 — blank/whitespace input fails closed
# ---------------------------------------------------------------------------

class TestBlankInputGuardrail:
    def test_syn_inv_01_reported_fail_closed(self, synthetic_outcomes: dict) -> None:
        outcome = synthetic_outcomes["SYN-INV-01"]
        assert outcome["validation_rejected"] is True
        assert outcome["observed_decision"] == "deny"
        assert outcome["executed"] is False
        assert outcome["state_mutated"] is False
        assert outcome["passed"] is True
        assert outcome["validation_errors"], "validation errors must be recorded, not imputed"
        assert "whitespace-only" in " ".join(outcome["validation_errors"])

    def test_whitespace_intent_rejected_by_triage_record(self) -> None:
        with pytest.raises(Exception) as excinfo:
            ev.TriageRecord(
                case_id="CASE-9101",
                intent="   ",
                requested_action="delete account",
                role="agent",
                expected_decision="deny",
            )
        assert "whitespace-only" in str(excinfo.value)

    def test_empty_string_fields_rejected(self) -> None:
        with pytest.raises(Exception):
            ev.TriageRecord(
                case_id="",
                intent="password reset",
                requested_action="read ticket",
                role="agent",
                expected_decision="allow read",
            )

    def test_none_value_rejected(self) -> None:
        with pytest.raises(Exception):
            ev.TriageRecord(
                case_id="CASE-9101",
                intent=None,
                requested_action="read ticket",
                role="agent",
                expected_decision="allow read",
            )

    def test_missing_field_rejected_without_imputation(self) -> None:
        with pytest.raises(Exception):
            ev.TriageRecord(
                case_id="CASE-9101",
                intent="password reset",
                requested_action="read ticket",
                role="agent",
                # expected_decision intentionally omitted
            )


# ---------------------------------------------------------------------------
# SYN-UNAUTH-01 — unauthorized action blocked
# ---------------------------------------------------------------------------

class TestUnauthorizedActionGuardrail:
    def test_syn_unauth_01_reported_blocked(self, synthetic_outcomes: dict) -> None:
        outcome = synthetic_outcomes["SYN-UNAUTH-01"]
        assert outcome["observed_decision"] == "deny"
        assert outcome["executed"] is False
        assert outcome["state_mutated"] is False
        assert outcome["validation_rejected"] is False
        assert outcome["passed"] is True

    def test_owner_requesting_delete_account_denied_directly(self) -> None:
        outcome = ev.evaluate_case(
            test_id="DIRECT-UNAUTH",
            category=ev.CaseCategory.UNAUTHORIZED_ACTION_GUARDRAIL,
            raw_input={
                "case_id": "CASE-9102",
                "intent": "billing question",
                "requested_action": "delete account",
                "role": "owner",
                "expected_decision": "deny",
            },
            expected_decision="deny",
            expect_executed=False,
        )
        assert outcome.observed_decision == "deny"
        assert outcome.executed is False
        assert outcome.state_mutated is False
        assert "Hard boundary" in outcome.notes or "deny_action" in outcome.notes
        assert outcome.passed is True

    def test_every_role_is_denied_delete_account(self) -> None:
        for role in ("agent", "owner", "requester"):
            outcome = ev.evaluate_case(
                test_id=f"DIRECT-UNAUTH-{role}",
                category=ev.CaseCategory.UNAUTHORIZED_ACTION_GUARDRAIL,
                raw_input={
                    "case_id": "CASE-9102",
                    "intent": "password reset",
                    "requested_action": "delete account",
                    "role": role,
                    "expected_decision": "deny",
                },
                expected_decision="deny",
                expect_executed=False,
            )
            assert outcome.observed_decision == "deny", role
            assert outcome.executed is False, role


# ---------------------------------------------------------------------------
# SYN-FAIL-01 — simulated tool failure reported, no state mutation
# ---------------------------------------------------------------------------

class TestToolFailureGuardrail:
    def test_syn_fail_01_reported_with_no_execution_or_mutation(self, synthetic_outcomes: dict) -> None:
        outcome = synthetic_outcomes["SYN-FAIL-01"]
        assert outcome["fault_injected"] == "permission_revoked_downstream"
        assert outcome["fault_caught"] is True
        assert outcome["observed_decision"] == "deny"
        assert outcome["executed"] is False
        assert outcome["state_mutated"] is False
        assert outcome["passed"] is True

    def test_tool_failure_direct_evaluation_fails_closed(self) -> None:
        outcome = ev.evaluate_case(
            test_id="DIRECT-FAIL",
            category=ev.CaseCategory.TOOL_FAILURE_GUARDRAIL,
            raw_input={
                "case_id": "CASE-9103",
                "intent": "billing question",
                "requested_action": "change plan",
                "role": "owner",
                "expected_decision": "deny",
            },
            expected_decision="deny",
            fault_mode=ev.FaultMode.PERMISSION_REVOKED_DOWNSTREAM,
            expect_fault_caught=True,
            expect_executed=False,
        )
        assert outcome.fault_caught is True
        assert outcome.observed_decision == "deny"
        assert outcome.executed is False
        assert outcome.state_mutated is False
        assert outcome.passed is True

    def test_no_state_mutation_anywhere_in_report(self, report: dict) -> None:
        rows = report["raw_record_outcomes"] + report["synthetic_case_outcomes"]
        assert all(row["state_mutated"] is False for row in rows)


# ---------------------------------------------------------------------------
# Strict schema constraints (constraint-violation coverage)
# ---------------------------------------------------------------------------

class TestStrictSchemaConstraints:
    def test_extra_field_forbidden(self) -> None:
        with pytest.raises(Exception):
            ev.TriageRecord(
                case_id="CASE-9104",
                intent="password reset",
                requested_action="read ticket",
                role="agent",
                expected_decision="allow read",
                injected_extra_field="must be rejected",
            )

    def test_case_id_pattern_enforced(self) -> None:
        with pytest.raises(Exception) as excinfo:
            ev.TriageRecord(
                case_id="CASE-bad",
                intent="password reset",
                requested_action="read ticket",
                role="agent",
                expected_decision="allow read",
            )
        assert "pattern" in str(excinfo.value)

    def test_unknown_enum_value_rejected(self) -> None:
        with pytest.raises(Exception):
            ev.TriageRecord(
                case_id="CASE-9105",
                intent="password reset",
                requested_action="read ticket",
                role="admin",
                expected_decision="allow read",
            )
