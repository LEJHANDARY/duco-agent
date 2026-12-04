"""End-to-end CLI entrypoint for DuCO-Agent."""

from __future__ import annotations

from pathlib import Path

from src.agent import DuCOAgent
from src.output_generator import _inr, generate_all_outputs


def print_terminal_summary(result, artifacts: dict[str, str]) -> None:
    """Print a clean, readable summary of COB decisions, math, audit, and deliverables."""
    cob = result.cob_report
    print("\n" + "=" * 76)
    print("  DUCO-AGENT: COORDINATION OF BENEFITS (COB) FINAL REPORT")
    print("=" * 76)
    print(f"Household: Aarav Sen & Priya Sen ({result.intake.household_city})")
    print(f"Audit Status: {'PASSED' if result.audit.passed else 'FAILED'} ({len(result.audit.checks_run)} checks)")

    print("\n[1] EXTRACTED CLINICAL CLAIMS & INFERRED CODES")
    for claim in result.intake.claims:
        icds = ", ".join(
            f"{d.code}{'*' if d.inferred else ''}" for d in claim.diagnoses
        )
        cpts = ", ".join(
            f"{li.cpt_code}{'*' if li.cpt_inferred else ''}" for li in claim.line_items
        )
        print(
            f"  - {claim.patient_name} ({claim.claim_type}) | {claim.facility_name}\n"
            f"    Billed: {_inr(claim.total_billed_inr)} | CPTs: [{cpts}] | ICD-10: [{icds}]"
        )
    print("  (* = inferred by Multimodal Intake Agent)")

    print("\n[2] DETERMINISTIC COB PAYOUT BREAKDOWN")
    for c in cob.claim_results:
        print(
            f"  - {c.patient_name} ({c.claim_type}): Billed {_inr(c.billed_amount_inr)}\n"
            f"      Primary  [{c.primary_plan_id}]: Paid {_inr(c.primary_paid_inr)} "
            f"(Ded {_inr(c.primary_deductible_applied_inr)}, Coins {_inr(c.primary_coinsurance_inr)})"
            f" -> Rollover {_inr(c.rollover_balance_inr)}\n"
            f"      Secondary[{c.secondary_plan_id}]: Paid {_inr(c.secondary_paid_inr)} "
            f"(Ded {_inr(c.secondary_deductible_applied_inr)}, Coins {_inr(c.secondary_coinsurance_inr)})\n"
            f"      Patient OOP: {_inr(c.patient_oop_inr)} | Single-Policy OOP: {_inr(c.single_policy_oop_inr)} "
            f"| COB Savings: {_inr(c.cob_savings_inr)}"
        )

    print("\n[3] HOUSEHOLD TOTALS")
    print(f"  Total Billed Medical Costs : {_inr(cob.total_billed_inr)}")
    print(f"  Insurer2 (Plan B) Payout   : {_inr(cob.total_insurer2_plan_b_paid_inr)}")
    print(f"  Insurer1 (Plan A) Payout   : {_inr(cob.total_insurer1_plan_a_paid_inr)}")
    print(f"  Final Patient Out-of-Pocket: {_inr(cob.total_patient_oop_inr)}")
    print(f"  Total COB Savings          : {_inr(cob.total_cob_savings_inr)}")
    print(f"  Invariant Balanced         : {cob.household_invariant_balanced}")

    print("\n[4] GENERATED DELIVERABLES (outputs/)")
    for key, val in artifacts.items():
        print(f"  - {key}: {val}")
    print("=" * 76)


def main() -> None:
    data_dir = Path("data")
    if not (data_dir / "user_query.txt").exists():
        from scripts.generate_mocks import main as generate_mocks

        generate_mocks()

    agent = DuCOAgent()
    result = agent.run(data_dir=data_dir)
    artifacts = generate_all_outputs(result, output_dir="outputs")
    print_terminal_summary(result, artifacts)


if __name__ == "__main__":
    main()
