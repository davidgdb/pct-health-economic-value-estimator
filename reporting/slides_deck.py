"""Slide deck (.pptx) builder using live engine runs.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from engine.params import (
    DISCLAIMER,
    STATUS_NO_SOURCE,
    STATUS_SEARCH_ONLY,
    STATUS_TEAM_FILE,
)
from engine.presets import COST_TABLES, OPEN_CHOICES_SUMMARY
from engine.validation import ValidationReport
from reporting.handover_doc import (
    clean_deck_pct,
    fmt_deck_money,
    live_preset_rows,
    live_stay_switch_rows,
    write_handover_docx,
)

NAVY = RGBColor(0x0F, 0x17, 0x2A)
SLATE = RGBColor(0x33, 0x41, 0x55)
HEADER_BG = RGBColor(0x1E, 0x3A, 0x5F)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
ROW_ALT = RGBColor(0xF8, 0xFA, 0xFC)


def _add_slide_header(slide, title: str, subtitle: str) -> None:
    box = slide.shapes.add_textbox(Inches(0.55), Inches(0.32), Inches(12.2), Inches(0.95))
    tf = box.text_frame
    tf.word_wrap = True
    p0 = tf.paragraphs[0]
    p0.text = title
    p0.font.name = "Calibri"
    p0.font.size = Pt(23)
    p0.font.bold = True
    p0.font.color.rgb = NAVY
    p1 = tf.add_paragraph()
    p1.text = subtitle
    p1.font.name = "Calibri"
    p1.font.size = Pt(12)
    p1.font.color.rgb = SLATE


def _add_bullets(slide, items: list[str], top: float = 1.45, height: float = 5.3, font_pt: int = 14) -> None:
    box = slide.shapes.add_textbox(Inches(0.65), Inches(top), Inches(12.0), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    for idx, line in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.text = f"* {line}"
        p.font.name = "Calibri"
        p.font.size = Pt(font_pt)
        p.font.color.rgb = NAVY
        p.space_after = Pt(8)
        p.alignment = PP_ALIGN.LEFT


def _add_pptx_table(
    slide,
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[float],
    top: float = 1.45,
    height: float = 4.9,
    font_pt: int = 9,
) -> None:
    total_w = sum(col_widths)
    shape = slide.shapes.add_table(
        len(rows) + 1, len(headers), Inches(0.55), Inches(top), Inches(total_w), Inches(height)
    )
    tbl = shape.table
    for c_idx, w in enumerate(col_widths):
        tbl.columns[c_idx].width = Inches(w)

    for c_idx, h_text in enumerate(headers):
        cell = tbl.cell(0, c_idx)
        cell.text = h_text
        cell.fill.solid()
        cell.fill.fore_color.rgb = HEADER_BG
        for para in cell.text_frame.paragraphs:
            para.font.name = "Calibri"
            para.font.size = Pt(font_pt)
            para.font.bold = True
            para.font.color.rgb = WHITE

    for r_idx, row in enumerate(rows, start=1):
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            cell.text = val
            cell.fill.solid()
            cell.fill.fore_color.rgb = ROW_ALT if r_idx % 2 == 1 else WHITE
            for para in cell.text_frame.paragraphs:
                para.font.name = "Calibri"
                para.font.size = Pt(font_pt)
                para.font.color.rgb = NAVY


def write_slides_pptx(path: Path, report: ValidationReport) -> None:
    """Write an 8-slide 16:9 .pptx summary deck with live engine outputs."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    s1 = prs.slides.add_slide(blank)
    _add_slide_header(
        s1,
        "PCT-Guided Antibiotic Stewardship Value Estimator",
        "Transparent Hospital Health-Economic Model & Team Handover Deck",
    )
    _add_bullets(s1, [
        "Compares Usual Care vs Serial Procalcitonin (PCT) Stewardship per patient and per hospital year.",
        "Traces all 22 model parameters to PARAMS.csv and team files with explicit source status.",
        f"Three strict status tags: '{STATUS_TEAM_FILE}', '{STATUS_SEARCH_ONLY}', and '{STATUS_NO_SOURCE}'.",
        "Separates Full Accounting Cost Difference from Direct Variable Cash Savings and Physical Freed Bed-Days.",
        "Never invents missing hospital cohort sizes, German EUR tariffs, or unrecorded validation inputs.",
    ])

    s2 = prs.slides.add_slide(blank)
    _add_slide_header(
        s2,
        "Why Hospitals Debate PCT: The Siloed Budget Problem",
        "Upfront laboratory spend vs downstream pharmacy, C. difficile, and bed-capacity value",
    )
    _add_bullets(s2, [
        "Laboratory budget pays upfront for serial PCT tests: 5.0 tests * $49.66 = $248.30/patient in Cost Table A (us_cost_task_2_midterm.txt, seen in team file) or 5.0 * $95.81 = $479.05 in Cost Table B (slides.txt Slide 3, seen in team file).",
        "Pharmacy and clinical budgets capture variable savings from fewer antibiotic days (SAPS 2016: -2.0d at 53% adherence, seen in team file / seen in search summary only) and lower C. difficile risk (Broyles 2017: 2.5% to 0.9%, seen in search summary only).",
        "Under fixed DRG case payment (such as German G-DRG in Tab_1.txt), shorter ICU or ward stays free physical bed capacity for waiting patients rather than returning immediate cash.",
        "Showing Direct Variable Cash Net next to Full Accounting Net resolves cross-department conflict honestly.",
    ], font_pt=13)

    s3 = prs.slides.add_slide(blank)
    _add_slide_header(
        s3,
        "Five Open Team Modeling Choices Kept as Live Switches",
        "Every unresolved team option is preserved by source file rather than hidden",
    )
    choice_rows = [[c["choice"], c["options"], c["recommendation"]] for c in OPEN_CHOICES_SUMMARY]
    _add_pptx_table(
        s3,
        ["Open Choice", "Options in Team Files", "Recommended Monday Demo Default"],
        choice_rows,
        [2.4, 5.0, 4.8],
        height=5.2,
        font_pt=8,
    )

    s4 = prs.slides.add_slide(blank)
    _add_slide_header(
        s4,
        "Unit Cost Tables: Cost Table A vs B and US vs Germany G-DRG",
        "Exact unit costs and trace statuses from engine.presets.COST_TABLES",
    )
    ct_rows: list[list[str]] = []
    for ct_id in ("cost_table_a_task2", "cost_table_b_slide3", "cost_table_a_cpi2025", "germany_drg_eur_empty"):
        spec = COST_TABLES[ct_id]
        costs = spec["costs"]
        if not isinstance(costs, dict):
            raise TypeError(f"Expected dict for COST_TABLES[{ct_id!r}]['costs']")
        cur = str(spec["currency"])
        cpi_mult = (580.5 / 475.3) if spec["apply_cpi_2025"] else 1.0
        cpi_note = " (x1.221 CPI applied in engine)" if spec["apply_cpi_2025"] else ""
        ct_rows.append([
            f"{spec['label']}{cpi_note}",
            str(spec["source_file"]),
            str(spec["status"]),
            "Empty (enter EUR)" if costs["cost_icu_day"] is None else fmt_deck_money(float(costs["cost_icu_day"]) * cpi_mult, cur),
            "Empty (enter EUR)" if costs["cost_ward_day"] is None else fmt_deck_money(float(costs["cost_ward_day"]) * cpi_mult, cur),
            "Empty (enter EUR)" if costs["cost_abx_day"] is None else fmt_deck_money(float(costs["cost_abx_day"]) * cpi_mult, cur),
            "Empty (enter EUR)" if costs["cost_pct_test"] is None else fmt_deck_money(float(costs["cost_pct_test"]) * cpi_mult, cur),
            "Empty (enter EUR)" if costs["cost_cdi_case"] is None else fmt_deck_money(float(costs["cost_cdi_case"]) * cpi_mult, cur),
        ])
    _add_pptx_table(
        s4,
        ["Cost Table", "Source File", "Status", "ICU/day", "Ward/day", "ABX/day", "PCT/test", "CDI/case"],
        ct_rows,
        [3.1, 1.8, 1.5, 1.15, 1.15, 1.1, 1.1, 1.3],
        height=4.4,
        font_pt=8,
    )

    s5 = prs.slides.add_slide(blank)
    _add_slide_header(
        s5,
        "Live Scenario Preset Results (Default Stay Switch = Off)",
        "Computed live via load_preset, run_model, and compute_break_even_summary",
    )
    _add_pptx_table(
        s5,
        ["Preset Label", "Source File", "Status", "PCT Spend/pt", "Direct Cash Net/pt", "Full Net/pt", "Break-Even (Adh | Price)"],
        live_preset_rows(),
        [3.0, 1.9, 1.5, 1.2, 1.4, 1.3, 1.9],
        height=4.8,
        font_pt=8,
    )

    s6 = prs.slides.add_slide(blank)
    _add_slide_header(
        s6,
        "Length-of-Stay Switch Impact & CDI Double-Count Guard",
        "RCT consensus (0.0d) vs Balk 2017 observational vs Mewes 2019 published model",
    )
    _add_pptx_table(
        s6,
        ["Scenario", "Stay Mode", "Source & Status", "Freed Bed-Days/pt", "CDI Guard", "Direct Cash Net/pt", "Full Accounting Net/pt"],
        live_stay_switch_rows(),
        [2.2, 1.3, 3.0, 1.6, 1.4, 1.3, 1.4],
        height=4.8,
        font_pt=8,
    )

    s7 = prs.slides.add_slide(blank)
    _add_slide_header(
        s7,
        "Validation Against Mewes et al. (2019) & MODEL.md Hand Check",
        "Exact stay-saving match (0.00% gap) and transparent -31.13% gap on incomplete total inputs",
    )
    val_rows = [
        [
            chk.label,
            fmt_deck_money(chk.engine_value, "USD", signed=chk.engine_value < 100),
            fmt_deck_money(chk.target_value, "USD", signed=chk.target_value < 100),
            f"{fmt_deck_money(chk.gap_dollars, 'USD', signed=True)} ({clean_deck_pct(chk.gap_percent)})",
            chk.source,
            chk.status,
        ]
        for chk in (report.stay_saving_check, report.total_saving_check, report.hand_worked_base_check)
    ]
    _add_pptx_table(
        s7,
        ["Validation Check", "Engine", "Published / Target", "Gap ($ and %)", "Source", "Status"],
        val_rows,
        [3.1, 1.3, 1.5, 1.9, 2.7, 1.7],
        top=1.45,
        height=2.8,
        font_pt=8,
    )
    _add_bullets(s7, [
        "Missing from team notes for full Mewes $11,310.57 rebuild: mechanical ventilation days/cost, blood culture sets/cost, sepsis-specific CDI and AMR rates, and numeric adherence.",
        "We report the -$3,521.06 (-31.13%) partial total gap openly instead of inventing parameters.",
    ], top=4.65, height=2.2, font_pt=12)

    s8 = prs.slides.add_slide(blank)
    _add_slide_header(
        s8,
        "Limitations, Verification Checklist & Governance",
        "Items to confirm before finalizing primary sources",
    )
    _add_bullets(s8, [
        f"Verify parameters tagged '{STATUS_SEARCH_ONLY}' against primary PDFs: SAPS 53% adherence, Broyles 2017 CDI drop (2.5% to 0.9%), Nelson 2021 AMR cost ($30,998), and BLS CPI indices (475.3 and 580.5).",
        f"Fields tagged '{STATUS_NO_SOURCE}' start empty: hospital annual eligible patients (N), standalone ICU AMR probabilities, and all 6 German G-DRG EUR unit tariffs.",
        "Adherence scaling k = A / A_ref is applied once and capped at baseline resource use; Malley 2023 (seen in team file) flags low adherence below 84%.",
        "C. difficile stay guard pauses the $11,287.72 CDI cost saving whenever ICU or ward stay reduction is active so hospital bed-days are not counted twice.",
    ], top=1.45, height=4.5, font_pt=13)
    disc_box = s8.shapes.add_textbox(Inches(0.65), Inches(6.55), Inches(12.0), Inches(0.55))
    dp = disc_box.text_frame.paragraphs[0]
    dp.text = DISCLAIMER
    dp.font.name = "Calibri"
    dp.font.size = Pt(11)
    dp.font.italic = True
    dp.font.color.rgb = SLATE

    prs.save(str(out_path))


__all__ = ["write_handover_docx", "write_slides_pptx"]
