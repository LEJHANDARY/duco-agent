"""Generate realistic mock multi-modal clinical and billing inputs in data/."""

from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"

USER_QUERY_TEXT = (
    "Hi DuCO-Agent, I need to get my knee operated on soon, and Priya has some "
    "physical therapy bills lying around. We have Insurer1 (Plan A) and Insurer2 "
    "(Plan B). Can you help us figure out which plan pays first for my surgery and "
    "her bills? How much will we actually have to pay out of our own pocket? Also, "
    "we need the pre-auth letters generated for both insurers so we don't end up "
    "with a claim rejection. Please help!"
)


def _find_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _load_fonts() -> dict[str, ImageFont.FreeTypeFont | ImageFont.ImageFont]:
    sans_regular = [
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    sans_bold = [
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\calibrib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    mono = [
        r"C:\Windows\Fonts\consola.ttf",
        r"C:\Windows\Fonts\cour.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ]
    handwriting = [
        r"C:\Windows\Fonts\segoesc.ttf",
        r"C:\Windows\Fonts\comic.ttf",
        r"C:\Windows\Fonts\segoeuii.ttf",
        r"C:\Windows\Fonts\ariali.ttf",
    ]
    return {
        "title": _find_font(sans_bold, 30),
        "h2": _find_font(sans_bold, 22),
        "body": _find_font(sans_regular, 19),
        "body_bold": _find_font(sans_bold, 19),
        "small": _find_font(sans_regular, 15),
        "mono": _find_font(mono, 18),
        "hand": _find_font(handwriting, 20),
    }


def _add_crumpled_scan_effects(img: Image.Image, angle: float, seed: int = 42) -> Image.Image:
    """Apply paper grain, subtle crease shadows, slight rotation, and blur."""
    rng = random.Random(seed)
    w, h = img.size
    base = img.convert("RGB")
    pixels = base.load()

    # Subtle paper noise
    for _ in range(int(w * h * 0.08)):
        x = rng.randrange(0, w)
        y = rng.randrange(0, h)
        r, g, b = pixels[x, y]
        delta = rng.randint(-18, 12)
        pixels[x, y] = (
            max(0, min(255, r + delta)),
            max(0, min(255, g + delta)),
            max(0, min(255, b + delta)),
        )

    # Subtle diagonal and horizontal fold/crumple lines
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    for _ in range(7):
        x0 = rng.randint(0, w)
        y0 = rng.randint(0, h)
        length = rng.randint(250, 700)
        theta = rng.uniform(0, math.pi)
        x1 = int(x0 + length * math.cos(theta))
        y1 = int(y0 + length * math.sin(theta))
        odraw.line([(x0, y0), (x1, y1)], fill=(120, 115, 105, 38), width=rng.randint(2, 5))
        odraw.line([(x0 + 2, y0 + 2), (x1 + 2, y1 + 2)], fill=(255, 255, 255, 45), width=2)

    combined = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")
    rotated = combined.rotate(angle, expand=True, fillcolor=(232, 229, 222))
    return rotated.filter(ImageFilter.GaussianBlur(radius=0.35))


def generate_priya_pt_invoice(output_path: Path) -> None:
    """Create a noisy, rotated scanned PT invoice without CPT/ICD-10 codes."""
    fonts = _load_fonts()
    w, h = 1100, 1400
    img = Image.new("RGB", (w, h), (249, 246, 238))
    draw = ImageDraw.Draw(img)

    # Outer border
    draw.rectangle([45, 45, w - 45, h - 45], outline=(60, 65, 75), width=3)

    # Clinic Header
    draw.rectangle([45, 45, w - 45, 195], fill=(28, 63, 96))
    draw.text((75, 72), "SPINE & MOTION PHYSIOTHERAPY CLINIC", font=fonts["title"], fill=(255, 255, 255))
    draw.text(
        (75, 118),
        "Shop 14, Pali Hill Arcade, Bandra West, Mumbai - 400050 | Tel: +91-22-2600-4412",
        font=fonts["small"],
        fill=(220, 232, 245),
    )
    draw.text(
        (75, 148),
        "Reg. No: MH/BOM/PT-2021-8841 | Outpatient Rehabilitation & Manual Therapy",
        font=fonts["small"],
        fill=(200, 218, 235),
    )

    # Invoice Title & Meta
    draw.text((75, 225), "TAX INVOICE / OUTPATIENT BILLING RECEIPT", font=fonts["h2"], fill=(28, 63, 96))
    draw.line([(75, 262), (w - 75, 262)], fill=(180, 185, 195), width=2)

    meta_left = [
        "Invoice No: SMPT/2026-27/1148",
        "Invoice Date: 28-Nov-2026",
        "Patient Name: Priya Sen (Female, 34 yrs)",
        "City: Mumbai, Maharashtra",
    ]
    meta_right = [
        "Treating Physio: Dr. Kavita Kulkarni (BPT, MPT)",
        "Service Period: 10-Nov-2026 to 28-Nov-2026",
        "Clinical Complaint: Chronic Back Pain (Lumbar)",
        "Payment Status: UNPAID / PENDING",
    ]
    y = 285
    for left, right in zip(meta_left, meta_right):
        draw.text((75, y), left, font=fonts["body"], fill=(30, 30, 35))
        draw.text((575, y), right, font=fonts["body"], fill=(30, 30, 35))
        y += 36

    # Table Header
    table_top = 460
    draw.rectangle([75, table_top, w - 75, table_top + 48], fill=(230, 236, 242), outline=(90, 95, 105), width=2)
    draw.text((90, table_top + 12), "Date(s) of Service", font=fonts["body_bold"], fill=(20, 30, 45))
    draw.text((310, table_top + 12), "Service Description", font=fonts["body_bold"], fill=(20, 30, 45))
    draw.text((775, table_top + 12), "Sessions", font=fonts["body_bold"], fill=(20, 30, 45))
    draw.text((895, table_top + 12), "Amount (INR)", font=fonts["body_bold"], fill=(20, 30, 45))

    rows = [
        ("10-Nov-2026", "Physical Therapy Evaluation & Spine Assessment\n(Posture, ROM & Chronic Back Pain Eval)", "1", "₹3,000"),
        ("12-Nov to 28-Nov", "Therapeutic Exercise & Lumbar Stabilization\n(Supervised Core Strengthening & Mobility)", "9", "₹27,000"),
    ]
    ry = table_top + 48
    for date_str, desc, sess, amt in rows:
        row_h = 115
        draw.rectangle([75, ry, w - 75, ry + row_h], outline=(140, 145, 155), width=1)
        draw.text((90, ry + 18), date_str, font=fonts["body"], fill=(35, 35, 40))
        draw.multiline_text((310, ry + 16), desc, font=fonts["body"], fill=(35, 35, 40), spacing=6)
        draw.text((805, ry + 24), sess, font=fonts["body"], fill=(35, 35, 40))
        draw.text((895, ry + 24), amt, font=fonts["body_bold"], fill=(35, 35, 40))
        ry += row_h

    # Total box
    draw.rectangle([580, ry + 20, w - 75, ry + 95], fill=(242, 245, 248), outline=(28, 63, 96), width=2)
    draw.text((605, ry + 42), "TOTAL AMOUNT DUE:", font=fonts["h2"], fill=(28, 63, 96))
    draw.text((875, ry + 42), "₹30,000", font=fonts["h2"], fill=(165, 28, 28))

    # Handwritten-style admin notes & UNPAID stamp
    notes_y = ry + 145
    draw.rectangle([75, notes_y, w - 75, notes_y + 230], outline=(150, 150, 150), width=1)
    draw.text((95, notes_y + 16), "CLINIC ADMIN NOTES (HANDWRITTEN):", font=fonts["small"], fill=(90, 90, 95))
    hand_notes = (
        "- Patient Priya Sen treated for chronic lower back pain (10 visits total).\n"
        "- No CPT / ICD-10 codes recorded on clinic slip; standard PT eval + exercise.\n"
        "- Bill remains unpaid; patient requested copy for corporate health insurance\n"
        "  reimbursement / Coordination of Benefits submission."
    )
    draw.multiline_text((95, notes_y + 52), hand_notes, font=fonts["hand"], fill=(24, 52, 138), spacing=10)

    # Diagonal red stamp
    stamp = Image.new("RGBA", (340, 100), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(stamp)
    sdraw.rectangle([5, 5, 335, 95], outline=(185, 30, 30, 195), width=5)
    sdraw.text((28, 28), "UNPAID - DUE", font=fonts["title"], fill=(185, 30, 30, 195))
    stamp = stamp.rotate(14, expand=True)
    img.paste(stamp, (670, 920), stamp)

    # Footer
    draw.text(
        (75, h - 95),
        "Authorized Signatory: _______________________   (Spine & Motion Physiotherapy, Mumbai)",
        font=fonts["small"],
        fill=(80, 80, 85),
    )

    final_img = _add_crumpled_scan_effects(img, angle=-2.3, seed=108)
    final_img.save(output_path, format="PNG")


def generate_surgeon_estimate(output_path: Path) -> None:
    """Create a hospital surgical estimate sheet for Aarav Sen as JPEG."""
    fonts = _load_fonts()
    w, h = 1100, 1300
    img = Image.new("RGB", (w, h), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Hospital Letterhead
    draw.rectangle([40, 40, w - 40, 185], fill=(16, 78, 72))
    draw.text((70, 65), "WESTERN INDIA ORTHOPAEDIC & SPORTS SURGERY HOSPITAL", font=fonts["h2"], fill=(255, 255, 255))
    draw.text(
        (70, 105),
        "Bandra-Kurla Complex, Mumbai - 400051 | NABH Accredited Tertiary Care Centre",
        font=fonts["small"],
        fill=(215, 240, 236),
    )
    draw.text(
        (70, 135),
        "Department of Arthroscopy & Sports Medicine | TPA / Pre-Auth Desk: +91-22-4091-8800",
        font=fonts["small"],
        fill=(200, 230, 225),
    )

    draw.text((70, 215), "PROVISIONAL SURGICAL COST ESTIMATE (CASHLESS PRE-AUTH)", font=fonts["h2"], fill=(16, 78, 72))
    draw.line([(70, 252), (w - 70, 252)], fill=(16, 78, 72), width=2)

    patient_lines = [
        ("Estimate ID: WIOSSH/EST/2026/4902", "Date: 02-Dec-2026"),
        ("Patient Name: Aarav Sen (Male, 36 yrs)", "Proposed Admission: 18-Dec-2026 (2 Days)"),
        ("Treating Surgeon: Dr. Rohan Deshmukh, MS (Ortho)", "Primary Diagnosis: Right Knee ACL + Medial Meniscus Tear"),
        ("Network Eligibility: TPA Network Hospital (Mumbai)", "Room Category: Twin-Sharing / Standard Corporate Ward"),
    ]
    y = 275
    for left, right in patient_lines:
        draw.text((70, y), left, font=fonts["body"], fill=(30, 30, 35))
        draw.text((575, y), right, font=fonts["body"], fill=(30, 30, 35))
        y += 38

    # Estimate Table
    t_top = 455
    draw.rectangle([70, t_top, w - 70, t_top + 48], fill=(226, 240, 238), outline=(16, 78, 72), width=2)
    draw.text((88, t_top + 12), "CPT Code", font=fonts["body_bold"], fill=(16, 78, 72))
    draw.text((235, t_top + 12), "Surgical Procedure & Package Inclusions", font=fonts["body_bold"], fill=(16, 78, 72))
    draw.text((865, t_top + 12), "Estimated Cost", font=fonts["body_bold"], fill=(16, 78, 72))

    items = [
        (
            "CPT 29888",
            "Arthroscopically aided ACL reconstruction\n(Arthroscopy suite, bio-interference screws, graft & surgeon fee)",
            "₹3,50,000",
        ),
        (
            "CPT 29881",
            "Arthroscopy, knee, surgical; with meniscectomy\n(Medial meniscus partial meniscectomy, consumables & OT charges)",
            "₹1,00,000",
        ),
    ]
    ry = t_top + 48
    for code, desc, cost in items:
        row_h = 125
        draw.rectangle([70, ry, w - 70, ry + row_h], outline=(150, 160, 160), width=1)
        draw.text((88, ry + 26), code, font=fonts["body_bold"], fill=(20, 35, 35))
        draw.multiline_text((235, ry + 18), desc, font=fonts["body"], fill=(35, 35, 40), spacing=6)
        draw.text((875, ry + 26), cost, font=fonts["body_bold"], fill=(20, 35, 35))
        ry += row_h

    # Summary Total
    draw.rectangle([520, ry + 25, w - 70, ry + 100], fill=(235, 245, 243), outline=(16, 78, 72), width=2)
    draw.text((545, ry + 47), "TOTAL SURGICAL ESTIMATE:", font=fonts["h2"], fill=(16, 78, 72))
    draw.text((865, ry + 47), "₹4,50,000", font=fonts["h2"], fill=(16, 78, 72))

    # Notes
    ny = ry + 145
    notes = (
        "Pre-Authorization Mandatory Notice:\n"
        "1. Both CPT 29888 and CPT 29881 require prior insurance authorization at least 72 hours prior to admission.\n"
        "2. Package includes 2-day hospital stay, anesthesia, OT consumables, and post-op bracing.\n"
        "3. Please attach MRI Knee Report confirming ACL and medial meniscus pathology."
    )
    draw.multiline_text((70, ny), notes, font=fonts["small"], fill=(60, 65, 70), spacing=10)

    draw.text(
        (70, h - 90),
        "Issued by: Billing & Pre-Auth Coordinator | Western India Orthopaedic Hospital, Mumbai",
        font=fonts["small"],
        fill=(90, 95, 100),
    )

    final_img = _add_crumpled_scan_effects(img, angle=0.8, seed=204)
    final_img.save(output_path, format="JPEG", quality=92)


def generate_aarav_mri_pdf(output_path: Path) -> None:
    """Create a formal Mumbai diagnostic center knee MRI radiology report PDF."""
    font_name = "Helvetica"
    bold_font = "Helvetica-Bold"
    arial_path = Path(r"C:\Windows\Fonts\arial.ttf")
    arial_bold_path = Path(r"C:\Windows\Fonts\arialbd.ttf")
    if arial_path.exists() and arial_bold_path.exists():
        pdfmetrics.registerFont(TTFont("ArialUni", str(arial_path)))
        pdfmetrics.registerFont(TTFont("ArialUniBold", str(arial_bold_path)))
        font_name = "ArialUni"
        bold_font = "ArialUniBold"

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CentreTitle",
        parent=styles["Heading1"],
        fontName=bold_font,
        fontSize=15,
        textColor=colors.HexColor("#123C69"),
        spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "Sub",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=9,
        textColor=colors.HexColor("#4A5568"),
        spaceAfter=10,
    )
    h2_style = ParagraphStyle(
        "SectionH2",
        parent=styles["Heading2"],
        fontName=bold_font,
        fontSize=11,
        textColor=colors.HexColor("#123C69"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "BodyTextCustom",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=10,
        leading=14,
        spaceAfter=6,
    )

    story = [
        Paragraph("BOMBAY ADVANCED IMAGING & DIAGNOSTICS CENTRE", title_style),
        Paragraph(
            "Dr. Annie Besant Road, Worli, Mumbai - 400018 | NABL Accredited MRI & Radiology Facility",
            sub_style,
        ),
    ]

    meta_data = [
        ["Patient Name:", "Aarav Sen", "Report Date:", "29-Nov-2026"],
        ["Age / Gender:", "36 Years / Male", "Study ID:", "BAIDC/MRI/2026-9931"],
        ["Referring Physician:", "Dr. Rohan Deshmukh (Orthopaedics)", "Modality:", "3.0 Tesla MRI - Right Knee"],
    ]
    meta_table = Table(meta_data, colWidths=[35 * mm, 55 * mm, 32 * mm, 52 * mm])
    meta_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("FONTNAME", (0, 0), (0, -1), bold_font),
                ("FONTNAME", (2, 0), (2, -1), bold_font),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F4F7FA")),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E0")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.extend([meta_table, Spacer(1, 8)])

    story.append(Paragraph("CLINICAL INDICATION", h2_style))
    story.append(
        Paragraph(
            "Acute twisting injury to the right knee following recreational badminton. Patient reports "
            "marked knee instability, giving-way episodes, and persistent medial joint line pain.",
            body_style,
        )
    )

    story.append(Paragraph("TECHNIQUE", h2_style))
    story.append(
        Paragraph(
            "Multiplanar, multisequence 3.0T MRI of the right knee performed using PD-FS, T1, and T2-weighted "
            "sequences in sagittal, coronal, and axial planes without intravenous contrast.",
            body_style,
        )
    )

    story.append(Paragraph("FINDINGS", h2_style))
    findings = [
        "<b>Anterior Cruciate Ligament (ACL):</b> Complete discontinuity and disruption of the mid-substance "
        "fibers of the anterior cruciate ligament with laxity, surrounding edema, and bone contusions along the "
        "lateral femoral condyle and posterolateral tibial plateau (pivot-shift pattern).",
        "<b>Medial Meniscus:</b> Oblique/horizontal hyperintense signal extending to the inferior articular "
        "surface of the posterior horn of the medial meniscus, consistent with a displaced medial meniscus tear.",
        "<b>Posterior Cruciate Ligament (PCL) & Collateral Ligaments:</b> PCL, MCL, and LCL complexes are intact.",
        "<b>Lateral Meniscus & Articular Cartilage:</b> Lateral meniscus demonstrates normal morphology. "
        "Moderate suprapatellar joint effusion noted.",
    ]
    for item in findings:
        story.append(Paragraph(f"• {item}", body_style))

    story.append(Paragraph("IMPRESSION", h2_style))
    story.append(
        Paragraph(
            "1. <b>Complete tear of the anterior cruciate ligament (ACL)</b> of the right knee.<br/>"
            "2. <b>Medial meniscus tear</b> involving the posterior horn.<br/>"
            "3. Moderate knee joint effusion with pivot-shift bone marrow edema.",
            body_style,
        )
    )
    story.append(Spacer(1, 14))
    story.append(
        Paragraph(
            "<b>Electronically Signed:</b> Dr. Meera Nair, MD (Radiodiagnosis) | Reg. No. MMC-2014-44109",
            sub_style,
        )
    )

    doc.build(story)


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "user_query.txt").write_text(USER_QUERY_TEXT, encoding="utf-8")
    generate_priya_pt_invoice(DATA_DIR / "priya_pt_invoice.png")
    generate_aarav_mri_pdf(DATA_DIR / "aarav_mri_report.pdf")
    generate_surgeon_estimate(DATA_DIR / "surgeon_estimate.jpg")
    print("Generated all mock files in data/:")
    for name in ("user_query.txt", "priya_pt_invoice.png", "aarav_mri_report.pdf", "surgeon_estimate.jpg"):
        p = DATA_DIR / name
        print(f" - {p} ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
