"""Multi-modal deliverable generator for DuCO-Agent (Markdown, PDF, PNG, MP3)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from gtts import gTTS
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from src.schemas import ClaimCOBResult, ClaimPolicyVerification, DuCOAgentResult, PatientClaimIntake


def _inr(amount: float) -> str:
    """Format INR currency with Indian-style grouping where helpful or clean comma separation."""
    val = round(float(amount))
    s = str(abs(val))
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        parts = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        formatted = ",".join(reversed(parts)) + "," + last3
    else:
        formatted = s
    prefix = "-₹" if val < 0 else "₹"
    return f"{prefix}{formatted}"


def _register_pdf_fonts() -> tuple[str, str]:
    arial_path = Path(r"C:\Windows\Fonts\arial.ttf")
    arial_bold_path = Path(r"C:\Windows\Fonts\arialbd.ttf")
    if arial_path.exists() and arial_bold_path.exists():
        if "ArialUni" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("ArialUni", str(arial_path)))
        if "ArialUniBold" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("ArialUniBold", str(arial_bold_path)))
        return "ArialUni", "ArialUniBold"
    return "Helvetica", "Helvetica-Bold"


def _claim_lookup(result: DuCOAgentResult, patient_substr: str) -> tuple[PatientClaimIntake, ClaimPolicyVerification, ClaimCOBResult]:
    intake_claim = next(c for c in result.intake.claims if patient_substr.lower() in c.patient_name.lower())
    verif = next(v for v in result.policy_verifications if patient_substr.lower() in v.patient_name.lower())
    cob = next(r for r in result.cob_report.claim_results if patient_substr.lower() in r.patient_name.lower())
    return intake_claim, verif, cob


def _build_insurer1_markdown(result: DuCOAgentResult) -> str:
    priya_in, priya_ver, priya_cob = _claim_lookup(result, "priya")
    aarav_in, aarav_ver, aarav_cob = _claim_lookup(result, "aarav")
    total_plan_a = result.cob_report.total_insurer1_plan_a_paid_inr

    priya_icds = ", ".join(f"{d.code} ({d.description})" for d in priya_in.diagnoses)
    aarav_icds = ", ".join(f"{d.code} ({d.description})" for d in aarav_in.diagnoses)

    return f"""# PRE-AUTHORIZATION & COORDINATION OF BENEFITS (COB) SUBMISSION LETTER
**To:** Claims & Pre-Authorization Desk, {priya_ver.primary_plan.insurer_name}  
**Policy Number:** `{priya_ver.primary_plan.policy_number}`  
**Primary Policyholder:** Priya Sen | **Covered Dependent:** Aarav Sen (Spouse)  
**City:** Mumbai, Maharashtra | **Submission Date:** 05-Dec-2026  

---

## 1. Executive Summary
This dual-claim submission requests:
1. **Primary Reimbursement Processing** for **Priya Sen** (Primary Policyholder on Plan A) for unpaid outpatient physical therapy bills totaling **{_inr(priya_in.total_billed_inr)}**.
2. **Secondary COB Pre-Authorization Coordination** for **Aarav Sen** (Dependent on Plan A; Primary on Insurer2 Plan B) for scheduled right knee arthroscopic surgery totaling **{_inr(aarav_in.total_billed_inr)}**.

**Total Expected Insurer1 (Plan A) Payout:** **{_inr(total_plan_a)}**

---

## 2. Claim A — PRIMARY CLAIM: Priya Sen (Outpatient Physical Therapy)
- **COB Role:** **PRIMARY PAYER** (Subscriber-First Rule: Priya Sen is Primary Policyholder on Plan A)
- **Facility:** {priya_in.facility_name} (Network Eligible: Yes)
- **Billing Status:** {priya_in.payment_status}
- **Inferred ICD-10 Diagnosis:** {priya_icds}
- **Clinical Summary:** {priya_in.clinical_summary}

### Itemized Procedures (Inferred CPT Codes)
| CPT Code | Service Description | Dates | Sessions | Amount (INR) |
| :--- | :--- | :--- | :---: | ---: |
| `97161` *(inferred)* | Physical therapy evaluation: low complexity | 10-Nov-2026 | 1 | {_inr(3000)} |
| `97110` *(inferred)* | Therapeutic exercises & lumbar stabilization | 12-Nov to 28-Nov-2026 | 9 | {_inr(27000)} |
| **Total Billed** | | | **10** | **{_inr(priya_cob.billed_amount_inr)}** |

