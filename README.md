# DuCO-Agent — Multi-Modal Agentic Coordination of Benefits (COB) System

**DuCO-Agent** is a 100% Python multi-modal agentic AI system built on Google Gemini (`gemini-3.8-flash` via `google-genai`) and deterministic Python financial math tools to automate **Coordination of Benefits (COB)**, clinical code inference, prior-authorization verification, and multi-modal patient deliverables for Indian corporate health insurance.

---

## Architecture Overview

```mermaid
flowchart TD
    A["Multimodal Inputs (data/)<br/>user_query.txt | priya_pt_invoice.png<br/>aarav_mri_report.pdf | surgeon_estimate.jpg"] --> B["State: INTAKE<br/>src/intake_agent.py (Gemini Multimodal + Pydantic)"]
    B --> C["State: VERIFY_POLICIES<br/>src/insurance_apis.py via Gemini Tool Calling"]
    C --> D["State: COMPUTE_COB<br/>src/cob_calculator.py (Deterministic INR Math)"]
    D --> E["State: REFLECT_AND_AUDIT<br/>Mathematical Invariants & Surgical Pre-Auth Audit"]
    E -->|Audit Failed| D
    E -->|Audit Passed| F["State: COMPLETE<br/>src/output_generator.py"]
    F --> G["Outputs (outputs/)<br/>preauth_insurer1_planA.md / .pdf<br/>preauth_insurer2_planB.md / .pdf<br/>cob_cost_flow.png | patient_briefing.mp3"]
```

---

## Domain Scenario & Deterministic COB Math

**Patients:** Married couple **Aarav Sen** and **Priya Sen** (Mumbai)

| Policy | Primary Holder | Dependent | Sum Insured | Annual Deductible | Coinsurance |
| :--- | :--- | :--- | ---: | ---: | :---: |
| **Insurer1 (Plan A)** | Priya Sen | Aarav Sen | ₹5,00,000 | ₹15,000 | 10% |
| **Insurer2 (Plan B)** | Aarav Sen | Priya Sen | ₹6,00,000 | ₹20,000 | 10% |

### Subscriber-First COB Rules & Payout Breakdown
Under **Subscriber-First COB**, a patient's own employer policy pays **Primary** and their spouse's policy pays **Secondary**:

1. **Aarav Sen — Right Knee ACL Reconstruction (`CPT 29888`) + Medial Meniscectomy (`CPT 29881`) = ₹4,50,000**
   - **Primary (`Insurer2 / Plan B`):** ₹4,50,000 − ₹20,000 deductible = ₹4,30,000; 90% covered → **₹3,87,000** paid; **₹63,000** rolled over.
   - **Secondary (`Insurer1 / Plan A`):** ₹63,000 rollover − ₹15,000 deductible = ₹48,000; 90% covered → **₹43,200** paid.
   - **Aarav OOP:** **₹19,800** (vs ₹63,000 single-policy OOP → **₹43,200 saved**).
2. **Priya Sen — Outpatient Physical Therapy (`CPT 97161`, `CPT 97110` inferred; `ICD-10 M54.50` inferred) = ₹30,000**
   - **Primary (`Insurer1 / Plan A`):** ₹30,000 − ₹15,000 deductible = ₹15,000; 90% covered → **₹13,500** paid; **₹16,500** rolled over.
   - **Secondary (`Insurer2 / Plan B`):** ₹16,500 rollover absorbed by Plan B's ₹20,000 dependent deductible → **₹0** paid (credited toward deductible).
   - **Priya OOP:** **₹16,500**.

**Household Totals (`Primary + Secondary + OOP == Billed`):**
- **Total Billed:** ₹4,80,000
- **Insurer2 (Plan B) Payout:** ₹3,87,000
- **Insurer1 (Plan A) Payout:** ₹56,700
- **Final Patient Out-of-Pocket:** ₹36,300
- **Total COB Savings vs Single-Policy Coverage:** ₹43,200

---

## Project Structure

```text
duco-agent-ai-assessment/
├── data/                       # Synthesized multimodal patient documents
├── outputs/                    # Generated pre-auth letters, waterfall PNG, MP3 briefing
├── scripts/
│   └── generate_mocks.py       # Pillow + ReportLab mock clinical/invoice generator
├── src/
│   ├── schemas.py              # Pydantic v2 models for intake, verification, COB, audit
│   ├── intake_agent.py         # Gemini multimodal extraction + missing CPT/ICD-10 inference
│   ├── insurance_apis.py       # Mock Plan A & Plan B benefit, network, and CPT rules APIs
│   ├── cob_calculator.py       # Deterministic Python COB math engine (no LLM arithmetic)
│   ├── agent.py                # Stateful agentic loop + Reflection & Audit verification
│   └── output_generator.py     # Markdown/PDF letters, Matplotlib chart, gTTS/pyttsx3 audio
├── main.py                     # End-to-end pipeline runner
├── requirements.txt
└── .env.example
```

---

## Quickstart

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure Gemini API key
Copy-Item .env.example .env
# Edit .env and set GEMINI_API_KEY=your_api_key_here

# 4. (Optional) Regenerate mock documents in data/
python scripts/generate_mocks.py

# 5. Run the full DuCO-Agent pipeline end-to-end
python main.py
```
