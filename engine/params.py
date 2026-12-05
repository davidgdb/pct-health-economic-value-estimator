"""Parameter catalog with exact sources and traceability status.

Every default value in this module comes from PARAMS.csv, team files in
input/, or params_traced.csv (excluding rows marked "no source found").
Parameters without a verified default remain None.
"""

from __future__ import annotations

from dataclasses import dataclass

DISCLAIMER_TEXT = "Draft for a student project, not medical or financial advice."

STATUS_TEAM_FILE = "seen in team file"
STATUS_SEARCH_SUMMARY = "seen in search summary only"
STATUS_MISSING = "missing in team files"

ALLOWED_DEFAULT_STATUSES = frozenset({STATUS_TEAM_FILE, STATUS_SEARCH_SUMMARY})


@dataclass(frozen=True)
class ParameterSpec:
    """Metadata and sourced bounds for one model parameter."""

    name: str
    label: str
    unit: str
    value: float | None
    low: float | None
    high: float | None
    source: str
    status: str
    mode: str  # "basic" or "advanced"
    group: str  # "cohort", "usual_care", "pct_protocol", "clinical_effects", "unit_costs", "price_index"
    is_percent: bool = False
    min_value: float = 0.0
    max_value: float | None = None
    note: str = ""


PARAMETER_SPECS: tuple[ParameterSpec, ...] = (
    ParameterSpec(
        name="annual_eligible_patients",
        label="Annual eligible patients",
        unit="patients/year",
        value=None,
        low=None,
        high=None,
        source="Hospital-specific input (input/Tab_1.txt#L82; input/slides.txt#L23; no default in PARAMS.csv)",
        status=STATUS_MISSING,
        mode="basic",
        group="cohort",
        min_value=0.0,
        note="Leave empty for per-patient results only, or enter local annual patient count.",
    ),
    ParameterSpec(
        name="icu_days_usual",
        label="Usual ICU stay",
        unit="days/patient",
        value=5.3,
        low=5.0,
        high=12.0,
        source="Default: input/us_cost_task_2_midterm.txt#L31 (Balk 2017 US ICU 5.3d); low: PARAMS.csv Ohsfeldt 2021 (5.0d); high: input/us_cost_task_2_midterm.txt#L34 (Mewes 2019 sepsis 12.0d)",
        status=STATUS_TEAM_FILE,
        mode="basic",
        group="usual_care",
    ),
    ParameterSpec(
        name="ward_days_usual",
        label="Usual general ward stay",
        unit="days/patient",
        value=5.8,
        low=3.7,
        high=14.0,
        source="Default: input/us_cost_task_2_midterm.txt#L35 (Mewes 2019 sepsis 5.8d); low/high: PARAMS.csv search summary (3.7d to 14.0d)",
        status=STATUS_TEAM_FILE,
        mode="basic",
        group="usual_care",
    ),
    ParameterSpec(
        name="abx_days_usual",
        label="Usual antibiotic days",
        unit="days/patient",
        value=7.0,
        low=4.3,
        high=16.9,
        source="Default: input/us_cost_task_2_midterm.txt#L19 (SAPS 2016 control median 7d); low: input/MEWES_paper.txt#L70 (ProACT 4.3d); high: input/us_cost_task_2_midterm.txt#L30 (Balk 2017 16.9d)",
        status=STATUS_TEAM_FILE,
        mode="basic",
        group="usual_care",
    ),
    ParameterSpec(
        name="p_cdi_usual",
        label="Baseline C. difficile risk",
        unit="probability",
        value=0.025,
        low=0.009,
        high=0.025,
        source="PARAMS.csv: Broyles 2017 US hospital cohort (2.5% pre-PCT, 0.9% post-PCT)",
        status=STATUS_SEARCH_SUMMARY,
        mode="advanced",
        group="usual_care",
        is_percent=True,
        max_value=1.0,
    ),
    ParameterSpec(
        name="p_amr_usual",
        label="Baseline resistant infection (AMR) risk",
        unit="probability",
        value=None,
        low=None,
        high=None,
        source="No standalone ICU AMR baseline rate separate from CDI in PARAMS.csv or input/",
        status=STATUS_MISSING,
        mode="advanced",
        group="usual_care",
        is_percent=True,
        max_value=1.0,
        note="Inactive until a hospital enters a verified local baseline and reduction.",
    ),
    ParameterSpec(
        name="pct_tests_per_patient",
        label="PCT tests per patient",
        unit="tests/patient",
        value=5.0,
        low=3.0,
        high=7.0,
        source="Default: input/us_cost_task_2_midterm.txt#L65 (Mewes 2019: 5 tests); low: PARAMS.csv Garnfeldt 2023 (3); high: PARAMS.csv ADAPT-Sepsis (7.0)",
        status=STATUS_TEAM_FILE,
        mode="basic",
        group="pct_protocol",
    ),
    ParameterSpec(
        name="adherence_ref",
        label="Reference study adherence (A_ref)",
        unit="proportion",
        value=0.53,
        low=0.44,
        high=0.908,
        source="Default: PARAMS.csv SAPS 48h adherence (53%); low: SAPS 24h (44%); high: input/MEWES_paper.txt#L15 (ProHOSP 90.8%)",
        status=STATUS_SEARCH_SUMMARY,
        mode="advanced",
        group="pct_protocol",
        is_percent=True,
        min_value=0.01,
        max_value=1.0,
    ),
    ParameterSpec(
        name="adherence_hospital",
        label="Hospital clinician adherence (A)",
        unit="proportion",
        value=0.53,
        low=0.394,
        high=0.908,
        source="Default matches SAPS A_ref in PARAMS.csv (53%); low: input/MEWES_paper.txt#L74 (ProACT CAP 39.4%); high: input/MEWES_paper.txt#L15 (ProHOSP 90.8%)",
        status=STATUS_SEARCH_SUMMARY,
        mode="basic",
        group="pct_protocol",
        is_percent=True,
        min_value=0.0,
        max_value=1.0,
    ),
    ParameterSpec(
        name="delta_abx_days_ref",
        label="Antibiotic days saved at A_ref",
        unit="days/patient",
        value=2.0,
        low=0.05,
        high=5.83,
        source="Default: input/us_cost_task_2_midterm.txt#L19-20 (SAPS 7 to 5 days = 2.0d); low: input/MEWES_paper.txt#L68 (ProACT 0.05d); high: input/MEWES_paper.txt#L80 (Mewes 2019 sepsis 5.83d)",
        status=STATUS_TEAM_FILE,
        mode="advanced",
        group="clinical_effects",
    ),
    ParameterSpec(
        name="delta_icu_days_ref",
        label="ICU days saved at A_ref",
        unit="days/patient",
        value=0.0,
        low=0.0,
        high=3.6,
        source="Default and low: input/MEWES_paper.txt#L51,L60 and input/slides.txt#L50 (0.0d RCT consensus); high: input/us_cost_task_2_midterm.txt#L43 (Mewes 2019 sepsis 3.6d)",
        status=STATUS_TEAM_FILE,
        mode="advanced",
        group="clinical_effects",
    ),
    ParameterSpec(
        name="delta_ward_days_ref",
        label="Ward days saved at A_ref",
        unit="days/patient",
        value=0.0,
        low=0.0,
        high=0.7,
        source="Default and low: input/MEWES_paper.txt#L19,L34,L60 and input/slides.txt#L50 (0.0d RCT consensus); high: input/us_cost_task_2_midterm.txt#L35-36 (Mewes 2019 sepsis 0.7d)",
        status=STATUS_TEAM_FILE,
        mode="advanced",
        group="clinical_effects",
    ),
    ParameterSpec(
        name="delta_p_cdi_ref",
        label="C. difficile risk drop at A_ref",
        unit="probability",
        value=0.016,
        low=None,
        high=0.016,
        source="Default and high: PARAMS.csv Broyles 2017 (2.5% to 0.9% = 0.016); low empty in PARAMS.csv",
        status=STATUS_SEARCH_SUMMARY,
        mode="advanced",
        group="clinical_effects",
        is_percent=True,
        max_value=1.0,
    ),
    ParameterSpec(
        name="delta_p_amr_ref",
        label="Resistant infection (AMR) risk drop at A_ref",
        unit="probability",
        value=None,
        low=None,
        high=None,
        source="No standalone ICU AMR risk reduction separate from CDI in PARAMS.csv or input/",
        status=STATUS_MISSING,
        mode="advanced",
        group="clinical_effects",
        is_percent=True,
        max_value=1.0,
        note="Inactive until a verified local or published AMR risk reduction is entered.",
    ),
    ParameterSpec(
        name="cost_icu_day",
        label="Cost per ICU day",
        unit="USD/day (2017 base)",
        value=1893.15,
        low=1893.15,
        high=4772.00,
        source="Default and low: input/us_cost_task_2_midterm.txt#L58 (Mewes 2019, 2017 USD); high: PARAMS.csv Dasta 2005 (4772.00)",
        status=STATUS_TEAM_FILE,
        mode="basic",
        group="unit_costs",
    ),
    ParameterSpec(
        name="cost_ward_day",
        label="Cost per general ward day",
        unit="USD/day (2017 base)",
        value=1270.58,
        low=1270.58,
        high=3132.00,
        source="Default and low: input/us_cost_task_2_midterm.txt#L60 (Mewes 2019, 2017 USD); high: PARAMS.csv KFF 2023 (3132.00)",
        status=STATUS_TEAM_FILE,
        mode="basic",
        group="unit_costs",
    ),
    ParameterSpec(
        name="cost_abx_day",
        label="Antibiotic cost per day",
        unit="USD/day (2017 base)",
        value=57.13,
        low=56.16,
        high=174.02,
        source="Default: input/us_cost_task_2_midterm.txt#L62 (Mewes 2019 sepsis 57.13, 2017 USD); low: Mewes LRTI (56.16); high: input/slides.txt#L77 (Voermans 2019: 174.02)",
        status=STATUS_TEAM_FILE,
        mode="advanced",
        group="unit_costs",
    ),
    ParameterSpec(
        name="cost_pct_test",
        label="Cost per PCT test",
        unit="USD/test (2017 base)",
        value=49.66,
        low=27.22,
        high=95.81,
        source="Default: input/us_cost_task_2_midterm.txt#L65 (Mewes 2019, 2017 USD); low: PARAMS.csv CMS CLFS (27.22); high: input/slides.txt#L73 (Voermans 2019: 95.81)",
        status=STATUS_TEAM_FILE,
        mode="basic",
        group="unit_costs",
    ),
    ParameterSpec(
        name="cost_cdi_case",
        label="Cost per C. difficile case",
        unit="USD/case (2017 base)",
        value=11287.72,
        low=3427.00,
        high=34157.00,
        source="Default: input/us_cost_task_2_midterm.txt#L68 (Mewes 2019, 2017 USD); low: PARAMS.csv Gupta 2021 (3427.00); high: input/us_cost_task_2_midterm.txt#L68 (Zhang 2016 HO-CDI 34157.00)",
        status=STATUS_TEAM_FILE,
        mode="advanced",
        group="unit_costs",
        note="Mewes 2019 CDI cost includes extra stay days; paused when stay reduction is turned on.",
    ),
    ParameterSpec(
        name="cost_amr_case",
        label="Cost per resistant infection (AMR) case",
        unit="USD/case (2017 base)",
        value=30998.00,
        low=6835.00,
        high=54614.00,
        source="Default: PARAMS.csv Nelson 2021 HO invasive MRSA (2017 USD); low: VRE (6835.00); high: CRE (54614.00)",
        status=STATUS_SEARCH_SUMMARY,
        mode="advanced",
        group="unit_costs",
    ),
    ParameterSpec(
        name="cpi_med_2017",
        label="US Medical Care CPI (2017)",
        unit="index (1982-84=100)",
        value=475.3,
        low=None,
        high=None,
        source="PARAMS.csv: BLS Medical Care CPI CUUR0000SAM (2017)",
        status=STATUS_SEARCH_SUMMARY,
        mode="advanced",
        group="price_index",
        min_value=1.0,
    ),
    ParameterSpec(
        name="cpi_med_2025",
        label="US Medical Care CPI (2025)",
        unit="index (1982-84=100)",
        value=580.5,
        low=None,
        high=None,
        source="PARAMS.csv: BLS Medical Care CPI CUUR0000SAM (2025)",
        status=STATUS_SEARCH_SUMMARY,
        mode="advanced",
        group="price_index",
        min_value=1.0,
    ),
)

