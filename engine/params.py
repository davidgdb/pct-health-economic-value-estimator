"""Parameter definitions and source trace metadata from PARAMS.csv and params_traced.csv.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

from dataclasses import dataclass

from engine.params_sources import (
    DISCLAIMER,
    EXTRA_TRACED_SOURCES,
    STATUS_AI_CONFIRMED,
    STATUS_AI_UNCONFIRMED,
    STATUS_NO_SOURCE,
    STATUS_SEARCH_ONLY,
    STATUS_TEAM_FILE,
    STATUS_USER_ENTERED,
)


@dataclass(frozen=True)
class ParamSpec:
    """Metadata and sourced default bounds for one model input parameter."""

    name: str
    label: str
    unit: str
    value: float | None
    low: float | None
    high: float | None
    source: str
    status: str
    mode: str
    description: str
    min_value: float = 0.0
    max_value: float | None = None
    is_probability: bool = False


PARAMS: tuple[ParamSpec, ...] = (
    ParamSpec(
        name="annual_eligible_patients", label="Annual eligible patients", unit="patients/year",
        value=None, low=None, high=None,
        source="Hospital-specific input (input/Tab_1.txt#L82; input/slides.txt#L23; left empty)",
        status=STATUS_NO_SOURCE, mode="basic",
        description="Eligible hospital patients per year. Required only for annual totals.",
    ),
    ParamSpec(
        name="icu_days_usual", label="Usual care ICU stay", unit="days/patient",
        value=5.3, low=5.0, high=12.0,
        source=(
            "Default: input/us_cost_task_2_midterm.txt#L31 (Balk 2017 ICU 5.3d); "
            "low: cost.jsonl#7 (Ohsfeldt 2021 5.0d, search summary only); "
            "high: input/us_cost_task_2_midterm.txt#L34 (Mewes 2019 12.0d)"
        ),
        status=STATUS_TEAM_FILE, mode="basic",
        description="Average ICU days per patient under usual care without PCT.",
    ),
    ParamSpec(
        name="ward_days_usual", label="Usual care general ward stay", unit="days/patient",
        value=5.8, low=3.7, high=14.0,
        source=(
            "Default: input/us_cost_task_2_midterm.txt#L35 (Mewes 2019 sepsis 5.8d); "
            "low/high: search-gaps.md#L21 (nih.gov ward sepsis 3.7d to 14.0d, search summary only)"
        ),
        status=STATUS_TEAM_FILE, mode="basic",
        description="Average non-ICU general ward days per patient under usual care.",
    ),
    ParamSpec(
        name="abx_days_usual", label="Usual care antibiotic days", unit="days/patient",
        value=7.0, low=4.3, high=16.9,
        source=(
            "Default: input/us_cost_task_2_midterm.txt#L19 (SAPS 2016 control 7.0d); "
            "low: input/MEWES_paper.txt#L70 (ProACT 4.3d); high: input/us_cost_task_2_midterm.txt#L30 (Balk 16.9d)"
        ),
        status=STATUS_TEAM_FILE, mode="basic",
        description="Antibiotic therapy duration per patient under usual care.",
    ),
    ParamSpec(
        name="p_cdi_usual", label="Usual care C. difficile risk", unit="probability",
        value=0.025, low=0.009, high=0.025,
        source="PARAMS.csv / evidence.jsonl#36 (Broyles 2017 US cohort: 2.5% pre-PCT, 0.9% post-PCT, search summary only)",
        status=STATUS_SEARCH_ONLY, mode="advanced",
        description="Baseline probability of C. difficile infection per patient.",
        max_value=1.0, is_probability=True,
    ),
    ParamSpec(
        name="p_amr_usual", label="Usual care resistant infection (AMR) risk", unit="probability",
        value=None, low=None, high=None,
        source="No standalone ICU AMR baseline separate from CDI in team files (PARAMS.csv empty)",
        status=STATUS_NO_SOURCE, mode="advanced",
        description="Optional standalone resistant infection probability. Empty by default.",
        max_value=1.0, is_probability=True,
    ),
    ParamSpec(
        name="pct_tests_per_patient", label="PCT tests per patient", unit="tests/patient",
        value=5.0, low=3.0, high=7.0,
        source=(
            "Default: input/us_cost_task_2_midterm.txt#L65 (Mewes 2019 5 tests); "
            "low: models.jsonl#12 (Garnfeldt 2023 3 tests, search summary only); "
            "high: evidence.jsonl#18 (ADAPT-Sepsis 7.0 tests, search summary only)"
        ),
        status=STATUS_TEAM_FILE, mode="basic",
        description="Average serial PCT assays run per patient in the PCT pathway.",
    ),
    ParamSpec(
        name="adherence_ref", label="Reference study adherence (A_ref)", unit="proportion",
        value=0.53, low=0.44, high=0.908,
        source=(
            "Default: PARAMS.csv / evidence.jsonl#12 (SAPS 48h 53%, search summary only); "
            "low: evidence.jsonl#12 (SAPS 24h 44%, search summary only); "
            "high: input/MEWES_paper.txt#L15 (ProHOSP 90.8%)"
        ),
        status=STATUS_SEARCH_ONLY, mode="advanced",
        description="Protocol adherence in the reference clinical trial, used in k = A / A_ref.",
        max_value=1.0, is_probability=True,
    ),
    ParamSpec(
        name="adherence_hospital", label="Hospital physician adherence (A)", unit="proportion",
        value=0.53, low=0.394, high=0.908,
        source=(
            "Default: PARAMS.csv / evidence.jsonl#12 (matches SAPS 53%, search summary only); "
            "low: input/MEWES_paper.txt#L74 (ProACT CAP 39.4%); high: input/MEWES_paper.txt#L15 (ProHOSP 90.8%)"
        ),
        status=STATUS_SEARCH_ONLY, mode="basic",
        description="Share of local cases where clinicians follow PCT stopping advice.",
        max_value=1.0, is_probability=True,
    ),
    ParamSpec(
        name="delta_abx_days_ref", label="Antibiotic days saved at A_ref", unit="days/patient",
        value=2.0, low=0.05, high=5.83,
        source=(
            "Default: input/us_cost_task_2_midterm.txt#L19-20 (SAPS 7 to 5d = 2.0d); "
            "low: input/MEWES_paper.txt#L68 (ProACT 0.05d); high: input/MEWES_paper.txt#L80 (Mewes 5.83d)"
        ),
        status=STATUS_TEAM_FILE, mode="basic",
        description="Reduction in antibiotic days per patient at the reference study adherence.",
    ),
    ParamSpec(
        name="delta_icu_days_ref", label="ICU days saved at A_ref", unit="days/patient",
        value=0.0, low=0.0, high=3.6,
        source=(
            "Default/low: input/MEWES_paper.txt#L51,L60 & input/slides.txt#L50 (0.0d RCT consensus); "
            "high: input/us_cost_task_2_midterm.txt#L43 (Mewes 2019 3.6d)"
        ),
        status=STATUS_TEAM_FILE, mode="basic",
        description="ICU stay reduction per patient at A_ref. Controlled by the stay switch.",
    ),
    ParamSpec(
        name="delta_ward_days_ref", label="General ward days saved at A_ref", unit="days/patient",
        value=0.0, low=0.0, high=0.7,
        source=(
            "Default/low: input/MEWES_paper.txt#L19,L34 & input/slides.txt#L50 (0.0d RCT consensus); "
            "high: input/us_cost_task_2_midterm.txt#L35-36 (Mewes 2019 0.7d)"
        ),
        status=STATUS_TEAM_FILE, mode="basic",
        description="Non-ICU ward stay reduction per patient at A_ref. Controlled by the stay switch.",
    ),
    ParamSpec(
        name="delta_p_cdi_ref", label="C. difficile risk reduction at A_ref", unit="probability",
        value=0.016, low=None, high=0.016,
        source="PARAMS.csv / evidence.jsonl#36 (Broyles 2017: 2.5% minus 0.9% = 1.6pp, search summary only; low empty)",
        status=STATUS_SEARCH_ONLY, mode="advanced",
        description="Absolute C. difficile risk drop at A_ref when stay reduction is off.",
        max_value=1.0, is_probability=True,
    ),
    ParamSpec(
        name="delta_p_amr_ref", label="Resistant infection (AMR) risk reduction", unit="probability",
        value=None, low=None, high=None,
        source="No standalone ICU AMR risk reduction in team files (PARAMS.csv empty)",
        status=STATUS_NO_SOURCE, mode="advanced",
        description="Optional standalone AMR risk drop. Empty by default.",
        max_value=1.0, is_probability=True,
    ),
    ParamSpec(
        name="cost_icu_day", label="Cost per ICU day", unit="USD/day (default 2017)",
        value=1893.15, low=1893.15, high=4772.00,
        source=(
            "Default/low: input/us_cost_task_2_midterm.txt#L58 (Mewes 2019, 2017 USD); "
            "high: cost.jsonl#5 (Dasta 2005 ventilated ICU, 2002 USD, search summary only)"
        ),
        status=STATUS_TEAM_FILE, mode="basic",
        description="Accounting cost per ICU bed-day.",
    ),
    ParamSpec(
        name="cost_ward_day", label="Cost per general ward day", unit="USD/day (default 2017)",
        value=1270.58, low=1270.58, high=3132.00,
        source=(
            "Default/low: input/us_cost_task_2_midterm.txt#L60 (Mewes 2019, 2017 USD); "
            "high: cost.jsonl#1 (2023 US inpatient survey average, 2023 USD, search summary only)"
        ),
        status=STATUS_TEAM_FILE, mode="basic",
        description="Accounting cost per non-ICU general ward bed-day.",
    ),
    ParamSpec(
        name="cost_abx_day", label="Antibiotic cost per treatment day", unit="USD/day (default 2017)",
        value=57.13, low=56.16, high=174.02,
        source=(
            "Default: input/us_cost_task_2_midterm.txt#L62 (Mewes sepsis $57.13, 2017 USD); "
            "low: Mewes LRTI $56.16 (2017 USD); high: input/slides.txt#L77 ($174.02, 2019 USD in cost.jsonl#8)"
        ),
        status=STATUS_TEAM_FILE, mode="basic",
        description="Daily pharmacy cost of antibiotic treatment per patient.",
    ),
    ParamSpec(
        name="cost_pct_test", label="Cost per PCT test", unit="USD/test (default 2017)",
        value=49.66, low=27.22, high=95.81,
        source=(
            "Default: input/us_cost_task_2_midterm.txt#L65 (Mewes $49.66, 2017 USD); "
            "low: cost.jsonl#11 (CMS CLFS $27.22, 2024-2026 USD, search summary only); "
            "high: input/slides.txt#L73 ($95.81, 2019 USD in cost.jsonl#15)"
        ),
        status=STATUS_TEAM_FILE, mode="basic",
        description="Laboratory cost per single PCT test.",
    ),
    ParamSpec(
        name="cost_cdi_case", label="Cost per C. difficile case", unit="USD/case (default 2017)",
        value=11287.72, low=3427.00, high=34157.00,
        source=(
            "Default: input/us_cost_task_2_midterm.txt#L68 (Mewes $11,287.72, 2017 USD, includes stay); "
            "low: cost.jsonl#17 (Gupta $3,427, search summary only); "
            "high: input/us_cost_task_2_midterm.txt#L68 (Zhang $34,157, 2015 USD)"
        ),
        status=STATUS_TEAM_FILE, mode="advanced",
        description="Attributable hospital cost of one C. difficile case.",
    ),
    ParamSpec(
        name="cost_amr_case", label="Cost per resistant infection (AMR) case", unit="USD/case (default 2017)",
        value=30998.00, low=6835.00, high=54614.00,
        source="PARAMS.csv / cost.jsonl#21-22 (Nelson 2021 2017 USD: MRSA $30,998; VRE $6,835; CRE $54,614; search summary only)",
        status=STATUS_SEARCH_ONLY, mode="advanced",
        description="Attributable cost per resistant infection when AMR inputs are supplied.",
    ),
    ParamSpec(
        name="cpi_med_2017", label="US Medical Care CPI 2017", unit="index (1982-84=100)",
        value=475.3, low=None, high=None,
        source="PARAMS.csv / cost.jsonl#26 (BLS Medical Care CPI CUUR0000SAM, 2017, search summary only)",
        status=STATUS_SEARCH_ONLY, mode="advanced",
        description="2017 US Medical Care CPI index for optional 2025 price-year scaling.",
        min_value=1.0,
    ),
    ParamSpec(
        name="cpi_med_2025", label="US Medical Care CPI 2025", unit="index (1982-84=100)",
        value=580.5, low=None, high=None,
        source="PARAMS.csv / cost.jsonl#26 (BLS Medical Care CPI CUUR0000SAM, 2025, search summary only)",
        status=STATUS_SEARCH_ONLY, mode="advanced",
        description="2025 US Medical Care CPI index for optional 2025 price-year scaling.",
        min_value=1.0,
    ),
)

PARAM_BY_NAME: dict[str, ParamSpec] = {spec.name: spec for spec in PARAMS}


def default_input_values() -> dict[str, float | None]:
    """Return a fresh dict of default parameter values (empty where no source exists)."""
    return {spec.name: spec.value for spec in PARAMS}


def default_ranges() -> dict[str, tuple[float | None, float | None]]:
    """Return a fresh dict of (low, high) sensitivity bounds per parameter."""
    return {spec.name: (spec.low, spec.high) for spec in PARAMS}


def default_meta() -> dict[str, dict[str, str]]:
    """Return source and trace status for each parameter."""
    return {
        spec.name: {"source": spec.source, "status": spec.status, "unit": spec.unit}
        for spec in PARAMS
    }


__all__ = [
    "DISCLAIMER",
    "EXTRA_TRACED_SOURCES",
    "PARAMS",
    "PARAM_BY_NAME",
    "ParamSpec",
    "STATUS_AI_CONFIRMED",
    "STATUS_AI_UNCONFIRMED",
    "STATUS_NO_SOURCE",
    "STATUS_SEARCH_ONLY",
    "STATUS_TEAM_FILE",
    "STATUS_USER_ENTERED",
    "default_input_values",
    "default_meta",
    "default_ranges",
]