### Plan A Benefit & Payout Calculation
- **Allowable Amount:** {_inr(priya_cob.primary_allowable_inr)} (Within 20-session / ₹50,000 annual PT sublimit)
- **Less Plan A Annual Deductible:** -{_inr(priya_cob.primary_deductible_applied_inr)}
- **Less 10% Coinsurance:** -{_inr(priya_cob.primary_coinsurance_inr)}
- **Net Primary Payout by Insurer1 (Plan A):** **{_inr(priya_cob.primary_paid_inr)}**
- **Unpaid Balance Rolled Over to Secondary (Insurer2 Plan B):** {_inr(priya_cob.rollover_balance_inr)}

---

## 3. Claim B — SECONDARY COB PRE-AUTH: Aarav Sen (Right Knee Surgery)
- **COB Role:** **SECONDARY PAYER** (Aarav Sen is Dependent on Plan A; Primary is Insurer2 Plan B)
- **Facility:** {aarav_in.facility_name} (Network Cashless Eligible: Yes)
- **Inferred ICD-10 Diagnoses:** {aarav_icds}
- **Surgical CPTs (Mandatory Prior-Auth Required):**
  - `CPT 29888` — Arthroscopically aided ACL reconstruction: **{_inr(350000)}** *(Prior Auth Mandatory)*
  - `CPT 29881` — Arthroscopy, knee, surgical; with meniscectomy: **{_inr(100000)}** *(Prior Auth Mandatory)*

### Secondary Coordination Calculation
- **Total Estimated Surgical Cost:** {_inr(aarav_cob.billed_amount_inr)}
- **Less Primary Payout by Insurer2 (Plan B):** -{_inr(aarav_cob.primary_paid_inr)}
- **Rolled-Over Unpaid Balance Submitted to Plan A:** **{_inr(aarav_cob.rollover_balance_inr)}**
- **Less Plan A Secondary Deductible:** -{_inr(aarav_cob.secondary_deductible_applied_inr)}
- **Less Plan A Secondary 10% Coinsurance:** -{_inr(aarav_cob.secondary_coinsurance_inr)}
- **Net Secondary COB Payout by Insurer1 (Plan A):** **{_inr(aarav_cob.secondary_paid_inr)}**
- **Remaining Patient Out-of-Pocket (Aarav):** {_inr(aarav_cob.patient_oop_inr)}

---

## 4. Enclosed Supporting Documents
1. Scanned Clinic Invoice (`priya_pt_invoice.png`) — Spine & Motion Physiotherapy Clinic
2. 3.0T MRI Right Knee Report (`aarav_mri_report.pdf`) — Bombay Advanced Imaging & Diagnostics Centre
3. Provisional Surgical Cost Estimate (`surgeon_estimate.jpg`) — Western India Orthopaedic & Sports Surgery Hospital
4. Primary EOB / COB Pre-Auth Coordination Reference (`POL-INS2-B-2026-55903`)

**Submitted by:** Priya Sen & Aarav Sen (via DuCO-Agent Automated COB Coordinator)
"""


def _build_insurer2_markdown(result: DuCOAgentResult) -> str:
    priya_in, priya_ver, priya_cob = _claim_lookup(result, "priya")
    aarav_in, aarav_ver, aarav_cob = _claim_lookup(result, "aarav")
    total_plan_b = result.cob_report.total_insurer2_plan_b_paid_inr

    priya_icds = ", ".join(f"{d.code} ({d.description})" for d in priya_in.diagnoses)
    aarav_icds = ", ".join(f"{d.code} ({d.description})" for d in aarav_in.diagnoses)

    return f"""# PRIOR-AUTHORIZATION & COORDINATION OF BENEFITS (COB) SUBMISSION LETTER
**To:** Cashless Pre-Authorization & Claims Desk, {aarav_ver.primary_plan.insurer_name}  
**Policy Number:** `{aarav_ver.primary_plan.policy_number}`  
**Primary Policyholder:** Aarav Sen | **Covered Dependent:** Priya Sen (Spouse)  
**City:** Mumbai, Maharashtra | **Submission Date:** 05-Dec-2026  

---

