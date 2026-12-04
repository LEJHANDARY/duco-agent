"""Stateful Agentic State Machine for DuCO-Agent Coordination of Benefits (COB).

State flow:
    INTAKE -> VERIFY_POLICIES -> COMPUTE_COB -> REFLECT_AND_AUDIT -> COMPLETE
                                      ^                  |
                                      +--- (corrective re-run if audit fails)
"""

from __future__ import annotations

import json
import os
import time
from enum import Enum
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from src.cob_calculator import calculate_claim_cob, calculate_household_summary
from src.intake_agent import DEFAULT_MODEL, run_intake_agent
from src.insurance_apis import (
    check_network_eligibility,
    determine_cob_order,
    lookup_cpt_preauth_rules,
    verify_policy_benefits,
)
from src.schemas import (
    AuditCheckResult,
    ClaimCOBResult,
    ClaimPolicyVerification,
    CPTPreAuthRule,
    DuCOAgentResult,
    HouseholdCOBReport,
    IntakeExtractionResult,
    PolicyBenefitSummary,
    StateTransitionLog,
)


class AgentState(str, Enum):
    START = "START"
    INTAKE = "INTAKE"
    VERIFY_POLICIES = "VERIFY_POLICIES"
    COMPUTE_COB = "COMPUTE_COB"
    REFLECT_AND_AUDIT = "REFLECT_AND_AUDIT"
    COMPLETE = "COMPLETE"


def _generate_with_retry(
    client: genai.Client,
    model: str,
    contents: list[Any],
    config: types.GenerateContentConfig,
    max_attempts: int = 4,
) -> types.GenerateContentResponse:
    last_error: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        except errors.APIError as exc:
            last_error = exc
            if exc.code in (429, 500, 503) and attempt < max_attempts:
                wait_s = 2**attempt
                print(
                    f"[DuCOAgent] Transient Gemini API {exc.code} on {model}; "
                    f"retrying in {wait_s}s (attempt {attempt}/{max_attempts})..."
                )
                time.sleep(wait_s)
                continue
            raise
    raise RuntimeError(f"Gemini request failed after {max_attempts} attempts: {last_error}")


