"""Dataclass containers and configuration for patient-pathway model runs."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ModelConfig:
    """Execution flags that control model guardrails and price-year scaling."""

    currency: str = "USD"
    include_cdi: bool = True
    prevent_cdi_stay_double_count: bool = True
    apply_cpi_2025: bool = False
    allow_cpi_2025: bool = True
    pct_test_price_unscaled_for_cpi: bool = False
    lock_adherence_scaling: bool = False


@dataclass(frozen=True)
class ArmResult:
    """Per-patient resource use and costs for one pathway arm."""

    icu_days: float
    ward_days: float
    abx_days: float
    cdi_prob: float
    amr_prob: float
    pct_tests: float
    icu_cost: float | None
    ward_cost: float | None
    abx_cost: float | None
    cdi_cost: float | None
    amr_cost: float | None
    pct_test_cost: float | None
    total_cost: float | None


@dataclass(frozen=True)
class DepartmentBreakdown:
    """Per-patient cost differences separated into direct cash vs bed-day accounting."""

    lab_cost: float | None
    pharmacy_cash_saving: float | None
    cdi_cash_saving: float | None
    amr_cash_saving: float | None
    direct_cash_gross_saving: float | None
    direct_cash_net_saving: float | None
    icu_bed_accounting_value: float | None
    ward_bed_accounting_value: float | None
    bed_day_accounting_value: float | None
    total_gross_cost_difference: float | None
    total_net_cost_difference: float | None


@dataclass(frozen=True)
class AnnualResult:
    """Annual hospital totals scaled by eligible patients per year."""

    annual_eligible_patients: float
    abx_days_avoided: float
    icu_days_freed: float
    ward_days_freed: float
    total_bed_days_freed: float
    cdi_cases_avoided: float
    amr_cases_avoided: float
    usual_total_cost: float | None
    pct_total_cost: float | None
    lab_cost: float | None
    pharmacy_cash_saving: float | None
    cdi_cash_saving: float | None
    amr_cash_saving: float | None
    direct_cash_net_saving: float | None
    bed_day_accounting_value: float | None
    total_net_cost_difference: float | None


@dataclass(frozen=True)
class ModelResult:
    """Full output of one patient-pathway model run."""

    currency: str
    cost_ready: bool
    missing_cost_inputs: list[str]
    cpi_multiplier: float
    adherence_scaling_active: bool
    scaling_factor_k: float
    low_adherence_warning: bool
    cdi_status: str  # "active", "off_by_user", "suppressed_double_count", "zero_or_missing"
    amr_active: bool
    delta_icu_days: float
    delta_ward_days: float
    delta_abx_days: float
    delta_cdi_prob: float
    delta_amr_prob: float
    usual_arm: ArmResult
    pct_arm: ArmResult
    department: DepartmentBreakdown
    annual: AnnualResult | None
    effective_unit_costs: dict[str, float | None] = field(default_factory=dict)
