"""Validation against published Mewes et al. (2019) sepsis numbers in team notes.

Rebuilds the published per-patient result from its own inputs as recorded in
us_cost_task_2_midterm.txt and MEWES_paper.txt, reports exact percent gaps, and
lists missing inputs without faking a match.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

from dataclasses import dataclass

from engine.model import ModelSettings, run_model
from engine.params import STATUS_SEARCH_ONLY, STATUS_TEAM_FILE, default_input_values


@dataclass(frozen=True)
class ValidationCheckRow:
    """Comparison of one engine output against a published or hand-worked figure."""

    check_id: str
    label: str
    engine_value: float
    target_value: float
    gap_dollars: float
    gap_percent: float
    source: str
    status: str
    is_complete_rebuild: bool
    explanation: str


@dataclass(frozen=True)
class ValidationReport:
    """Full validation report for Mewes et al. (2019) and internal hand-checks."""

    study_name: str
    study_source: str
    can_fully_rebuild_total: bool
    stay_saving_check: ValidationCheckRow
    total_saving_check: ValidationCheckRow
    hand_worked_base_check: ValidationCheckRow
    mewes_inputs_used: dict[str, float]
    missing_inputs_for_full_mewes_total: list[str]
    notes: list[str]


def build_mewes_validation() -> ValidationReport:
    """Rebuild Mewes et al. (2019) US sepsis per-patient result from team notes."""
    inputs = default_input_values()
    # Inputs explicitly stated for Mewes 2019 sepsis in MEWES_paper.txt and us_cost_task_2_midterm.txt:
    inputs.update(
        {
            "icu_days_usual": 12.0,
            "ward_days_usual": 5.8,
            "abx_days_usual": 13.37,
            "delta_icu_days_ref": 3.6,
            "delta_ward_days_ref": 0.7,
            "delta_abx_days_ref": 5.83,
            "pct_tests_per_patient": 5.0,
            "cost_icu_day": 1893.15,
            "cost_ward_day": 1270.58,
            "cost_abx_day": 57.13,
            "cost_pct_test": 49.66,
            "cost_cdi_case": 11287.72,
            "p_cdi_usual": None,
            "delta_p_cdi_ref": 0.0,
            "adherence_ref": None,
            "adherence_hospital": 1.0,
        }
    )
    settings = ModelSettings(
        preset_id="mewes_2019_validation",
        currency="USD",
        stay_mode="published_model",
        include_cdi=True,
        prevent_cdi_stay_double_count=True,
        adherence_locked=True,
        apply_cpi_2025=False,
        accounting_view="full_accounting",
    )
    res = run_model(inputs, settings)

    published_stay_saving = 7704.75
    engine_stay_saving = res.bed_day_value_per_patient
    stay_gap_dollars = engine_stay_saving - published_stay_saving
    stay_gap_pct = (stay_gap_dollars / published_stay_saving) * 100.0

    stay_check = ValidationCheckRow(
        check_id="mewes_2019_sepsis_stay_saving",
        label="Mewes 2019 sepsis hospital-stay saving per patient (2017 USD)",
        engine_value=engine_stay_saving,
        target_value=published_stay_saving,
        gap_dollars=stay_gap_dollars,
        gap_percent=stay_gap_pct,
        source="input/us_cost_task_2_midterm.txt#L44 ($7,704.75 stay saving)",
        status=STATUS_TEAM_FILE,
        is_complete_rebuild=True,
        explanation=(
            "3.6 ICU days * $1,893.15 ($6,815.340) + 0.7 ward days * $1,270.58 ($889.406) "
            "= $7,704.746, matching the published $7,704.75 to the cent."
        ),
    )

    published_total_saving = 11310.57
    engine_partial_total = res.full_cost_diff_net_per_patient
    total_gap_dollars = engine_partial_total - published_total_saving
    total_gap_pct = (total_gap_dollars / published_total_saving) * 100.0

    total_check = ValidationCheckRow(
        check_id="mewes_2019_sepsis_total_saving",
        label="Mewes 2019 sepsis total net saving per patient (2017 USD)",
        engine_value=engine_partial_total,
        target_value=published_total_saving,
        gap_dollars=total_gap_dollars,
        gap_percent=total_gap_pct,
        source="input/us_cost_task_2_midterm.txt#L44 ($11,310.57 total saving)",
        status=STATUS_TEAM_FILE,
        is_complete_rebuild=False,
        explanation=(
            "From inputs in team notes, stay ($7,704.75) + antibiotics (5.83 * $57.13 = $333.07) "
            "- PCT tests (5 * $49.66 = $248.30) = $7,789.51, leaving -$3,521.06 (-31.13%) "
            "from resource lines not recorded in the team's Mewes notes."
        ),
    )

    # Secondary check: verify engine against MODEL.md Section 4 hand-worked SAPS base case.
    base_inputs = default_input_values()
    base_res = run_model(base_inputs, ModelSettings())
    hand_target = 46.56352
    hand_gap = base_res.full_cost_diff_net_per_patient - hand_target
    hand_check = ValidationCheckRow(
        check_id="model_md_saps_base_hand_check",
        label="MODEL.md Section 4 hand-worked SAPS 2016 base case (2017 USD)",
        engine_value=base_res.full_cost_diff_net_per_patient,
        target_value=hand_target,
        gap_dollars=hand_gap,
        gap_percent=(hand_gap / hand_target) * 100.0,
        source="MODEL.md#L188, params_traced.csv#L145 & PARAMS.csv defaults",
        status=STATUS_SEARCH_ONLY,
        is_complete_rebuild=True,
        explanation=(
            "2.0d ABX * $57.13 ($114.26) + 0.016 CDI drop * $11,287.72 ($180.60352) "
            "- 5 PCT tests * $49.66 ($248.30) = +$46.56352/patient."
        ),
    )

    missing_mewes_inputs = [
        "Mechanical ventilation baseline days, PCT-guided days, and unit cost per ventilation day in Mewes 2019.",
        "Blood culture counts per patient in usual care vs PCT-guided care and cost per blood culture set.",
        "Mewes 2019 sepsis-specific baseline C. difficile probability, PCT reduction, and non-stay portion of the $11,287.72 CDI cost.",
        "Mewes 2019 antibiotic-resistant infection (AMR) baseline prevalence, PCT reduction, and unit cost per resistant infection.",
        "Exact numeric physician adherence rate assumed in Mewes 2019 (MEWES_paper.txt states only 'high health-system algorithm adherence').",
    ]

    notes = [
        "The team notes in us_cost_task_2_midterm.txt#L73-74 state that the full Mewes 2019 PLoS ONE PDF had not yet been opened to extract every sub-table.",
        "We do not invent missing ventilation, blood-culture, CDI, or AMR numbers to force a 0% gap on total sepsis savings.",
        "On the hospital-stay component where team notes give all four numbers (3.6 ICU days, $1,893.15/day, 0.7 ward days, $1,270.58/day), the engine matches Mewes's $7,704.75 stay saving within half a cent (-0.0001%).",
    ]

    return ValidationReport(
        study_name="Mewes et al. (2019) US Hospitalized Sepsis Model (PLoS ONE)",
        study_source="input/MEWES_paper.txt#L79-93 & input/us_cost_task_2_midterm.txt#L34-45,L55-70",
        can_fully_rebuild_total=False,
        stay_saving_check=stay_check,
        total_saving_check=total_check,
        hand_worked_base_check=hand_check,
        mewes_inputs_used={
            "icu_days_usual": 12.0,
            "delta_icu_days_ref": 3.6,
            "cost_icu_day": 1893.15,
            "ward_days_usual": 5.8,
            "delta_ward_days_ref": 0.7,
            "cost_ward_day": 1270.58,
            "abx_days_usual": 13.37,
            "delta_abx_days_ref": 5.83,
            "cost_abx_day": 57.13,
            "pct_tests_per_patient": 5.0,
            "cost_pct_test": 49.66,
        },
        missing_inputs_for_full_mewes_total=missing_mewes_inputs,
        notes=notes,
    )
