"""PowerPoint slide deck generator (out/pct_presentation.pptx) using python-pptx."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from pptx import Presentation
from pptx.util import Inches

from engine.model import ModelResult
from engine.params import (
    DISCLAIMER_TEXT,
    PARAMETER_SPECS,
    STATUS_MISSING,
    STATUS_SEARCH_SUMMARY,
    STATUS_TEAM_FILE,
)
from engine.presets import CLINICAL_STUDIES, PRESETS
from engine.sensitivity import BreakEvenAdherenceResult
from engine.validation import run_all_validations
from reports.pptx_helpers import (
    RED,
    add_bullets,
    add_header_footer,
    add_table,
    compute_preset_snapshot,
    fmt_break_even,
    fmt_money,
    fmt_test_price,
    neg_cost,
)


def build_presentation_bytes(
    tornado_png: Path | None = None,
    break_even_png: Path | None = None,
    chart_preset_label: str = "US ICU Cost Table A",
) -> bytes:
    """Build the 8-slide project presentation and return PPTX bytes."""
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # Slide 1: Title
    s1 = prs.slides.add_slide(blank)
    add_header_footer(
        s1,
        "PCT Health Economic Value Estimator",
        "Hospital budget tool comparing usual care vs procalcitonin-guided antibiotic stewardship",
        1,
    )
    add_bullets(
        s1,
        0.7,
        1.8,
        11.8,
        4.4,
        "Project Scope & Team Track",
        [
            "Goal: give lab directors, pharmacists, and physicians one transparent shared picture (input/Tab_1.txt, input/slides.txt).",
            "Team of 8: clinical evidence, costs, model, software.",
            "Architecture: pure-Python calculation engine (engine/) plus Streamlit prototype UI and batch deliverables (make.py).",
            "Traceability rule: every default comes from PARAMS.csv, input/, or params_traced.csv with exact source and status.",
            DISCLAIMER_TEXT,
        ],
        font_size=15,
    )

    # Slide 2: Clinical & Economic Problem
    s2 = prs.slides.add_slide(blank)
    add_header_footer(
        s2,
        "1. Why Lab Costs and Adherence Decide Hospital Value",
        "Clinical trials prove antibiotic reduction, while budget impact depends on silo splits and compliance",
        2,
    )
    add_bullets(
        s2,
        0.6,
        1.6,
        5.8,
        4.9,
        "Department Silo Problem",
        [
            "Laboratory pays upfront for PCT testing (5 tests/pt in Mewes 2019: $248.30 in Table A, $479.05 in Table B).",
            "Pharmacy sees direct antibiotic cash savings ($114.26/pt in SAPS base case) and avoided C. difficile cost.",
            "Wards see bed-day capacity only if length of stay drops, which fixed DRG payments do not turn into automatic cash.",
            "Separating direct variable cash from bed-day accounting prevents misleading hospital ROI claims.",
        ],
    )
    add_bullets(
        s2,
        6.8,
        1.6,
        5.8,
        4.9,
        "Clinical Evidence & Adherence",
        [
            "SAPS 2016 (1,546 ICU pts): 7.0 to 5.0 abx days (-2.0d) at 53% 48h adherence (input/us_cost_task_2_midterm.txt).",
            "ADAPT-Sepsis 2025 (2,760 UK ICU pts): 10.7 to 9.8 abx days (-0.88d); length of stay neutral.",
            "ProHOSP 2009 (1,359 LRTI pts): -3.0 abx days at 90.8% adherence (input/MEWES_paper.txt).",
            "ProACT 2018 (1,656 US pts): -0.05 abx days (p=0.87) at 64.8% adherence; Malley 2023 found >=84% needed in ProACT.",
        ],
        heading_color=RED,
    )

    # Slide 3: Model Guardrails
    s3 = prs.slides.add_slide(blank)
    add_header_footer(
        s3,
        "2. Patient-Pathway Model & Economic Guardrails",
        "Built in pure Python (engine/model.py) so calculations stay auditable and independent of the UI",
        3,
    )
    add_bullets(
        s3,
        0.6,
        1.6,
        5.9,
        4.9,
        "Pathway Formulas",
        [
            "Usual arm: ICU days, ward days, antibiotic days, CDI probability, and optional AMR probability.",
            "PCT arm: adds PCT tests and scales reference reductions once by k = A / A_ref (locked at 1.0x if A_ref missing).",
            "Direct cash net saving = pharmacy drug saving + avoided CDI + avoided AMR - PCT test cost.",
            "Total net difference = direct cash net saving + bed-day accounting value.",
        ],
    )
    add_bullets(
        s3,
        6.8,
        1.6,
        5.9,
        4.9,
        "Double-Count Prevention",
        [
            "Stay switch defaults to Off (0.0 days, RCT consensus); Balk 2017 and Mewes 2019 stay modes are explicit switches.",
            "CDI stay guard: when positive stay reduction is active, CDI savings pause automatically so extra days are not counted twice.",
            "AMR stays inactive until a hospital enters a verified local baseline risk and reduction (blank in PARAMS.csv).",
            "German EUR unit costs stay blank rather than guessed or silently converted from USD.",
        ],
    )

    # Slide 4: Open Team Choices Table
    s4 = prs.slides.add_slide(blank)
    add_header_footer(
        s4,
        "3. Open Team Choices Exposed as Labelled Presets",
        "Country, setting, cost table, study anchor, and stay assumption belong to the student team",
        4,
    )
    preset_rows: list[list[str]] = []
    snapshots: dict[str, tuple[ModelResult, BreakEvenAdherenceResult, float | None]] = {}
    for pid, preset in PRESETS.items():
        res, be_adh, be_price = compute_preset_snapshot(pid)
        snapshots[pid] = (res, be_adh, be_price)
        be_str = fmt_break_even(be_adh)
        preset_rows.append(
            [
                pid,
                f"{preset.country} / {preset.setting}",
                preset.price_year,
                CLINICAL_STUDIES[preset.default_study_id].study_id,
                fmt_money(res.department.direct_cash_net_saving, res.currency),
                fmt_money(res.department.total_net_cost_difference, res.currency),
                be_str,
            ]
        )
    add_table(
        s4,
        0.5,
        1.6,
        12.3,
        4.3,
        ["Preset ID", "Country & Setting", "Price Year", "Default Study", "Direct Cash / pt", "Total Net / pt", "Break-Even Adh."],
        preset_rows,
        font_size=10,
    )
    add_bullets(
        s4,
        0.6,
        6.05,
        12.1,
        0.9,
        "Recommendation",
        [
            "Use us_icu_cost_a (2017 USD, SAPS 2016, stay Off) as the base preset, with us_icu_cost_b (Slide 3) and de_icu_gdrg ready to toggle.",
        ],
        font_size=11,
    )

    # Slide 5: Base Case & Cost Table A vs B
    s5 = prs.slides.add_slide(blank)
    add_header_footer(
        s5,
        "4. Base Case Results: Cost Table A (2017) vs Cost Table B (Slide 3)",
        "Adult ICU sepsis with SAPS 2016 (-2.0 abx days at 53% adherence) and length-of-stay switch Off",
        5,
    )
    res_a, be_a, price_a = snapshots["us_icu_cost_a"]
    res_b, be_b, price_b = snapshots["us_icu_cost_b"]
    comp_rows = [
        [
            "PCT lab test cost (5 tests)",
            fmt_money(neg_cost(res_a.department.lab_cost), "USD"),
            fmt_money(neg_cost(res_b.department.lab_cost), "USD"),
        ],
        [
            "Pharmacy antibiotic cash saving",
            fmt_money(res_a.department.pharmacy_cash_saving, "USD"),
            fmt_money(res_b.department.pharmacy_cash_saving, "USD"),
        ],
        [
            "Avoided C. difficile cash saving",
            fmt_money(res_a.department.cdi_cash_saving, "USD"),
            fmt_money(res_b.department.cdi_cash_saving, "USD"),
        ],
        [
            "Bed-day accounting value (stay Off)",
            fmt_money(res_a.department.bed_day_accounting_value, "USD"),
            fmt_money(res_b.department.bed_day_accounting_value, "USD"),
        ],
        [
            "Direct cash net saving / patient",
            fmt_money(res_a.department.direct_cash_net_saving, "USD"),
            fmt_money(res_b.department.direct_cash_net_saving, "USD"),
        ],
        [
            "Break-even adherence / max test price",
            f"{fmt_break_even(be_a)} / {fmt_test_price(price_a, 'USD', res_a.cost_ready)}",
            f"{fmt_break_even(be_b)} / {fmt_test_price(price_b, 'USD', res_b.cost_ready)}",
        ],
    ]
    add_table(
        s5,
        0.6,
        1.65,
        12.1,
        4.2,
        ["Budget Component", "Cost Table A (Task 2, 2017 USD)", "Cost Table B (Slide 3, 2019 USD)"],
        comp_rows,
        font_size=11,
    )
    add_bullets(
        s5,
        0.6,
        6.0,
        12.1,
        0.9,
        "Key Takeaway",
        [
            (
                f"Cost Table A breaks even at {fmt_break_even(be_a)} adherence ({fmt_money(res_a.department.direct_cash_net_saving, 'USD')}/pt); "
                f"Cost Table B yields {fmt_money(res_b.department.direct_cash_net_saving, 'USD')}/pt at 53% adherence and needs {fmt_break_even(be_b)} adherence."
            ),
        ],
        font_size=11,
    )

    # Slide 6: Charts (Tornado + Break-Even)
    s6 = prs.slides.add_slide(blank)
    add_header_footer(
        s6,
        "5. What Drives Value: Sensitivity & Break-Even Adherence",
        f"Generated directly from engine/sensitivity.py for {chart_preset_label}",
        6,
    )
    if tornado_png and tornado_png.exists():
        s6.shapes.add_picture(str(tornado_png), Inches(0.45), Inches(1.55), width=Inches(6.15))
    else:
        add_bullets(s6, 0.5, 1.8, 6.0, 4.0, "Tornado Chart", ["Run make.py to generate tornado PNG."])
    if break_even_png and break_even_png.exists():
        s6.shapes.add_picture(str(break_even_png), Inches(6.75), Inches(1.55), width=Inches(6.15))
    else:
        add_bullets(s6, 6.8, 1.8, 6.0, 4.0, "Break-Even Chart", ["Run make.py to generate break-even PNG."])

    # Slide 7: Published Validation
    s7 = prs.slides.add_slide(blank)
    add_header_footer(
        s7,
        "6. Validation Against Published Studies (Honest Gaps)",
        "Engine reproduces published stay savings using team costs and lists exact missing inputs",
        7,
    )
    validations = run_all_validations()
    val_rows: list[list[str]] = []
    for item in validations:
        stay_pub = "N/A" if item.published_stay_saving is None else f"${item.published_stay_saving:,.2f}"
        stay_gap = "N/A" if item.stay_gap_pct is None else f"{item.stay_gap_pct:.2f}%"
        val_rows.append(
            [
                item.study_name,
                f"${item.engine_stay_saving:,.2f}",
                stay_pub,
                stay_gap,
                f"${item.engine_total_saving:,.2f}",
                f"${item.published_total_saving:,.2f}",
                f"{item.total_gap_pct:.2f}%",
            ]
        )
    add_table(
        s7,
        0.5,
        1.65,
        12.3,
        2.3,
        ["Benchmark Study", "Engine Stay", "Published Stay", "Stay Gap", "Engine Total", "Published Total", "Total Gap"],
        val_rows,
        font_size=10,
    )
    mewes_v, balk_v = validations[0], validations[1]
    add_bullets(
        s7,
        0.6,
        4.2,
        12.1,
        2.6,
        "Exact Missing Inputs Explaining Total Gaps (No Fake Calibration)",
        [
            f"Mewes 2019 sepsis: ${mewes_v.engine_stay_saving:,.2f} exact stay match; remaining ${mewes_v.total_gap_abs:,.2f} gap is mechanical ventilation, blood cultures, non-stay CDI, and AMR.",
            f"Balk 2017 ICU: ${balk_v.engine_total_saving:,.2f} vs ${balk_v.published_total_saving:,.2f} Premier cost-to-charge totals (gap ${balk_v.total_gap_abs:,.2f}: overhead and lab charges outside drug-only unit prices).",
        ],
        font_size=12,
    )

    # Slide 8: Traceability, Limits & Next Steps
    s8 = prs.slides.add_slide(blank)
    n_total = len(PARAMETER_SPECS)
    add_header_footer(
        s8,
        "7. Data Traceability, Limits & Next Steps",
        f"All {n_total} parameters audited for source and status before presentation",
        8,
    )
    n_team = sum(1 for p in PARAMETER_SPECS if p.status == STATUS_TEAM_FILE)
    n_search = sum(1 for p in PARAMETER_SPECS if p.status == STATUS_SEARCH_SUMMARY)
    n_missing = sum(1 for p in PARAMETER_SPECS if p.status == STATUS_MISSING)
    add_bullets(
        s8,
        0.6,
        1.6,
        5.9,
        4.9,
        "Parameter Audit & Model Limits",
        [
            f"{n_total} parameters: {n_team} seen in team files, {n_search} seen in search summary only, {n_missing} open hospital/missing inputs.",
            "Linear adherence scaling k = A / A_ref may overstate savings below 84% adherence (Malley 2023).",
            "Randomized trials show 0.0 stay days saved; bed-day savings are accounting capacity under DRGs.",
            "No silent EUR unit costs or invented AMR rates.",
        ],
    )
    add_bullets(
        s8,
        6.8,
        1.6,
        5.9,
        4.9,
        "Open Team Decisions & Next Steps",
        [
            "Confirm Germany G-DRG vs US presentation focus and Cost Table A vs Cost Table B.",
            "Obtain local hospital annual patient count and contracted PCT test price from the industry partner or the hospital lab.",
            "Collect feedback from 5 target users (lab directors, pharmacists, physicians) after the demo.",
            "Optional Phase 2: React + FastAPI wrapper around the existing pure-Python engine/.",
        ],
    )

    buf = BytesIO()
    prs.save(buf)
    buf.seek(0)
    return buf.getvalue()


def write_presentation_pptx(
    output_path: Path,
    tornado_png: Path | None = None,
    break_even_png: Path | None = None,
    chart_preset_label: str = "US ICU Cost Table A",
) -> Path:
    """Write the PowerPoint slide deck to disk and return the path."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(
        build_presentation_bytes(
            tornado_png=tornado_png,
            break_even_png=break_even_png,
            chart_preset_label=chart_preset_label,
        )
    )
    return output_path
