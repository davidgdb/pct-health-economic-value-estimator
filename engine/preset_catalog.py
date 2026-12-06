"""Open-choice catalogs for stay modes, cost tables, study anchors, and team options.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

from engine.params import (
    STATUS_NO_SOURCE,
    STATUS_SEARCH_ONLY,
    STATUS_TEAM_FILE,
)

STAY_MODES: dict[str, dict[str, str]] = {
    "off": {
        "label": "Off: 0.0 ICU and 0.0 ward days (RCT consensus - MEWES_paper.txt, us_cost_task_2_midterm.txt)",
        "source": "input/MEWES_paper.txt & input/us_cost_task_2_midterm.txt",
        "status": STATUS_TEAM_FILE,
    },
    "conservative": {
        "label": "Conservative: 0.2 ICU and 0.9 derived ward days (Balk 2017 - us_cost_task_2_midterm.txt)",
        "source": "input/us_cost_task_2_midterm.txt#L30-32 (Balk 2017 US hospital cohort)",
        "status": STATUS_TEAM_FILE,
    },
    "published_model": {
        "label": "As in published model: 3.6 ICU and 0.7 ward days (Mewes 2019 - us_cost_task_2_midterm.txt)",
        "source": "input/us_cost_task_2_midterm.txt#L34-36,L43 (Mewes 2019 sepsis)",
        "status": STATUS_TEAM_FILE,
    },
}

COST_TABLES: dict[str, dict[str, object]] = {
    "cost_table_a_task2": {
        "label": "Cost Table A: Mewes 2019 in 2017 USD (us_cost_task_2_midterm.txt; optional AMR from cost.jsonl)",
        "source_file": "input/us_cost_task_2_midterm.txt (5 core costs) & cost.jsonl#21 (optional AMR)",
        "status": STATUS_SEARCH_ONLY,
        "currency": "USD",
        "apply_cpi_2025": False,
        "costs": {
            "cost_icu_day": 1893.15,
            "cost_ward_day": 1270.58,
            "cost_abx_day": 57.13,
            "cost_pct_test": 49.66,
            "cost_cdi_case": 11287.72,
            "cost_amr_case": 30998.00,
        },
    },
    "cost_table_b_slide3": {
        "label": "Cost Table B: Slide 3 Hospital USD (slides.txt Slide 3; 2019 USD year in cost.jsonl)",
        "source_file": "input/slides.txt (Slide 3), cost.jsonl#2,6,8,15 (2019 USD year) & cost.jsonl#21 (optional AMR)",
        "status": STATUS_SEARCH_ONLY,
        "currency": "USD",
        "apply_cpi_2025": False,
        "costs": {
            "cost_icu_day": 1944.06,
            "cost_ward_day": 1304.75,
            "cost_abx_day": 174.02,
            "cost_pct_test": 95.81,
            "cost_cdi_case": 3909.25,
            "cost_amr_case": 30998.00,
        },
    },
    "cost_table_a_cpi2025": {
        "label": "Cost Table A + 2025 BLS Medical Care CPI x1.221 (PARAMS.csv / us_cost_task_2_midterm.txt)",
        "source_file": "PARAMS.csv & input/us_cost_task_2_midterm.txt",
        "status": STATUS_SEARCH_ONLY,
        "currency": "USD",
        "apply_cpi_2025": True,
        "costs": {
            "cost_icu_day": 1893.15,
            "cost_ward_day": 1270.58,
            "cost_abx_day": 57.13,
            "cost_pct_test": 49.66,
            "cost_cdi_case": 11287.72,
            "cost_amr_case": 30998.00,
        },
    },
    "germany_drg_eur_empty": {
        "label": "Germany G-DRG in EUR: empty tariff template (Tab_1.txt - enter local EUR costs)",
        "source_file": "input/Tab_1.txt",
        "status": STATUS_NO_SOURCE,
        "currency": "EUR",
        "apply_cpi_2025": False,
        "costs": {
            "cost_icu_day": None,
            "cost_ward_day": None,
            "cost_abx_day": None,
            "cost_pct_test": None,
            "cost_cdi_case": None,
            "cost_amr_case": None,
        },
    },
}

STUDY_ANCHORS: dict[str, dict[str, object]] = {
    "saps_2016": {
        "label": "SAPS 2016 ICU RCT: 7.0 to 5.0d ABX, 53% adherence (us_cost_task_2_midterm.txt + PARAMS.csv)",
        "source": "input/us_cost_task_2_midterm.txt#L19-20 & PARAMS.csv",
        "status": STATUS_SEARCH_ONLY,
        "abx_days_usual": 7.0,
        "delta_abx_days_ref": 2.0,
        "adherence_ref": 0.53,
        "adherence_hospital": 0.53,
        "adherence_locked": False,
    },
    "adapt_sepsis_2025": {
        "label": "ADAPT-Sepsis 2025 ICU RCT: 10.7 to 9.8d ABX, -0.88d, locked 1.0x (us_cost_task_2_midterm.txt)",
        "source": "input/us_cost_task_2_midterm.txt#L25-26",
        "status": STATUS_TEAM_FILE,
        "abx_days_usual": 10.7,
        "delta_abx_days_ref": 0.88,
        "adherence_ref": None,
        "adherence_hospital": None,
        "adherence_locked": True,
    },
    "schuetz_2018": {
        "label": "Schuetz 2018 26-RCT Meta-Analysis: 8.1 to 5.7d ABX, -2.4d, locked 1.0x (MEWES_paper.txt)",
        "source": "input/MEWES_paper.txt#L30-36 & input/us_cost_task_2_midterm.txt#L14-15",
        "status": STATUS_TEAM_FILE,
        "abx_days_usual": 8.1,
        "delta_abx_days_ref": 2.4,
        "adherence_ref": None,
        "adherence_hospital": None,
        "adherence_locked": True,
    },
    "prohosp_2009": {
        "label": "ProHOSP 2009 LRTI RCT: 8.7 to 5.7d ABX, -3.0d at 90.8% adherence (MEWES_paper.txt)",
        "source": "input/MEWES_paper.txt#L15-20 (pre-2016 trial)",
        "status": STATUS_TEAM_FILE,
        "abx_days_usual": 8.7,
        "delta_abx_days_ref": 3.0,
        "adherence_ref": 0.908,
        "adherence_hospital": 0.908,
        "adherence_locked": False,
    },
    "proact_2018": {
        "label": "ProACT 2018 US LRTI RCT: 4.3 to 4.2d ABX, -0.05d at 64.8% adherence (MEWES_paper.txt)",
        "source": "input/MEWES_paper.txt#L68-75 & input/us_cost_task_2_midterm.txt#L22-23",
        "status": STATUS_TEAM_FILE,
        "abx_days_usual": 4.3,
        "delta_abx_days_ref": 0.05,
        "adherence_ref": 0.648,
        "adherence_hospital": 0.648,
        "adherence_locked": False,
    },
    "prorata_2010": {
        "label": "ProRATA 2010 ICU Sepsis RCT: 9.9 to 6.6d ABX, -3.3d, locked 1.0x (MEWES_paper.txt)",
        "source": "input/MEWES_paper.txt#L49-59 (Bouadma et al. 2010, Lancet; pre-2016 trial)",
        "status": STATUS_TEAM_FILE,
        "abx_days_usual": 9.9,
        "delta_abx_days_ref": 3.3,
        "adherence_ref": None,
        "adherence_hospital": None,
        "adherence_locked": True,
    },
    "mewes_2019": {
        "label": "Mewes 2019 US Sepsis Model: 13.37 to 7.54d ABX, -5.83d, locked 1.0x (us_cost_task_2_midterm.txt)",
        "source": "input/MEWES_paper.txt#L80-86 & input/us_cost_task_2_midterm.txt#L34-35",
        "status": STATUS_TEAM_FILE,
        "abx_days_usual": 13.37,
        "delta_abx_days_ref": 5.83,
        "adherence_ref": None,
        "adherence_hospital": None,
        "adherence_locked": True,
    },
}

SLIDE3_META_OVERRIDES: dict[str, dict[str, str]] = {
    "cost_icu_day": {
        "source": "input/slides.txt#L65 (Slide 3 cohort; 2019 USD year in cost.jsonl#6 search summary)",
        "status": STATUS_TEAM_FILE,
        "unit": "USD/day (Slide 3 / 2019)",
    },
    "cost_ward_day": {
        "source": "input/slides.txt#L69 (Slide 3 cohort; 2019 USD year in cost.jsonl#2 search summary)",
        "status": STATUS_TEAM_FILE,
        "unit": "USD/day (Slide 3 / 2019)",
    },
    "cost_abx_day": {
        "source": "input/slides.txt#L77 (Slide 3 cohort; 2019 USD year in cost.jsonl#8 search summary)",
        "status": STATUS_TEAM_FILE,
        "unit": "USD/day (Slide 3 / 2019)",
    },
    "cost_pct_test": {
        "source": "input/slides.txt#L73 (Slide 3 cohort; 2019 USD year in cost.jsonl#15 search summary)",
        "status": STATUS_TEAM_FILE,
        "unit": "USD/test (Slide 3 / 2019)",
    },
    "cost_cdi_case": {
        "source": "input/slides.txt#L81 (Slide 3 attributable CDI cost)",
        "status": STATUS_TEAM_FILE,
        "unit": "USD/case (Slide 3)",
    },
}

WARD_LRTI_META_OVERRIDES: dict[str, dict[str, str]] = {
    "icu_days_usual": {
        "source": "General ward LRTI pathway (0.0 ICU days)",
        "status": STATUS_TEAM_FILE,
        "unit": "days/patient",
    },
    "ward_days_usual": {
        "source": "input/MEWES_paper.txt#L73 (ProACT control hospital LOS 4.7d)",
        "status": STATUS_TEAM_FILE,
        "unit": "days/patient",
    },
    "abx_days_usual": {
        "source": "input/us_cost_task_2_midterm.txt#L14 (Schuetz 2018 usual 8.1d)",
        "status": STATUS_TEAM_FILE,
        "unit": "days/patient",
    },
    "delta_abx_days_ref": {
        "source": "input/us_cost_task_2_midterm.txt#L15 (Schuetz 2018 -2.4d)",
        "status": STATUS_TEAM_FILE,
        "unit": "days/patient",
    },
    "adherence_ref": {
        "source": "Schuetz 2018 reports 44% to 100% range without single pooled A_ref (locked 1.0x)",
        "status": STATUS_NO_SOURCE,
        "unit": "proportion",
    },
    "adherence_hospital": {
        "source": "Locked at 1.0x Schuetz 2018 trial effect unless custom A_ref is supplied",
        "status": STATUS_NO_SOURCE,
        "unit": "proportion",
    },
}

OPEN_CHOICES_SUMMARY: list[dict[str, str]] = [
    {
        "choice": "1. Country, care setting, and payment scope",
        "options": (
            "Option A: US ICU sepsis (us_cost_task_2_midterm.txt); "
            "Option B: Germany ICU under G-DRG in EUR (Tab_1.txt); "
            "Option C: US non-ICU ward LRTI (MEWES_paper.txt)"
        ),
        "recommendation": (
            "Recommend Option A for Monday's demo because all 6 sourced unit-cost defaults in PARAMS.csv are in USD "
            "(alongside 2 US CPI indices and 11 clinical defaults), while keeping US Ward LRTI and Germany G-DRG one click away."
        ),
    },
    {
        "choice": "2. US unit-cost table (Cost Table A vs Cost Table B)",
        "options": (
            "Cost Table A: Mewes 2019 in 2017 USD ($57.13 ABX, $49.66 PCT, $11,287.72 CDI, us_cost_task_2_midterm.txt); "
            "Cost Table B: Slide 3 Hospital USD ($174.02 ABX, $95.81 PCT, $3,909.25 CDI, slides.txt Slide 3)"
        ),
        "recommendation": (
            "Recommend Cost Table A as consistent single-year base (+$46.56/pt) and show Cost Table B (-$68.46/pt) "
            "plus the 2025 BLS CPI bridge (x1.221) as presets until primary PDFs are verified."
        ),
    },
    {
        "choice": "3. Default clinical trial anchor",
        "options": (
            "SAPS 2016 (-2.0d median ABX at 53% adherence); ADAPT-Sepsis 2025 (-0.88d mean ABX); "
            "Schuetz 2018 (-2.4d across 26 RCTs); ProRATA 2010 (-3.3d ICU sepsis ABX); "
            "ProHOSP 2009 (-3.0d at 90.8% adherence); ProACT 2018 (-0.05d at 64.8% adherence)"
        ),
        "recommendation": (
            "Recommend SAPS 2016 for ICU demonstration because it reports both antibiotic reduction and 48h adherence, "
            "and show ADAPT-Sepsis 2025 alongside it."
        ),
    },
    {
        "choice": "4. Length-of-stay reduction switch",
        "options": (
            "Off (0.0d RCT consensus); Conservative observational (Balk 2017: 0.2 ICU + 0.9 derived ward days); "
            "Published model (Mewes 2019: 3.6 ICU + 0.7 ward days)"
        ),
        "recommendation": (
            "Recommend Off (0.0d) by default because randomized trials found no significant stay reduction, "
            "using the switch live to show how bed-day assumptions dominate full accounting totals."
        ),
    },
    {
        "choice": "5. Fixed DRG cash savings vs full bed-day accounting",
        "options": (
            "Report Full Accounting Cost Difference and Direct Variable Cash Savings side by side, "
            "with freed ICU and ward bed-days reported in physical days."
        ),
        "recommendation": (
            "Recommend always displaying both lines separately so fixed bed overhead is never mistaken for immediate cash."
        ),
    },
]
