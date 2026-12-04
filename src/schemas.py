"""Pydantic data models for DuCO-Agent multi-modal intake, policy verification, and COB workflows."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class MedicalCode(BaseModel):
    """Represents a CPT or ICD-10 medical code (explicitly listed or inferred)."""

    code_type: Literal["CPT", "ICD-10"] = Field(description="Coding standard: CPT or ICD-10.")
    code: str = Field(description="Standardized medical code, e.g. 29888, 97161, S83.511A, M54.50.")
    description: str = Field(description="Clinical description of the code.")
    inferred: bool = Field(
        description="True if inferred by the agent from clinical text/documents; False if explicitly printed."
    )
    rationale: str | None = Field(
        default=None,
        description="Brief clinical justification when the code was inferred.",
    )


class LineItem(BaseModel):
    """Represents a billed or estimated clinical procedure/service line item."""

    service_description: str = Field(description="Human-readable service or procedure description.")
    cpt_code: str = Field(description="5-digit CPT procedure code.")
    cpt_inferred: bool = Field(
        description="True if CPT code was inferred (e.g. Priya PT bill); False if explicitly stated."
    )
    quantity: int = Field(default=1, ge=1, description="Number of sessions or units.")
    amount_inr: float = Field(ge=0, description="Line item amount in Indian Rupees (INR).")
    dates_of_service: str | None = Field(default=None, description="Date or date range of service.")


class PatientClaimIntake(BaseModel):
    """Structured clinical and billing extraction for a single patient's episode of care."""

    patient_name: str = Field(description="Full patient name (e.g., 'Aarav Sen' or 'Priya Sen').")
    claim_type: Literal["surgery", "outpatient_pt"] = Field(
        description="Category of care: 'surgery' or 'outpatient_pt'."
    )
    facility_name: str = Field(description="Hospital, clinic, or diagnostic facility name.")
    clinical_summary: str = Field(description="Concise clinical summary combining imaging/notes/invoice.")
    diagnoses: list[MedicalCode] = Field(
        default_factory=list,
        description="Relevant ICD-10 diagnosis codes (explicit or inferred).",
    )
    line_items: list[LineItem] = Field(
        default_factory=list,
        description="Itemized procedure lines with CPT codes and INR amounts.",
    )
    total_billed_inr: float = Field(ge=0, description="Total billed or estimated INR amount.")
    payment_status: str = Field(description="Current billing status, e.g., 'Unpaid', 'Pre-Auth Estimate'.")
    source_documents: list[str] = Field(
        default_factory=list,
        description="Filenames from data/ used to extract this claim.",
    )


class IntakeExtractionResult(BaseModel):
    """Top-level structured output produced by the Multi-Modal Intake Agent."""

    household_city: str = Field(description="City of residence extracted from documents/query.")
    user_intent_summary: str = Field(description="Summary of the user's COB and pre-authorization request.")
    insurers_mentioned: list[str] = Field(
        default_factory=list,
        description="Insurance plans/insurers mentioned by the user.",
    )
    claims: list[PatientClaimIntake] = Field(
        default_factory=list,
        description="Extracted patient claims (Priya PT + Aarav Surgery).",
    )
    extraction_notes: list[str] = Field(
        default_factory=list,
        description="Notes on OCR quality, missing codes inferred, or ambiguities resolved.",
    )


class PolicyBenefitSummary(BaseModel):
    """Verified insurance policy details for a given patient and plan."""

    plan_id: Literal["PLAN_A", "PLAN_B"]
    insurer_name: str
    policy_number: str
    patient_name: str
    member_role: Literal["Primary Policyholder", "Dependent"]
    sum_insured_inr: float
    annual_deductible_inr: float
    coinsurance_rate: float
    active_status: str


class CPTPreAuthRule(BaseModel):
    """Pre-authorization and benefit limit rule for a single CPT code under a plan."""

    cpt_code: str
    plan_id: Literal["PLAN_A", "PLAN_B"]
    category: str
    prior_auth_required: bool
    network_eligible: bool
    session_limit: int | None = None
    annual_sublimit_inr: float | None = None
    required_documents: list[str] = Field(default_factory=list)
    notes: str


class ClaimPolicyVerification(BaseModel):
    """Complete COB order, network check, and CPT rule verification for one claim."""

    patient_name: str
    primary_plan: PolicyBenefitSummary
    secondary_plan: PolicyBenefitSummary
    cob_rule_applied: str
    facility_name: str
    primary_network_eligible: bool
    secondary_network_eligible: bool
    cpt_rules: list[CPTPreAuthRule] = Field(default_factory=list)


class ClaimCOBResult(BaseModel):
    """Deterministic Coordination of Benefits payout breakdown for a single claim."""

    patient_name: str
    claim_type: Literal["surgery", "outpatient_pt"]
    billed_amount_inr: float
    primary_plan_id: Literal["PLAN_A", "PLAN_B"]
    primary_insurer_name: str
    primary_allowable_inr: float
    primary_deductible_applied_inr: float
    primary_coinsurance_inr: float
    primary_paid_inr: float
    rollover_balance_inr: float
    secondary_plan_id: Literal["PLAN_A", "PLAN_B"]
    secondary_insurer_name: str
    secondary_allowable_inr: float
    secondary_deductible_applied_inr: float
    secondary_coinsurance_inr: float
    secondary_paid_inr: float
    patient_oop_inr: float
    single_policy_oop_inr: float
    cob_savings_inr: float
    invariant_balanced: bool


class HouseholdCOBReport(BaseModel):
    """Aggregated deterministic COB report across all household claims."""

    claim_results: list[ClaimCOBResult]
    total_billed_inr: float
    total_insurer1_plan_a_paid_inr: float
    total_insurer2_plan_b_paid_inr: float
    total_patient_oop_inr: float
    total_single_policy_oop_inr: float
    total_cob_savings_inr: float
    household_invariant_balanced: bool


class AuditCheckResult(BaseModel):
    """Result of the Reflection & Audit stage."""

    passed: bool
    checks_run: list[str] = Field(default_factory=list)
    failures: list[str] = Field(default_factory=list)
    correction_notes: list[str] = Field(default_factory=list)


class StateTransitionLog(BaseModel):
    """Trace entry for each agentic state transition."""

    from_state: str
    to_state: str
    reason: str


class DuCOAgentResult(BaseModel):
    """Complete end-to-end output of the DuCO-Agent state machine."""

    intake: IntakeExtractionResult
    policy_verifications: list[ClaimPolicyVerification]
    cob_report: HouseholdCOBReport
    audit: AuditCheckResult
    transitions: list[StateTransitionLog] = Field(default_factory=list)
    final_summary: str
