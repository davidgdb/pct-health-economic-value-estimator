"""Frozen data structures for PCT pathway settings, arm breakdowns, and model results.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ModelSettings:
    """Switches controlling pathway assumptions and accounting presentation."""

    preset_id: str = "us_icu_cost_a_task2"
    currency: str = "USD"
    stay_mode: str = "off"
    include_cdi: bool = True
    prevent_cdi_stay_double_count: bool = True
    adherence_locked: bool = False
    apply_cpi_2025: bool = False
    accounting_view: str = "full_accounting"
    is_ward_only: bool = False
    pct_test_unscaled_in_cpi: bool = False


@dataclass(frozen=True)
class ArmBreakdown:
    """Per-patient resource use and cost components for one pathway arm."""

    icu_days: float
    ward_days: float
    abx_days: float
    cdi_prob: float
    amr_prob: float
    pct_tests: float
    icu_cost: float
    ward_cost: float
    abx_cost: float
    cdi_cost: float
    amr_cost: float
    pct_test_cost: float
    direct_variable_cost: float
    total_accounting_cost: float


@dataclass(frozen=True)
class AnnualResult:
    """Hospital-wide annual totals for N eligible patients."""

    eligible_patients: float
    usual_total_accounting_cost: float
    pct_total_accounting_cost: float
    test_cost_total: float
    abx_saving_total: float
    cdi_saving_total: float
    amr_saving_total: float
    direct_cash_gross_saving: float
    direct_cash_net_saving: float
    bed_day_capacity_value: float
    full_cost_diff_gross: float
    full_cost_diff_net: float
    headline_net: float
    abx_days_saved: float
    icu_days_freed: float
    ward_days_freed: float
    total_bed_days_freed: float
    cdi_cases_avoided: float
    amr_cases_avoided: float


@dataclass(frozen=True)
class ModelResult:
    """Complete result of running the PCT pathway calculation engine."""

    can_compute: bool
    full_accounting_available: bool = False
    missing_inputs: list[str] = field(default_factory=list)
    validation_errors: list[str] = field(default_factory=list)
    currency: str = "USD"
    price_year_label: str = "2017 USD"
    cpi_multiplier: float = 1.0
    adherence_scaling_active: bool = False
    adherence_factor_k: float = 1.0
    malley_low_adherence_warning: bool = False
    cdi_status: str = "off"
    amr_active: bool = False
    capped_resources: list[str] = field(default_factory=list)
    usual_arm: ArmBreakdown | None = None
    pct_arm: ArmBreakdown | None = None
    test_cost_per_patient: float = 0.0
    abx_days_saved_per_patient: float = 0.0
    icu_days_saved_per_patient: float = 0.0
    ward_days_saved_per_patient: float = 0.0
    bed_days_freed_per_patient: float = 0.0
    cdi_prob_saved_per_patient: float = 0.0
    amr_prob_saved_per_patient: float = 0.0
    abx_saving_per_patient: float = 0.0
    cdi_saving_per_patient: float = 0.0
    amr_saving_per_patient: float = 0.0
    icu_bed_value_per_patient: float = 0.0
    ward_bed_value_per_patient: float = 0.0
    bed_day_value_per_patient: float = 0.0
    direct_cash_gross_per_patient: float = 0.0
    direct_cash_net_per_patient: float = 0.0
    full_cost_diff_gross_per_patient: float = 0.0
    full_cost_diff_net_per_patient: float = 0.0
    headline_net_per_patient: float = 0.0
    annual: AnnualResult | None = None