class DuCOAgent:
    """Orchestrates multimodal intake, policy API verification, COB math, and reflection audit."""

    def __init__(self, model: str = DEFAULT_MODEL) -> None:
        load_dotenv()
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set in environment or .env file.")
        self.model = model
        self.client = genai.Client(api_key=api_key)
        self.state = AgentState.START
        self.transitions: list[StateTransitionLog] = []

    def _transition(self, to_state: AgentState, reason: str) -> None:
        log = StateTransitionLog(from_state=self.state.value, to_state=to_state.value, reason=reason)
        self.transitions.append(log)
        print(f"\n[STATE] {self.state.value} -> {to_state.value} | {reason}")
        self.state = to_state

    def _run_tool_loop(
        self,
        system_instruction: str,
        initial_prompt: str,
        tools: list[Callable[..., Any]],
        max_turns: int = 10,
    ) -> tuple[str, list[tuple[str, dict[str, Any], dict[str, Any]]]]:
        """Execute a Gemini function-calling turn loop and return final text + tool trace."""
        tool_map: dict[str, Callable[..., Any]] = {fn.__name__: fn for fn in tools}
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=tools,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            temperature=0.0,
        )

        contents: list[Any] = [types.Content(role="user", parts=[types.Part.from_text(text=initial_prompt)])]
        tool_trace: list[tuple[str, dict[str, Any], dict[str, Any]]] = []

        for _ in range(max_turns):
            response = _generate_with_retry(self.client, self.model, contents, config)
            candidate = response.candidates[0]
            contents.append(candidate.content)

            function_calls = response.function_calls or []
            if not function_calls:
                return (response.text or "").strip(), tool_trace

            response_parts: list[types.Part] = []
            for fc in function_calls:
                fn_name = fc.name
                fn_args = dict(fc.args or {})
                print(f"  [TOOL CALL] {fn_name}({json.dumps(fn_args, ensure_ascii=False)})")
                if fn_name not in tool_map:
                    result = {"error": f"Unknown tool '{fn_name}'"}
                else:
                    try:
                        result = tool_map[fn_name](**fn_args)
                    except Exception as exc:  # noqa: BLE001
                        result = {"error": str(exc)}
                print(f"  [TOOL RESULT] {fn_name} -> {json.dumps(result, ensure_ascii=False)}")
                tool_trace.append((fn_name, fn_args, result))
                response_parts.append(
                    types.Part.from_function_response(
                        name=fn_name,
                        response={"result": result},
                    )
                )

            contents.append(types.Content(role="user", parts=response_parts))

        raise RuntimeError(f"Tool loop exceeded max_turns={max_turns} in state {self.state.value}.")

    def _run_verify_policies(
        self,
        intake: IntakeExtractionResult,
        feedback: str | None = None,
    ) -> list[ClaimPolicyVerification]:
        """Run VERIFY_POLICIES using Gemini function calling over mock insurance APIs."""
        system_instruction = (
            "You are DuCO-Agent's Insurance Policy & Pre-Auth Verification Specialist.\n"
            "For EVERY patient claim in the intake JSON, you MUST call:\n"
            "1. `determine_cob_order(patient_name)`\n"
            "2. `verify_policy_benefits(patient_name, plan_id)` for BOTH 'PLAN_A' and 'PLAN_B'\n"
            "3. `check_network_eligibility(facility_name, plan_id)` for both Primary and Secondary plans\n"
            "4. `lookup_cpt_preauth_rules(cpt_codes, plan_id, requested_pt_sessions, requested_pt_amount_inr)` "
            "for Primary and Secondary plans.\n"
            "Do not guess policy rules; always call the tools first, then summarize briefly."
        )
        prompt = f"Extracted Patient Claims:\n{intake.model_dump_json(indent=2)}"
        if feedback:
            prompt += f"\n\nAUDIT FEEDBACK TO CORRECT:\n{feedback}"

        tools = [
            determine_cob_order,
            verify_policy_benefits,
            check_network_eligibility,
            lookup_cpt_preauth_rules,
        ]
        _, trace = self._run_tool_loop(system_instruction, prompt, tools, max_turns=12)

        verifications: list[ClaimPolicyVerification] = []
        for claim in intake.claims:
            cob_info = determine_cob_order(claim.patient_name)
            prim_id = cob_info["primary_plan_id"]
            sec_id = cob_info["secondary_plan_id"]

            # Prefer values captured from Gemini's actual tool calls when present
            prim_benefit_dict = next(
                (
                    res
                    for name, _, res in reversed(trace)
                    if name == "verify_policy_benefits"
                    and res.get("patient_name") == claim.patient_name
                    and res.get("plan_id") == prim_id
                ),
                verify_policy_benefits(claim.patient_name, prim_id),
            )
            sec_benefit_dict = next(
                (
                    res
                    for name, _, res in reversed(trace)
                    if name == "verify_policy_benefits"
                    and res.get("patient_name") == claim.patient_name
                    and res.get("plan_id") == sec_id
                ),
                verify_policy_benefits(claim.patient_name, sec_id),
            )
            prim_net_dict = next(
                (
                    res
                    for name, _, res in reversed(trace)
                    if name == "check_network_eligibility"
                    and res.get("plan_id") == prim_id
                    and claim.facility_name.lower() in res.get("facility_name", "").lower()
                ),
                check_network_eligibility(claim.facility_name, prim_id),
            )
            sec_net_dict = next(
                (
                    res
                    for name, _, res in reversed(trace)
                    if name == "check_network_eligibility"
                    and res.get("plan_id") == sec_id
                    and claim.facility_name.lower() in res.get("facility_name", "").lower()
                ),
                check_network_eligibility(claim.facility_name, sec_id),
            )

            cpt_codes = [item.cpt_code for item in claim.line_items]
            total_pt_sessions = sum(item.quantity for item in claim.line_items) if claim.claim_type == "outpatient_pt" else 0
            rules_prim = lookup_cpt_preauth_rules(
                cpt_codes,
                prim_id,
                requested_pt_sessions=total_pt_sessions,
                requested_pt_amount_inr=claim.total_billed_inr,
            )
            rules_sec = lookup_cpt_preauth_rules(
                cpt_codes,
                sec_id,
                requested_pt_sessions=total_pt_sessions,
                requested_pt_amount_inr=claim.total_billed_inr,
            )

            cpt_rule_models = [CPTPreAuthRule(**r) for r in rules_prim["rules"] + rules_sec["rules"]]
            verifications.append(
                ClaimPolicyVerification(
                    patient_name=claim.patient_name,
                    primary_plan=PolicyBenefitSummary(**prim_benefit_dict),
                    secondary_plan=PolicyBenefitSummary(**sec_benefit_dict),
                    cob_rule_applied=cob_info["cob_rule_applied"],
                    facility_name=claim.facility_name,
                    primary_network_eligible=bool(prim_net_dict["network_eligible"]),
                    secondary_network_eligible=bool(sec_net_dict["network_eligible"]),
                    cpt_rules=cpt_rule_models,
                )
            )
        return verifications

    def _run_compute_cob(
        self,
        intake: IntakeExtractionResult,
        verifications: list[ClaimPolicyVerification],
        feedback: str | None = None,
    ) -> HouseholdCOBReport:
        """Run COMPUTE_COB using Gemini function calling over deterministic math tools."""
        system_instruction = (
            "You are DuCO-Agent's Coordination of Benefits (COB) Calculation Orchestrator.\n"
            "You MUST NEVER compute insurance payouts or out-of-pocket costs yourself.\n"
            "For EVERY patient claim, invoke `calculate_claim_cob` with the exact `patient_name`, "
            "`claim_type`, `billed_amount_inr`, `primary_plan_id`, and `secondary_plan_id` from the "
            "verified policy order. After receiving tool results, return a concise confirmation."
        )
        claims_payload = [
            {
                "patient_name": c.patient_name,
                "claim_type": c.claim_type,
                "billed_amount_inr": c.total_billed_inr,
                "primary_plan_id": next(v.primary_plan.plan_id for v in verifications if v.patient_name == c.patient_name),
                "secondary_plan_id": next(
                    v.secondary_plan.plan_id for v in verifications if v.patient_name == c.patient_name
                ),
            }
            for c in intake.claims
        ]
        prompt = f"Compute deterministic COB payouts for these verified claims:\n{json.dumps(claims_payload, indent=2)}"
        if feedback:
            prompt += f"\n\nCORRECTIVE AUDIT FEEDBACK (RE-RUN TOOLS ACCURATELY):\n{feedback}"

        _, trace = self._run_tool_loop(system_instruction, prompt, [calculate_claim_cob], max_turns=8)

        # Extract the latest deterministic result per patient from the tool trace
        latest_by_patient: dict[str, dict[str, Any]] = {}
        for fn_name, _, res in trace:
            if fn_name == "calculate_claim_cob" and "patient_name" in res and "error" not in res:
                latest_by_patient[res["patient_name"]] = res

        claim_dicts: list[dict[str, Any]] = [
            latest_by_patient[c.patient_name]
            for c in intake.claims
            if c.patient_name in latest_by_patient
        ]
        summary_dict = calculate_household_summary(claim_dicts)
        return HouseholdCOBReport(
            claim_results=[ClaimCOBResult(**c) for c in summary_dict["claim_results"]],
            total_billed_inr=summary_dict["total_billed_inr"],
            total_insurer1_plan_a_paid_inr=summary_dict["total_insurer1_plan_a_paid_inr"],
            total_insurer2_plan_b_paid_inr=summary_dict["total_insurer2_plan_b_paid_inr"],
            total_patient_oop_inr=summary_dict["total_patient_oop_inr"],
            total_single_policy_oop_inr=summary_dict["total_single_policy_oop_inr"],
            total_cob_savings_inr=summary_dict["total_cob_savings_inr"],
            household_invariant_balanced=summary_dict["household_invariant_balanced"],
        )

    def _run_reflect_and_audit(
        self,
        intake: IntakeExtractionResult,
        verifications: list[ClaimPolicyVerification],
        cob_report: HouseholdCOBReport,
        inject_test_failure: bool = False,
    ) -> AuditCheckResult:
        """Validate mathematical invariants, COB order, and surgical pre-auth flags."""
        check_statuses: list[tuple[str, bool]] = []
        failures: list[str] = []
        correction_notes: list[str] = []

        if inject_test_failure:
            failures.append(
                "Simulated audit mismatch: verify all claim payouts and surgical pre-auth flags via corrective re-run."
            )

        # 1. Completeness & billed amount alignment
        c1_failures: list[str] = []
        computed_by_patient = {c.patient_name: c for c in cob_report.claim_results}
        for claim in intake.claims:
            if claim.patient_name not in computed_by_patient:
                c1_failures.append(f"Missing COB calculation for {claim.patient_name}.")
            else:
                calc = computed_by_patient[claim.patient_name]
                if abs(calc.billed_amount_inr - claim.total_billed_inr) >= 0.01:
                    c1_failures.append(
                        f"Billed amount mismatch for {claim.patient_name}: "
                        f"intake={claim.total_billed_inr}, calc={calc.billed_amount_inr}."
                    )
        check_statuses.append(("Claim completeness & billed amount alignment", not c1_failures))
        failures.extend(c1_failures)

        # 2. Mathematical Invariants: primary_paid + secondary_paid + patient_oop == billed_amount
        c2_failures: list[str] = []
        for calc in cob_report.claim_results:
            lhs = round(calc.primary_paid_inr + calc.secondary_paid_inr + calc.patient_oop_inr, 2)
            if abs(lhs - calc.billed_amount_inr) >= 0.01 or not calc.invariant_balanced:
                c2_failures.append(
                    f"Invariant violated for {calc.patient_name}: "
                    f"{calc.primary_paid_inr} + {calc.secondary_paid_inr} + {calc.patient_oop_inr} != {calc.billed_amount_inr}."
                )
        if not cob_report.household_invariant_balanced:
            c2_failures.append("Household-level mathematical invariant failed.")
        check_statuses.append(
            ("Per-claim & household COB mathematical invariant (primary + secondary + OOP == billed)", not c2_failures)
        )
        failures.extend(c2_failures)

        # 3. Subscriber-First COB Order
        c3_failures: list[str] = []
        for calc in cob_report.claim_results:
            if calc.patient_name == "Aarav Sen" and (
                calc.primary_plan_id != "PLAN_B" or calc.secondary_plan_id != "PLAN_A"
            ):
                c3_failures.append("Aarav Sen must have Plan B (Insurer2) as Primary and Plan A (Insurer1) as Secondary.")
            if calc.patient_name == "Priya Sen" and (
                calc.primary_plan_id != "PLAN_A" or calc.secondary_plan_id != "PLAN_B"
            ):
                c3_failures.append("Priya Sen must have Plan A (Insurer1) as Primary and Plan B (Insurer2) as Secondary.")
        check_statuses.append(("Subscriber-First COB primary/secondary order verification", not c3_failures))
        failures.extend(c3_failures)

        # 4. Mandatory Pre-Auth Flags on all surgical CPTs
        c4_failures: list[str] = []
        for claim in intake.claims:
            if claim.claim_type == "surgery":
                verification = next((v for v in verifications if v.patient_name == claim.patient_name), None)
                if verification is None:
                    c4_failures.append(f"Missing policy verification for surgical patient {claim.patient_name}.")
                    continue
                for item in claim.line_items:
                    matching_rules = [r for r in verification.cpt_rules if r.cpt_code == item.cpt_code]
                    if not matching_rules or not all(r.prior_auth_required for r in matching_rules):
                        c4_failures.append(
                            f"Surgical CPT {item.cpt_code} for {claim.patient_name} is missing prior_auth_required=True."
                        )
        check_statuses.append(("Mandatory Prior-Authorization flags on surgical CPT codes (29888, 29881)", not c4_failures))
        failures.extend(c4_failures)

        # 5. Missing medical code inference check
        c5_failures: list[str] = []
        priya_claim = next((c for c in intake.claims if "priya" in c.patient_name.lower()), None)
        if priya_claim:
            priya_cpts = {li.cpt_code for li in priya_claim.line_items}
            priya_icds = {d.code for d in priya_claim.diagnoses}
            if not {"97161", "97110"}.issubset(priya_cpts):
                c5_failures.append(f"Priya PT claim missing inferred CPTs 97161/97110 (found {priya_cpts}).")
            if "M54.50" not in priya_icds:
                c5_failures.append(f"Priya PT claim missing inferred ICD-10 M54.50 (found {priya_icds}).")
        check_statuses.append(("Missing CPT/ICD-10 code inference verification", not c5_failures))
        failures.extend(c5_failures)

        checks_run = [name for name, _ in check_statuses]
        passed = len(failures) == 0
        if not passed:
            correction_notes.append(
                "Audit failed; re-routing to COMPUTE_COB to re-run deterministic COB calculations."
            )
        else:
            correction_notes.append("All invariants, Subscriber-First COB rules, and surgical pre-auth flags verified.")

        for idx, (chk, ok) in enumerate(check_statuses, start=1):
            print(f"  [AUDIT {idx}/{len(check_statuses)}] {chk} -> {'PASS' if ok else 'FAIL'}", flush=True)
        if failures:
            for f in failures:
                print(f"  [AUDIT FAILURE] {f}", flush=True)

        return AuditCheckResult(
            passed=passed,
            checks_run=checks_run,
            failures=failures,
            correction_notes=correction_notes,
        )

    def run(
        self,
        data_dir: Path | str = "data",
        intake_override: IntakeExtractionResult | None = None,
        max_audit_retries: int = 2,
        simulate_audit_failure_once: bool = False,
    ) -> DuCOAgentResult:
        """Execute the full DuCO-Agent state machine end-to-end."""
        self.state = AgentState.START
        self.transitions = []

        # 1. INTAKE
        self._transition(AgentState.INTAKE, "Ingesting multimodal patient documents and user query.")
        intake = intake_override or run_intake_agent(data_dir=data_dir, model=self.model)
        print(
            f"  [INTAKE] Extracted {len(intake.claims)} claims: "
            + ", ".join(f"{c.patient_name} (INR {c.total_billed_inr:,.0f})" for c in intake.claims)
        )

        # 2. VERIFY_POLICIES
        self._transition(
            AgentState.VERIFY_POLICIES,
            "Verifying Plan A & Plan B benefits, Subscriber-First COB order, network status, and CPT pre-auth rules.",
        )
        verifications = self._run_verify_policies(intake)

        # 3. COMPUTE_COB -> 4. REFLECT_AND_AUDIT (with corrective loop)
        self._transition(
            AgentState.COMPUTE_COB,
            "Invoking deterministic Python COB math tools via Gemini function calling.",
        )
        feedback: str | None = None
        cob_report: HouseholdCOBReport | None = None
        audit_result: AuditCheckResult | None = None

        for attempt in range(max_audit_retries + 1):
            cob_report = self._run_compute_cob(intake, verifications, feedback=feedback)
            self._transition(
                AgentState.REFLECT_AND_AUDIT,
                f"Auditing COB mathematical invariants and surgical pre-auth flags (pass {attempt + 1}).",
            )
            inject_fail = simulate_audit_failure_once and attempt == 0
            audit_result = self._run_reflect_and_audit(
                intake,
                verifications,
                cob_report,
                inject_test_failure=inject_fail,
            )
            if audit_result.passed:
                break
            if attempt >= max_audit_retries:
                raise RuntimeError(f"Audit failed after {max_audit_retries} corrective retries: {audit_result.failures}")
            feedback = "; ".join(audit_result.failures)
            self._transition(
                AgentState.COMPUTE_COB,
                f"Audit failed ({len(audit_result.failures)} issue(s)); triggering corrective tool re-run.",
            )

        assert cob_report is not None and audit_result is not None

        # 5. COMPLETE
        self._transition(
            AgentState.COMPLETE,
            "All mathematical invariants, COB rules, and prior-authorization checks passed.",
        )

        final_summary = (
            f"Household Billed: INR {cob_report.total_billed_inr:,.0f} | "
            f"Insurer2 (Plan B) Pays: INR {cob_report.total_insurer2_plan_b_paid_inr:,.0f} | "
            f"Insurer1 (Plan A) Pays: INR {cob_report.total_insurer1_plan_a_paid_inr:,.0f} | "
            f"Final Patient OOP: INR {cob_report.total_patient_oop_inr:,.0f} | "
            f"COB Savings vs Single Policy: INR {cob_report.total_cob_savings_inr:,.0f}"
        )
        print(f"\n[COMPLETE] {final_summary}")

        return DuCOAgentResult(
            intake=intake,
            policy_verifications=verifications,
            cob_report=cob_report,
            audit=audit_result,
            transitions=self.transitions,
            final_summary=final_summary,
        )


if __name__ == "__main__":
    agent = DuCOAgent()
    result = agent.run(data_dir="data")
    print("\n--- Deterministic Household COB Report ---")
    print(result.cob_report.model_dump_json(indent=2))
