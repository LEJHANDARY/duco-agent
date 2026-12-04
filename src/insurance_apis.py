"""Mock corporate health insurance API tools for Plan A (Insurer1) and Plan B (Insurer2)."""

from __future__ import annotations

from typing import Any

POLICIES: dict[str, dict[str, Any]] = {
    "PLAN_A": {
        "plan_id": "PLAN_A",
        "insurer_name": "Insurer1 (Plan A - Corporate Group Mediclaim)",
        "policy_number": "POL-INS1-A-2026-88412",
        "primary_holder": "Priya Sen",
        "dependents": ["Aarav Sen"],
        "sum_insured_inr": 500000.0,
        "annual_deductible_inr": 15000.0,
        "coinsurance_rate": 0.10,
        "active_status": "ACTIVE",
        "network_facilities": {
            "western india orthopaedic & sports surgery hospital": True,
            "spine & motion physiotherapy clinic": True,
            "bombay advanced imaging & diagnostics centre": True,
        },
    },
    "PLAN_B": {
        "plan_id": "PLAN_B",
        "insurer_name": "Insurer2 (Plan B - Corporate Group Mediclaim)",
        "policy_number": "POL-INS2-B-2026-55903",
        "primary_holder": "Aarav Sen",
        "dependents": ["Priya Sen"],
        "sum_insured_inr": 600000.0,
        "annual_deductible_inr": 20000.0,
        "coinsurance_rate": 0.10,
        "active_status": "ACTIVE",
        "network_facilities": {
            "western india orthopaedic & sports surgery hospital": True,
            "spine & motion physiotherapy clinic": True,
            "bombay advanced imaging & diagnostics centre": True,
        },
    },
}

CPT_RULES_DB: dict[str, dict[str, Any]] = {
    "29888": {
        "category": "Inpatient / Daycare Orthopaedic Surgery",
        "description": "Arthroscopically aided ACL reconstruction",
        "prior_auth_required": True,
        "required_documents": [
            "Diagnostic Knee MRI Report confirming ACL tear",
            "Treating Orthopaedic Surgeon Cost Estimate & Clinical Notes",
            "Primary/Secondary COB Declaration Form",
        ],
        "notes": "Mandatory prior authorization >= 72 hours before admission.",
    },
    "29881": {
        "category": "Inpatient / Daycare Orthopaedic Surgery",
        "description": "Arthroscopy, knee, surgical; with meniscectomy",
        "prior_auth_required": True,
        "required_documents": [
            "Diagnostic Knee MRI Report confirming meniscal tear",
            "Treating Orthopaedic Surgeon Cost Estimate",
        ],
        "notes": "Mandatory prior authorization; bundled/coordinated with CPT 29888.",
    },
    "97161": {
        "category": "Outpatient Physical Therapy",
        "description": "Physical therapy evaluation: low complexity",
        "prior_auth_required": False,
        "plan_limits": {
            "PLAN_A": {"session_limit": 20, "annual_sublimit_inr": 50000.0},
            "PLAN_B": {"session_limit": 15, "annual_sublimit_inr": 40000.0},
        },
        "required_documents": [
            "Itemized Clinic Invoice with Dates of Service",
            "Treating Physiotherapist Assessment / Clinical Notes",
        ],
        "notes": "Covered under outpatient rehabilitation benefit; initial eval counts as 1 visit.",
    },
    "97110": {
        "category": "Outpatient Physical Therapy",
        "description": "Therapeutic procedure, 1 or more areas; therapeutic exercises",
        "prior_auth_required": False,
        "plan_limits": {
            "PLAN_A": {"session_limit": 20, "annual_sublimit_inr": 50000.0},
            "PLAN_B": {"session_limit": 15, "annual_sublimit_inr": 40000.0},
        },
        "required_documents": [
            "Itemized Clinic Invoice showing session count",
            "Medical Necessity / Chronic Back Pain Referral Note",
        ],
        "notes": "Covered up to plan outpatient PT visit and INR sublimits.",
    },
}


def _normalize_plan_id(plan_id: str) -> str:
    cleaned = plan_id.strip().upper().replace("-", "_").replace(" ", "_")
    if cleaned in ("PLAN_A", "A", "INSURER1", "INSURER_1", "PLAN_A_INSURER1"):
        return "PLAN_A"
    if cleaned in ("PLAN_B", "B", "INSURER2", "INSURER_2", "PLAN_B_INSURER2"):
        return "PLAN_B"
    raise ValueError(f"Unknown plan_id '{plan_id}'. Expected 'PLAN_A' or 'PLAN_B'.")


def _normalize_patient(patient_name: str) -> str:
    lower = patient_name.strip().lower()
    if "aarav" in lower:
        return "Aarav Sen"
    if "priya" in lower:
        return "Priya Sen"
    raise ValueError(f"Unknown patient '{patient_name}'. Expected 'Aarav Sen' or 'Priya Sen'.")


