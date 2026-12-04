"""Pydantic data models for DuCO-Agent multi-modal intake and COB workflows."""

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