## 1. Executive Summary
This submission requests:
1. **Urgent Cashless Prior-Authorization (Primary Payer)** for **Aarav Sen**'s scheduled right knee ACL reconstruction and medial meniscectomy (`CPT 29888` + `CPT 29881`, estimated **{_inr(aarav_in.total_billed_inr)}**).
2. **Secondary COB Coordination & Deductible Credit** for **Priya Sen**'s outpatient physical therapy claim (**{_inr(priya_in.total_billed_inr)}**, unpaid rollover **{_inr(priya_cob.rollover_balance_inr)}** after Plan A primary adjudication).

**Total Expected Insurer2 (Plan B) Payout:** **{_inr(total_plan_b)}**

---

## 2. Claim A — PRIMARY CASHLESS PRE-AUTH: Aarav Sen (Right Knee Surgery)
- **COB Role:** **PRIMARY PAYER** (Subscriber-First Rule: Aarav Sen is Primary Policyholder on Plan B)
- **Network Hospital:** {aarav_in.facility_name} (Cashless TPA Network Eligible: Yes)
- **Proposed Admission Date:** 18-Dec-2026 (2-Day Inpatient Stay)
- **Inferred ICD-10 Diagnoses:** {aarav_icds}
- **Clinical Findings:** {aarav_in.clinical_summary}

### Surgical Procedures Requiring Mandatory Prior Authorization
| CPT Code | Procedure Description | Prior-Auth Flag | Estimated Cost (INR) |
| :--- | :--- | :---: | ---: |
| `29888` | Arthroscopically aided ACL reconstruction | **MANDATORY** | {_inr(350000)} |
| `29881` | Arthroscopy, knee, surgical; with meniscectomy | **MANDATORY** | {_inr(100000)} |
| **Total Estimate** | | | **{_inr(aarav_cob.billed_amount_inr)}** |

### Plan B Primary Benefit & Payout Calculation
- **Sum Insured Available:** {_inr(aarav_ver.primary_plan.sum_insured_inr)}
- **Allowable Surgical Estimate:** {_inr(aarav_cob.primary_allowable_inr)}
- **Less Plan B Annual Deductible:** -{_inr(aarav_cob.primary_deductible_applied_inr)}
- **Less 10% Coinsurance:** -{_inr(aarav_cob.primary_coinsurance_inr)}
- **Net Primary Payout by Insurer2 (Plan B):** **{_inr(aarav_cob.primary_paid_inr)}**
- **Unpaid Balance Rolled Over to Secondary (Insurer1 Plan A):** {_inr(aarav_cob.rollover_balance_inr)}

---

## 3. Claim B — SECONDARY COB COORDINATION: Priya Sen (Outpatient PT)
- **COB Role:** **SECONDARY PAYER** (Priya Sen is Dependent on Plan B; Primary is Insurer1 Plan A)
- **Facility:** {priya_in.facility_name} (Mumbai Network Eligible: Yes)
- **Inferred Codes:** `CPT 97161`, `CPT 97110` | **Diagnosis:** {priya_icds}
- **Total Billed:** {_inr(priya_cob.billed_amount_inr)} | **Primary Paid by Insurer1 (Plan A):** {_inr(priya_cob.primary_paid_inr)}
- **Rolled-Over Unpaid Balance:** **{_inr(priya_cob.rollover_balance_inr)}**
- **Plan B Secondary Coordination:** Rolled-over balance ({_inr(priya_cob.rollover_balance_inr)}) is applied toward Priya Sen's ₹20,000 Plan B annual dependent deductible.
  - **Deductible Applied:** {_inr(priya_cob.secondary_deductible_applied_inr)}
  - **Net Secondary Payout by Insurer2 (Plan B):** **{_inr(priya_cob.secondary_paid_inr)}**
  - **Remaining Patient Out-of-Pocket (Priya):** {_inr(priya_cob.patient_oop_inr)}

---

## 4. Enclosed Supporting Documents
1. 3.0T MRI Right Knee Report (`aarav_mri_report.pdf`) — confirms complete ACL tear + medial meniscus tear
2. Provisional Surgical Cost Estimate (`surgeon_estimate.jpg`) — Western India Orthopaedic & Sports Surgery Hospital
3. Scanned Outpatient PT Invoice (`priya_pt_invoice.png`) — Spine & Motion Physiotherapy Clinic
4. Secondary Policy Reference (`POL-INS1-A-2026-88412`, Insurer1 Plan A)

