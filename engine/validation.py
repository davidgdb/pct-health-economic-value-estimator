"""Published study validation: Mewes 2019 sepsis and Balk 2017 cross-check."""

from __future__ import annotations

from dataclasses import dataclass

from engine.model import ModelConfig, run_model
from engine.params import get_default_values


@dataclass(frozen=True)
class StudyValidationResult:
    """Comparison between engine output and a published benchmark study."""

    study_id: str
    study_name: str
    source: str
    published_stay_saving: float | None
    engine_stay_saving: float
    stay_gap_abs: float | None
    stay_gap_pct: float | None
    published_total_saving: float
    engine_total_saving: float
    total_gap_abs: float
    total_gap_pct: float
    engine_abx_saving: float
    engine_pct_test_cost: float
    missing_inputs: list[str]
    notes: str


def _run_benchmark(
    study_id: str,
    study_name: str,
    source: str,
    overrides: dict[str, float | None],
    published_stay_saving: float | None,
    published_total_saving: float,
    missing_inputs: list[str],
    notes: str,
) -> StudyValidationResult:
    """Run the engine on benchmark inputs and report exact percentage gaps."""
    inputs = get_default_values()
    inputs.update(overrides)
    cfg = ModelConfig(
        currency="USD",
        include_cdi=True,
        prevent_cdi_stay_double_count=True,
        apply_cpi_2025=False,
        lock_adherence_scaling=True,
    )
    res = run_model(inputs, cfg)

    engine_stay = float(res.department.bed_day_accounting_value or 0.0)
    engine_total = float(res.department.total_net_cost_difference or 0.0)
    engine_abx = float(res.department.pharmacy_cash_saving or 0.0)
    engine_pct = float(res.department.lab_cost or 0.0)

    stay_gap_abs = None if published_stay_saving is None else (published_stay_saving - engine_stay)
    stay_gap_pct = (
        None
        if published_stay_saving is None or published_stay_saving == 0.0 or stay_gap_abs is None
        else (stay_gap_abs / published_stay_saving) * 100.0
    )
    total_gap_abs = published_total_saving - engine_total
    total_gap_pct = (total_gap_abs / published_total_saving) * 100.0 if published_total_saving != 0.0 else 0.0

    return StudyValidationResult(
        study_id=study_id,
        study_name=study_name,
        source=source,
        published_stay_saving=published_stay_saving,
        engine_stay_saving=engine_stay,
        stay_gap_abs=stay_gap_abs,
        stay_gap_pct=stay_gap_pct,
        published_total_saving=published_total_saving,
        engine_total_saving=engine_total,
        total_gap_abs=total_gap_abs,
        total_gap_pct=total_gap_pct,
        engine_abx_saving=engine_abx,
        engine_pct_test_cost=engine_pct,
        missing_inputs=missing_inputs,
        notes=notes,
    )


def validate_mewes_2019_sepsis() -> StudyValidationResult:
    """Rebuild Mewes et al. (2019) US sepsis stay and partial total savings."""
    return _run_benchmark(
        study_id="mewes_2019_sepsis",
        study_name="Mewes et al. (2019) PLoS ONE US Sepsis Model",
        source="input/us_cost_task_2_midterm.txt#L34-36,L43-45,L58-68; input/MEWES_paper.txt#L79-85",
        overrides={
            "icu_days_usual": 12.0,
            "ward_days_usual": 5.8,
            "abx_days_usual": 13.37,
            "pct_tests_per_patient": 5.0,
            "delta_icu_days_ref": 3.6,
            "delta_ward_days_ref": 0.7,
            "delta_abx_days_ref": 5.83,
            "adherence_ref": None,
            "adherence_hospital": 1.0,
        },
        published_stay_saving=7704.75,
        published_total_saving=11310.57,
        missing_inputs=[
            "Mechanical ventilation days avoided and daily ventilation cost (not in Task 2 unit-cost table).",
            "Blood culture and follow-up diagnostic test counts and unit prices (not in Task 2 table).",
            "Non-stay C. difficile cost component and Mewes CDI probability drop (CDI is paused when stay drop is active).",
            "Antibiotic-resistant (AMR / MDRO) incidence and risk reduction (left blank in PARAMS.csv).",
            "Mewes 2019 PLoS ONE full-text internal probability and resource tables (not available in text snippets).",
        ],
        notes=(
            "ICU saving ($6,815.34) plus ward saving ($889.41) equals $7,704.75, matching Mewes stay savings. "
            "The $3,521.06 gap to $11,310.57 comes from inputs not present in the verified team table."
        ),
    )


def validate_balk_2017() -> StudyValidationResult:
    """Cross-check Balk et al. (2017) Premier ICU observational savings."""
    return _run_benchmark(
        study_id="balk_2017_icu",
        study_name="Balk et al. (2017) Chest US Premier ICU Cohort",
        source="input/us_cost_task_2_midterm.txt#L30-32,L76-77; PARAMS.csv",
        overrides={
            "icu_days_usual": 5.3,
            "ward_days_usual": 7.4,  # 12.7 hospital days - 5.3 ICU days
            "abx_days_usual": 16.9,
            "pct_tests_per_patient": 5.0,
            "delta_icu_days_ref": 0.2,  # 5.3 - 5.1
            "delta_ward_days_ref": 0.9,  # (12.7 - 11.6) - (5.3 - 5.1) derived non-ICU days
            "delta_abx_days_ref": 0.7,  # 16.9 - 16.2
            "adherence_ref": None,
            "adherence_hospital": 1.0,
        },
        published_stay_saving=None,
        published_total_saving=2759.00,
        missing_inputs=[
            "Balk 2017 Premier Healthcare cost-to-charge accounting totals ($33,213 vs $30,454) rather than Mewes 2017 unit day prices.",
            "Direct non-ICU ward split (0.9 ward days is derived as 1.1 total hospital days minus 0.2 ICU days).",
            "Balk pharmacy overhead ($331 observed saving vs $39.99 antibiotic drug-only cost) and lab charge ($81 vs $248.30 for 5 tests).",
            "Observational cohort confounding adjustment not captured in a deterministic pathway.",
        ],
        notes=(
            "Uses Balk observational day drops (0.2 ICU, 0.9 derived non-ICU, 0.7 abx days) valued at Mewes 2017 unit costs. "
            "No fake calibration is applied to force a match to Balk's $2,759 total."
        ),
    )


def run_all_validations() -> list[StudyValidationResult]:
    """Return all published study validation comparisons."""
    return [validate_mewes_2019_sepsis(), validate_balk_2017()]
