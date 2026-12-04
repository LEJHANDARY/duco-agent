"""Pure deterministic Python math tools for Coordination of Benefits (COB).

All monetary arithmetic runs in deterministic Python — never delegated to an LLM.
"""

from __future__ import annotations

from typing import Any

from src.insurance_apis import POLICIES, _normalize_patient, _normalize_plan_id, determine_cob_order


def calculate_claim_cob(
    patient_name: str,
    claim_type: str,
    billed_amount_inr: float,
    primary_plan_id: str | None = None,
    secondary_plan_id: str | None = None,
    primary_deductible_already_met_inr: float = 0.0,
    secondary_deductible_already_met_inr: float = 0.0,
) -> dict[str, Any]:
    """Deterministically compute Primary payout, Secondary COB payout, and Patient OOP in INR.

    Args:
        patient_name: Patient full name ('Aarav Sen' or 'Priya Sen').
        claim_type: 'surgery' or 'outpatient_pt'.
        billed_amount_inr: Total billed or estimated charge in INR.
        primary_plan_id: Optional override ('PLAN_A' or 'PLAN_B'); defaults to Subscriber-First COB.
        secondary_plan_id: Optional override ('PLAN_A' or 'PLAN_B'); defaults to Subscriber-First COB.
        primary_deductible_already_met_inr: Prior deductible already satisfied on primary plan.
        secondary_deductible_already_met_inr: Prior deductible already satisfied on secondary plan.
    """
    patient = _normalize_patient(patient_name)
    if billed_amount_inr < 0:
        raise ValueError("billed_amount_inr must be non-negative.")

    cob_order = determine_cob_order(patient)
    prim_id = _normalize_plan_id(primary_plan_id) if primary_plan_id else cob_order["primary_plan_id"]
    sec_id = _normalize_plan_id(secondary_plan_id) if secondary_plan_id else cob_order["secondary_plan_id"]

    prim = POLICIES[prim_id]
    sec = POLICIES[sec_id]

    billed = round(float(billed_amount_inr), 2)

    # --- Primary Insurer Calculation ---
    primary_allowable = round(min(billed, float(prim["sum_insured_inr"])), 2)
    primary_ded_remaining = max(0.0, float(prim["annual_deductible_inr"]) - primary_deductible_already_met_inr)
    primary_deductible_applied = round(min(primary_allowable, primary_ded_remaining), 2)
    primary_after_ded = round(primary_allowable - primary_deductible_applied, 2)
    primary_coinsurance = round(primary_after_ded * float(prim["coinsurance_rate"]), 2)
    primary_paid = round(primary_after_ded - primary_coinsurance, 2)

    # --- Rollover to Secondary Insurer ---
    rollover_balance = round(billed - primary_paid, 2)
    secondary_allowable = round(min(rollover_balance, float(sec["sum_insured_inr"])), 2)
    sec_ded_remaining = max(0.0, float(sec["annual_deductible_inr"]) - secondary_deductible_already_met_inr)
    secondary_deductible_applied = round(min(secondary_allowable, sec_ded_remaining), 2)
    sec_after_ded = round(secondary_allowable - secondary_deductible_applied, 2)
    secondary_coinsurance = round(sec_after_ded * float(sec["coinsurance_rate"]), 2)
    secondary_paid = round(sec_after_ded - secondary_coinsurance, 2)

    # --- Final Patient Out-of-Pocket & Savings ---
    patient_oop = round(billed - primary_paid - secondary_paid, 2)
    single_policy_oop = round(billed - primary_paid, 2)
    cob_savings = round(single_policy_oop - patient_oop, 2)
    invariant_balanced = abs((primary_paid + secondary_paid + patient_oop) - billed) < 0.01

    return {
        "patient_name": patient,
        "claim_type": claim_type,
        "billed_amount_inr": billed,
        "primary_plan_id": prim_id,
        "primary_insurer_name": prim["insurer_name"],
        "primary_allowable_inr": primary_allowable,
        "primary_deductible_applied_inr": primary_deductible_applied,
        "primary_coinsurance_inr": primary_coinsurance,
        "primary_paid_inr": primary_paid,
        "rollover_balance_inr": rollover_balance,
        "secondary_plan_id": sec_id,
        "secondary_insurer_name": sec["insurer_name"],
        "secondary_allowable_inr": secondary_allowable,
        "secondary_deductible_applied_inr": secondary_deductible_applied,
        "secondary_coinsurance_inr": secondary_coinsurance,
        "secondary_paid_inr": secondary_paid,
        "patient_oop_inr": patient_oop,
        "single_policy_oop_inr": single_policy_oop,
        "cob_savings_inr": cob_savings,
        "invariant_balanced": invariant_balanced,
    }


def calculate_household_summary(claim_results: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate deterministic insurer payouts, patient OOP, and COB savings across all claims."""
    total_billed = round(sum(float(c["billed_amount_inr"]) for c in claim_results), 2)
    total_plan_a = 0.0
    total_plan_b = 0.0
    total_oop = round(sum(float(c["patient_oop_inr"]) for c in claim_results), 2)
    total_single_oop = round(sum(float(c["single_policy_oop_inr"]) for c in claim_results), 2)
    total_savings = round(sum(float(c["cob_savings_inr"]) for c in claim_results), 2)

    for c in claim_results:
        if c["primary_plan_id"] == "PLAN_A":
            total_plan_a += float(c["primary_paid_inr"])
        elif c["primary_plan_id"] == "PLAN_B":
            total_plan_b += float(c["primary_paid_inr"])

        if c["secondary_plan_id"] == "PLAN_A":
            total_plan_a += float(c["secondary_paid_inr"])
        elif c["secondary_plan_id"] == "PLAN_B":
            total_plan_b += float(c["secondary_paid_inr"])

    total_plan_a = round(total_plan_a, 2)
    total_plan_b = round(total_plan_b, 2)
    household_balanced = (
        all(bool(c.get("invariant_balanced")) for c in claim_results)
        and abs((total_plan_a + total_plan_b + total_oop) - total_billed) < 0.01
    )

    return {
        "claim_results": claim_results,
        "total_billed_inr": total_billed,
        "total_insurer1_plan_a_paid_inr": total_plan_a,
        "total_insurer2_plan_b_paid_inr": total_plan_b,
        "total_patient_oop_inr": total_oop,
        "total_single_policy_oop_inr": total_single_oop,
        "total_cob_savings_inr": total_savings,
        "household_invariant_balanced": household_balanced,
    }