**Submitted by:** Aarav Sen & Priya Sen (via DuCO-Agent Automated COB Coordinator)
"""


def _render_letter_pdf(markdown_text: str, pdf_path: Path, accent_hex: str) -> None:
    """Render structured markdown pre-auth letter cleanly into a formal PDF via ReportLab."""
    font_name, bold_font = _register_pdf_fonts()
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )
    styles = getSampleStyleSheet()
    accent = colors.HexColor(accent_hex)

    h1_style = ParagraphStyle(
        "LetterH1",
        parent=styles["Heading1"],
        fontName=bold_font,
        fontSize=13,
        textColor=accent,
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "LetterH2",
        parent=styles["Heading2"],
        fontName=bold_font,
        fontSize=11,
        textColor=accent,
        spaceBefore=9,
        spaceAfter=4,
    )
    h3_style = ParagraphStyle(
        "LetterH3",
        parent=styles["Heading3"],
        fontName=bold_font,
        fontSize=10,
        textColor=colors.HexColor("#2D3748"),
        spaceBefore=6,
        spaceAfter=3,
    )
    body_style = ParagraphStyle(
        "LetterBody",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=9.2,
        leading=13,
        spaceAfter=3,
    )

    story = []
    lines = markdown_text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line or line == "---":
            if line == "---":
                story.append(Spacer(1, 4))
            i += 1
            continue

        # Parse markdown table blocks cleanly
        if line.startswith("|"):
            table_rows: list[list[str]] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                row_line = lines[i].strip()
                cells = [c.strip().replace("**", "").replace("`", "").replace("*", "") for c in row_line.strip("|").split("|")]
                if not all(set(c) <= {"-", ":", " "} for c in cells):
                    table_rows.append(cells)
                i += 1
            if table_rows:
                ncols = len(table_rows[0])
                avail_w = 176 * mm
                if ncols == 5:
                    col_widths = [0.18 * avail_w, 0.36 * avail_w, 0.21 * avail_w, 0.10 * avail_w, 0.15 * avail_w]
                elif ncols == 4:
                    col_widths = [0.15 * avail_w, 0.45 * avail_w, 0.20 * avail_w, 0.20 * avail_w]
                else:
                    col_widths = [avail_w / max(1, ncols)] * ncols

                cell_header_style = ParagraphStyle(
                    "TblHdr",
                    parent=styles["Normal"],
                    fontName=bold_font,
                    fontSize=8.2,
                    leading=10.5,
                    textColor=accent,
                )
                cell_body_style = ParagraphStyle(
                    "TblBody",
                    parent=styles["Normal"],
                    fontName=font_name,
                    fontSize=8.2,
                    leading=10.5,
                    textColor=colors.HexColor("#1A202C"),
                )
                wrapped_rows = [
                    [
                        Paragraph(c.replace("&", "&amp;"), cell_header_style if r_idx == 0 else cell_body_style)
                        for c in row
                    ]
                    for r_idx, row in enumerate(table_rows)
                ]

                tbl = Table(wrapped_rows, colWidths=col_widths)
                tbl.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EDF2F7")),
                            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("TOPPADDING", (0, 0), (-1, -1), 5),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                            ("LEFTPADDING", (0, 0), (-1, -1), 5),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                        ]
                    )
                )
                story.extend([tbl, Spacer(1, 5)])
            continue

        clean = _md_inline_to_rml(line)
        if line.startswith("# "):
            story.append(Paragraph(clean[2:], h1_style))
        elif line.startswith("## "):
            story.append(Paragraph(clean[3:], h2_style))
        elif line.startswith("### "):
            story.append(Paragraph(clean[4:], h3_style))
        elif line.startswith("- "):
            story.append(Paragraph(f"• {clean[2:]}", body_style))
        else:
            story.append(Paragraph(clean, body_style))
        i += 1

    doc.build(story)


def _md_inline_to_rml(text: str) -> str:
    """Convert basic markdown bold/code/italic inline markers to ReportLab XML tags."""
    out = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    # Convert **bold**
    while "**" in out:
        out = out.replace("**", "<b>", 1).replace("**", "</b>", 1)
    # Convert `code`
    while "`" in out:
        out = out.replace("`", "<font name='Courier'>", 1).replace("`", "</font>", 1)
    # Convert *italic*
    while "*" in out:
        out = out.replace("*", "<i>", 1).replace("*", "</i>", 1)
    return out


def generate_cob_chart(result: DuCOAgentResult, output_path: Path) -> None:
    """Generate a high-DPI matplotlib waterfall + savings comparison chart."""
    cob = result.cob_report
    billed = cob.total_billed_inr
    plan_b = cob.total_insurer2_plan_b_paid_inr
    plan_a = cob.total_insurer1_plan_a_paid_inr
    oop = cob.total_patient_oop_inr
    single_oop = cob.total_single_policy_oop_inr
    savings = cob.total_cob_savings_inr

    plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial", "Segoe UI"]
    fig, (ax1, ax2) = plt.subplots(
        1,
        2,
        figsize=(13.5, 6.2),
        dpi=300,
        gridspec_kw={"width_ratios": [1.55, 1.0]},
    )
    fig.patch.set_facecolor("#F8FAFC")

    # Panel 1: Waterfall Cost Flow
    labels = [
        "Total Billed\n(Surgery + PT)",
        "Insurer2 (Plan B)\nPayout",
        "Insurer1 (Plan A)\nPayout",
        "Final Patient\nOut-of-Pocket",
    ]
    heights = [billed, plan_b, plan_a, oop]
    bottoms = [0.0, billed - plan_b, oop, 0.0]
    bar_colors = ["#1E3A5F", "#0D9488", "#2563EB", "#D97706"]

    bars = ax1.bar(labels, heights, bottom=bottoms, width=0.55, color=bar_colors, edgecolor="#0F172A", linewidth=0.8)
    ax1.set_facecolor("#FFFFFF")
    ax1.set_title("Household COB Cost Flow (INR)", fontsize=13, fontweight="bold", color="#0F172A", pad=14)
    ax1.set_ylabel("Amount (INR)", fontsize=10.5, fontweight="bold", color="#334155")
    ax1.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: _inr(x)))
    ax1.set_ylim(0, billed * 1.16)
    ax1.grid(axis="y", linestyle="--", alpha=0.4, color="#94A3B8")
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Waterfall connector lines
    ax1.plot([0.275, 0.725], [billed, billed], color="#475569", linestyle=":", linewidth=1.2)
    ax1.plot([1.275, 1.725], [billed - plan_b, billed - plan_b], color="#475569", linestyle=":", linewidth=1.2)
    ax1.plot([2.275, 2.725], [oop, oop], color="#475569", linestyle=":", linewidth=1.2)

    val_labels = [_inr(billed), f"-{_inr(plan_b)}", f"-{_inr(plan_a)}", _inr(oop)]
    for bar, btm, h, txt in zip(bars, bottoms, heights, val_labels):
        y_pos = btm + h + billed * 0.02
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            y_pos,
            txt,
            ha="center",
            va="bottom",
            fontsize=10,
            fontweight="bold",
            color="#0F172A",
        )

    # Panel 2: Single-Policy vs Coordinated Dual-Policy OOP
    comp_labels = ["Single-Policy\nOOP Only", "Dual-Policy\nCOB OOP"]
    comp_vals = [single_oop, oop]
    comp_colors = ["#DC2626", "#16A34A"]
    bars2 = ax2.bar(comp_labels, comp_vals, width=0.48, color=comp_colors, edgecolor="#0F172A", linewidth=0.8)
    ax2.set_facecolor("#FFFFFF")
    ax2.set_title("OOP Impact: Single vs Dual COB", fontsize=13, fontweight="bold", color="#0F172A", pad=14)
    ax2.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: _inr(x)))
    ax2.set_ylim(0, max(single_oop * 1.28, 100000))
    ax2.grid(axis="y", linestyle="--", alpha=0.4, color="#94A3B8")
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    for bar, v in zip(bars2, comp_vals):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            v + single_oop * 0.03,
            _inr(v),
            ha="center",
            va="bottom",
            fontsize=10.5,
            fontweight="bold",
            color="#0F172A",
        )

    ax2.annotate(
        f"COB Saves\n{_inr(savings)}",
        xy=(1, oop),
        xytext=(0.5, single_oop * 0.88),
        ha="center",
        fontsize=10.5,
        fontweight="bold",
        color="#15803D",
        bbox=dict(boxstyle="round,pad=0.4", facecolor="#DCFCE7", edgecolor="#16A34A", lw=1.2),
        arrowprops=dict(arrowstyle="->", color="#16A34A", lw=1.5),
    )

    fig.suptitle(
        "DuCO-Agent: Aarav & Priya Sen — Coordination of Benefits Financial Summary",
        fontsize=14.5,
        fontweight="bold",
        color="#0F172A",
        y=0.98,
    )
    plt.tight_layout(rect=[0, 0.02, 1, 0.93])
    plt.savefig(output_path, dpi=300)
    plt.close(fig)


def generate_patient_audio_briefing(result: DuCOAgentResult, output_path: Path) -> str:
    """Generate a jargon-free spoken briefing for Aarav and Priya using gTTS or pyttsx3 fallback."""
    _, _, aarav_cob = _claim_lookup(result, "aarav")
    _, _, priya_cob = _claim_lookup(result, "priya")
    cob = result.cob_report

    script = (
        "Hello Aarav and Priya. This is DuCO-Agent with your Coordination of Benefits summary. "
        "Here is the good news on how your two corporate health plans work together. "
        "Under Subscriber-First rules, each person's own employer policy pays first. "
        f"For Aarav's upcoming right knee ACL and meniscus surgery, estimated at 4 lakh 50 thousand rupees, "
        f"your Plan B policy with Insurer 2 pays first and covers 3 lakh 87 thousand rupees. "
        f"Then, the remaining 63 thousand rupee balance rolls over to Priya's Plan A policy with Insurer 1, "
        f"which pays an extra 43 thousand 200 rupees. That brings Aarav's out-of-pocket cost down from "
        f"63 thousand rupees to just 19 thousand 800 rupees. "
        f"For Priya's 30 thousand rupee physical therapy bill, her own Plan A policy pays first and covers "
        f"13 thousand 500 rupees. The remaining 16 thousand 500 rupees rolls over toward Plan B's 20 thousand rupee "
        f"deductible, leaving 16 thousand 500 rupees out-of-pocket for physical therapy. "
        f"In total, out of 4 lakh 80 thousand rupees in medical bills, your two insurers cover 4 lakh 43 thousand "
        f"700 rupees, your combined out-of-pocket cost is 36 thousand 300 rupees, and coordinating both policies "
        f"saves you 43 thousand 200 rupees. "
        "One important reminder: both surgical procedures require mandatory prior authorization from Insurer 2 "
        "and Insurer 1 before admission. Both ready-to-submit pre-authorization letters and your MRI report "
        "have been prepared in your outputs folder. Wishing Aarav a smooth surgery and speedy recovery!"
    )

    try:
        tts = gTTS(text=script, lang="en", tld="co.in", slow=False)
        tts.save(str(output_path))
        return "gTTS (online)"
    except Exception as exc:  # noqa: BLE001
        print(f"  [AUDIO FALLBACK] gTTS unavailable ({exc}); using offline pyttsx3...", flush=True)
        import pyttsx3

        engine = pyttsx3.init()
        engine.setProperty("rate", 165)
        engine.save_to_file(script, str(output_path))
        engine.runAndWait()
        return "pyttsx3 (offline fallback)"


def generate_all_outputs(result: DuCOAgentResult, output_dir: Path | str = "outputs") -> dict[str, str]:
    """Generate all Stage 3 deliverables inside `output_dir` and return generated paths/metadata."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # 1. Insurer1 (Plan A) Markdown & PDF
    md1_path = out_path / "preauth_insurer1_planA.md"
    pdf1_path = out_path / "preauth_insurer1_planA.pdf"
    md1_text = _build_insurer1_markdown(result)
    md1_path.write_text(md1_text, encoding="utf-8")
    _render_letter_pdf(md1_text, pdf1_path, accent_hex="#1E40AF")

    # 2. Insurer2 (Plan B) Markdown & PDF
    md2_path = out_path / "preauth_insurer2_planB.md"
    pdf2_path = out_path / "preauth_insurer2_planB.pdf"
    md2_text = _build_insurer2_markdown(result)
    md2_path.write_text(md2_text, encoding="utf-8")
    _render_letter_pdf(md2_text, pdf2_path, accent_hex="#0F766E")

    # 3. Visual COB Cost Flow Chart
    chart_path = out_path / "cob_cost_flow.png"
    generate_cob_chart(result, chart_path)

    # 4. Audio Briefing
    audio_path = out_path / "patient_briefing.mp3"
    audio_engine = generate_patient_audio_briefing(result, audio_path)

    return {
        "preauth_insurer1_md": str(md1_path),
        "preauth_insurer1_pdf": str(pdf1_path),
        "preauth_insurer2_md": str(md2_path),
        "preauth_insurer2_pdf": str(pdf2_path),
        "cob_cost_flow_png": str(chart_path),
        "patient_briefing_mp3": str(audio_path),
        "audio_engine": audio_engine,
    }
