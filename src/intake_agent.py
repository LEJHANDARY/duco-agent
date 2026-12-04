"""Multi-modal Intake Agent powered by Google Gemini (google-genai)."""

from __future__ import annotations

import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from src.schemas import IntakeExtractionResult

DEFAULT_MODEL = "gemini-3.8-flash"

INTAKE_SYSTEM_INSTRUCTION = """
You are DuCO-Agent's Multi-Modal Medical Intake & Coding Specialist for Indian corporate health insurance.
You will receive four multi-modal inputs for a married couple (Aarav Sen and Priya Sen in Mumbai):
1. User natural-language query (`user_query.txt`)
2. A noisy, rotated scanned outpatient clinic invoice image for Priya Sen (`priya_pt_invoice.png`)
3. A knee MRI diagnostic report PDF for Aarav Sen (`aarav_mri_report.pdf`)
4. A surgical cost estimate image for Aarav Sen (`surgeon_estimate.jpg`)

Your tasks:
- Carefully read text, tables, handwritten admin notes, and stamps from every document.
- Produce two structured `PatientClaimIntake` records:
  1) **Priya Sen (`outpatient_pt`)**: Extract her chronic back pain physical therapy invoice (₹30,000 total, unpaid). Because the clinic invoice omits medical codes, INFER and mark `inferred=True` / `cpt_inferred=True` for:
     - `CPT 97161` (Physical therapy evaluation: low complexity, ₹3,000 for 1 session)
     - `CPT 97110` (Therapeutic procedure / therapeutic exercises, ₹27,000 for 9 sessions)
     - `ICD-10 M54.50` (Low back pain, unspecified)
  2) **Aarav Sen (`surgery`)**: Combine findings from his MRI PDF (complete ACL tear + medial meniscus tear) and surgical estimate image (`CPT 29888` ₹3,50,000 and `CPT 29881` ₹1,00,000, total ₹4,50,000). Mark explicitly printed CPT codes with `cpt_inferred=False`, and INFER (`inferred=True`) the corresponding right knee ICD-10 codes:
     - `ICD-10 S83.511A` (Sprain/complete tear of anterior cruciate ligament of right knee, initial encounter)
     - `ICD-10 S83.241A` (Other tear of medial meniscus, current injury, right knee, initial encounter)
- Return strictly valid JSON matching the requested schema. All monetary amounts must be numeric INR values (e.g., 30000.0, 350000.0, 100000.0, 450000.0).
""".strip()


def run_intake_agent(
    data_dir: Path | str = "data",
    model: str = DEFAULT_MODEL,
) -> IntakeExtractionResult:
    """Ingest all 4 multi-modal files from `data_dir` and extract structured claims."""
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. Add it to your .env file before running the intake agent."
        )

    data_path = Path(data_dir)
    query_file = data_path / "user_query.txt"
    pt_invoice_file = data_path / "priya_pt_invoice.png"
    mri_pdf_file = data_path / "aarav_mri_report.pdf"
    estimate_file = data_path / "surgeon_estimate.jpg"

    for fpath in (query_file, pt_invoice_file, mri_pdf_file, estimate_file):
        if not fpath.exists():
            raise FileNotFoundError(f"Required input file missing: {fpath}")

    user_query = query_file.read_text(encoding="utf-8")

    contents: list[types.Part | str] = [
        f"User Query (`user_query.txt`):\n{user_query}",
        "Document 1 (`priya_pt_invoice.png` - Scanned Clinic Invoice):",
        types.Part.from_bytes(data=pt_invoice_file.read_bytes(), mime_type="image/png"),
        "Document 2 (`aarav_mri_report.pdf` - Knee MRI Radiology Report):",
        types.Part.from_bytes(data=mri_pdf_file.read_bytes(), mime_type="application/pdf"),
        "Document 3 (`surgeon_estimate.jpg` - Hospital Surgical Cost Estimate):",
        types.Part.from_bytes(data=estimate_file.read_bytes(), mime_type="image/jpeg"),
        (
            "Extract all clinical details, billed/estimated INR amounts, and explicit or inferred "
            "CPT and ICD-10 codes into the structured schema."
        ),
    ]

    client = genai.Client(api_key=api_key)
    config = types.GenerateContentConfig(
        system_instruction=INTAKE_SYSTEM_INSTRUCTION,
        response_mime_type="application/json",
        response_schema=IntakeExtractionResult,
        temperature=0.1,
    )

    last_error: Exception | None = None
    response = None
    for attempt in range(1, 5):
        try:
            response = client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
            break
        except errors.APIError as exc:
            last_error = exc
            if exc.code in (429, 500, 503) and attempt < 4:
                wait_s = 2**attempt
                print(
                    f"[IntakeAgent] Transient Gemini API {exc.code} on {model}; "
                    f"retrying in {wait_s}s (attempt {attempt}/4)..."
                )
                time.sleep(wait_s)
                continue
            raise

    if response is None:
        raise RuntimeError(f"Gemini request failed after retries: {last_error}")

    if response.parsed is not None and isinstance(response.parsed, IntakeExtractionResult):
        return response.parsed

    if not response.text:
        raise RuntimeError("Gemini returned an empty response during multimodal intake.")
    return IntakeExtractionResult.model_validate_json(response.text)


if __name__ == "__main__":
    result = run_intake_agent()
    print(result.model_dump_json(indent=2))