def determine_cob_order(patient_name: str) -> dict[str, Any]:
    """Determine Primary vs Secondary insurer using Subscriber-First COB rules.

    Under Subscriber-First COB rules, a patient's own employer policy (where they
    are the Primary Policyholder) always pays Primary, and their spouse's policy
    (where they are a Dependent) pays Secondary.
    """
    patient = _normalize_patient(patient_name)
    if patient == "Aarav Sen":
        return {
            "patient_name": patient,
            "primary_plan_id": "PLAN_B",
            "primary_insurer_name": POLICIES["PLAN_B"]["insurer_name"],
            "secondary_plan_id": "PLAN_A",
            "secondary_insurer_name": POLICIES["PLAN_A"]["insurer_name"],
            "cob_rule_applied": (
                "Subscriber-First COB Rule: Aarav Sen is Primary Policyholder on Insurer2 (Plan B) "
                "and Dependent on Insurer1 (Plan A), so Plan B pays Primary and Plan A pays Secondary."
            ),
        }
    return {
        "patient_name": patient,
        "primary_plan_id": "PLAN_A",
        "primary_insurer_name": POLICIES["PLAN_A"]["insurer_name"],
        "secondary_plan_id": "PLAN_B",
        "secondary_insurer_name": POLICIES["PLAN_B"]["insurer_name"],
        "cob_rule_applied": (
            "Subscriber-First COB Rule: Priya Sen is Primary Policyholder on Insurer1 (Plan A) "
            "and Dependent on Insurer2 (Plan B), so Plan A pays Primary and Plan B pays Secondary."
        ),
    }


def verify_policy_benefits(patient_name: str, plan_id: str) -> dict[str, Any]:
    """Verify active coverage, member role, Sum Insured, deductible, and coinsurance for a patient."""
    patient = _normalize_patient(patient_name)
    pid = _normalize_plan_id(plan_id)
    policy = POLICIES[pid]

    if policy["primary_holder"] == patient:
        role = "Primary Policyholder"
    elif patient in policy["dependents"]:
        role = "Dependent"
    else:
        raise ValueError(f"{patient} is not covered under {pid}.")

    return {
        "plan_id": pid,
        "insurer_name": policy["insurer_name"],
        "policy_number": policy["policy_number"],
        "patient_name": patient,
        "member_role": role,
        "sum_insured_inr": policy["sum_insured_inr"],
        "annual_deductible_inr": policy["annual_deductible_inr"],
        "coinsurance_rate": policy["coinsurance_rate"],
        "active_status": policy["active_status"],
    }


def check_network_eligibility(facility_name: str, plan_id: str) -> dict[str, Any]:
    """Check whether a hospital or clinic is in-network for cashless/reimbursement under a plan."""
    pid = _normalize_plan_id(plan_id)
    policy = POLICIES[pid]
    normalized_facility = facility_name.strip().lower()

    matched = False
    for known_name, is_in_network in policy["network_facilities"].items():
        if known_name in normalized_facility or normalized_facility in known_name:
            matched = is_in_network
            break
    if not matched and any(
        kw in normalized_facility for kw in ("orthopaedic", "sports surgery", "spine & motion", "physiotherapy")
    ):
        matched = True

    return {
        "plan_id": pid,
        "insurer_name": policy["insurer_name"],
        "facility_name": facility_name,
        "network_eligible": matched,
        "cashless_supported": matched and ("hospital" in normalized_facility or "orthopaedic" in normalized_facility),
        "notes": (
            "Verified Mumbai TPA network facility."
            if matched
            else "Out-of-network facility; reimbursement mode applies."
        ),
    }


def lookup_cpt_preauth_rules(
    cpt_codes: list[str],
    plan_id: str,
    requested_pt_sessions: int = 10,
    requested_pt_amount_inr: float = 30000.0,
) -> dict[str, Any]:
    """Look up mandatory prior-authorization flags and outpatient PT limits for CPT codes."""
    pid = _normalize_plan_id(plan_id)
    rules: list[dict[str, Any]] = []
    any_prior_auth = False

    for raw_code in cpt_codes:
        code = raw_code.strip().upper().replace("CPT", "").strip()
        entry = CPT_RULES_DB.get(code)
        if entry is None:
            rules.append(
                {
                    "cpt_code": code,
                    "plan_id": pid,
                    "category": "General Medical Service",
                    "prior_auth_required": False,
                    "network_eligible": True,
                    "session_limit": None,
                    "annual_sublimit_inr": None,
                    "required_documents": ["Itemized bill and clinical notes"],
                    "notes": "Standard review applies.",
                }
            )
            continue

        prior_auth = bool(entry["prior_auth_required"])
        if prior_auth:
            any_prior_auth = True

        plan_limits = entry.get("plan_limits", {}).get(pid, {})
        session_limit = plan_limits.get("session_limit")
        sublimit = plan_limits.get("annual_sublimit_inr")

        note = entry["notes"]
        if session_limit is not None and sublimit is not None:
            within_sessions = requested_pt_sessions <= session_limit
            within_budget = requested_pt_amount_inr <= sublimit
            note = (
                f"{note} Requested {requested_pt_sessions} sessions / INR {requested_pt_amount_inr:,.0f} "
                f"vs plan cap {session_limit} sessions / INR {sublimit:,.0f} -> "
                f"{'WITHIN LIMITS' if (within_sessions and within_budget) else 'EXCEEDS LIMITS'}."
            )

        rules.append(
            {
                "cpt_code": code,
                "plan_id": pid,
                "category": entry["category"],
                "prior_auth_required": prior_auth,
                "network_eligible": True,
                "session_limit": session_limit,
                "annual_sublimit_inr": sublimit,
                "required_documents": list(entry["required_documents"]),
                "notes": note,
            }
        )

    return {
        "plan_id": pid,
        "any_prior_auth_required": any_prior_auth,
        "rules": rules,
    }