PARAMS: dict[str, ParameterSpec] = {spec.name: spec for spec in PARAMETER_SPECS}

# Bounds in PARAMETER_SPECS that are in 2017 USD (eligible for 2017->2025 CPI scaling)
USD_2017_BOUNDS: dict[str, tuple[bool, bool]] = {
    "cost_icu_day": (True, False),
    "cost_ward_day": (True, False),
    "cost_abx_day": (True, False),
    "cost_pct_test": (False, False),
    "cost_cdi_case": (False, False),
    "cost_amr_case": (True, True),
}


def get_default_values() -> dict[str, float | None]:
    """Return a copy of default parameter values from PARAMS.csv."""
    return {spec.name: spec.value for spec in PARAMETER_SPECS}


def export_sources_rows() -> list[dict[str, str]]:
    """Return flat rows for sources.csv and the Sources page."""
    rows: list[dict[str, str]] = []
    for spec in PARAMETER_SPECS:
        rows.append(
            {
                "name": spec.name,
                "label": spec.label,
                "unit": spec.unit,
                "default": "" if spec.value is None else f"{spec.value}",
                "low": "" if spec.low is None else f"{spec.low}",
                "high": "" if spec.high is None else f"{spec.high}",
                "mode": spec.mode,
                "group": spec.group,
                "source": spec.source,
                "status": spec.status,
            }
        )
    return rows
