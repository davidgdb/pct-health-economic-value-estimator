"""Core patient-pathway health economic calculation engine (pure Python).

Key modeling rules:
1. Adherence is applied at most once via reference-anchored scaling k = A / A_ref.
   When A_ref is missing, k is locked at 1.0 to prevent double-counting.
2. Length-of-stay reductions default to 0.0 days (RCT consensus). When positive
   stay reductions are active and the stay double-count guard is on, C. difficile
   savings are paused because Mewes 2019 CDI costs already include extra stay days.
3. Direct variable cash savings (lab, pharmacy, complications) are kept strictly
   separate from bed-day accounting cost differences (ICU and ward days).
4. Missing unit costs (such as German EUR tariffs not present in team files)
   never crash: clinical day reductions still compute while cost_ready is False.
"""

from __future__ import annotations

import math

from engine.types import (
    AnnualResult,
    ArmResult,
    DepartmentBreakdown,
    ModelConfig,
    ModelResult,
)


def _non_neg(value: float | None, name: str) -> float:
    """Validate that an optional numeric input is finite and non-negative."""
    if value is None:
        return 0.0
    val = float(value)
    if not math.isfinite(val) or val < 0.0:
        raise ValueError(f"{name} must be finite and >= 0, got {value}")
    return val


def _compute_cpi_multiplier(inputs: dict[str, float | None], config: ModelConfig) -> float:
    """Compute BLS Medical Care CPI multiplier (2025 / 2017) when enabled for USD."""
    if not config.apply_cpi_2025 or config.currency != "USD":
        return 1.0
    if not config.allow_cpi_2025:
        raise ValueError("2017-to-2025 CPI scaling cannot be applied when allow_cpi_2025 is False.")
    cpi_2017 = inputs.get("cpi_med_2017")
    cpi_2025 = inputs.get("cpi_med_2025")
    if cpi_2017 is None or cpi_2025 is None:
        return 1.0
    c17, c25 = float(cpi_2017), float(cpi_2025)
    if not (math.isfinite(c17) and math.isfinite(c25)) or c17 < 1.0 or c25 < 1.0:
        raise ValueError(f"CPI indices must be finite and >= 1.0, got {cpi_2017}, {cpi_2025}")
    return c25 / c17


def _effective_costs(
    inputs: dict[str, float | None],
    config: ModelConfig,
    cpi_mult: float,
) -> dict[str, float | None]:
    """Validate unit costs and apply CPI scaling where configured."""

    def _scale(key: str, allow_scale: bool = True) -> float | None:
        val = inputs.get(key)
        if val is None:
            return None
        num = float(val)
        if not math.isfinite(num) or num < 0.0:
            raise ValueError(f"{key} must be finite and >= 0, got {val}")
        return num * (cpi_mult if allow_scale else 1.0)

    return {
        "cost_icu_day": _scale("cost_icu_day"),
        "cost_ward_day": _scale("cost_ward_day"),
        "cost_abx_day": _scale("cost_abx_day"),
        "cost_pct_test": _scale("cost_pct_test", allow_scale=not config.pct_test_price_unscaled_for_cpi),
        "cost_cdi_case": _scale("cost_cdi_case"),
        "cost_amr_case": _scale("cost_amr_case"),
    }


def run_model(
    inputs: dict[str, float | None],
    config: ModelConfig | None = None,
) -> ModelResult:
    """Evaluate usual care vs PCT-guided care per patient and per year."""
    cfg = config or ModelConfig()

    icu_usual = _non_neg(inputs.get("icu_days_usual"), "icu_days_usual")
    ward_usual = _non_neg(inputs.get("ward_days_usual"), "ward_days_usual")
    abx_usual = _non_neg(inputs.get("abx_days_usual"), "abx_days_usual")
    p_cdi_usual = _non_neg(inputs.get("p_cdi_usual"), "p_cdi_usual")
    p_amr_usual = _non_neg(inputs.get("p_amr_usual"), "p_amr_usual")
    pct_tests = _non_neg(inputs.get("pct_tests_per_patient"), "pct_tests_per_patient")

    delta_icu_ref = _non_neg(inputs.get("delta_icu_days_ref"), "delta_icu_days_ref")
    delta_ward_ref = _non_neg(inputs.get("delta_ward_days_ref"), "delta_ward_days_ref")
    delta_abx_ref = _non_neg(inputs.get("delta_abx_days_ref"), "delta_abx_days_ref")
    delta_cdi_ref_raw = _non_neg(inputs.get("delta_p_cdi_ref"), "delta_p_cdi_ref")
    delta_amr_ref_raw = _non_neg(inputs.get("delta_p_amr_ref"), "delta_p_amr_ref")

    if p_cdi_usual > 1.0:
        raise ValueError(f"p_cdi_usual must be <= 1.0, got {p_cdi_usual}")
    if p_amr_usual > 1.0:
        raise ValueError(f"p_amr_usual must be <= 1.0, got {p_amr_usual}")
    if delta_cdi_ref_raw > 1.0:
        raise ValueError(f"delta_p_cdi_ref must be <= 1.0, got {delta_cdi_ref_raw}")
    if delta_amr_ref_raw > 1.0:
        raise ValueError(f"delta_p_amr_ref must be <= 1.0, got {delta_amr_ref_raw}")

    # Adherence applied at most once via k = A / A_ref
    adherence_ref = inputs.get("adherence_ref")
    adherence_hosp = inputs.get("adherence_hospital")
    if adherence_ref is not None and (
        not math.isfinite(float(adherence_ref)) or adherence_ref <= 0.0 or adherence_ref > 1.0
    ):
        raise ValueError(f"adherence_ref must be finite and in (0, 1], got {adherence_ref}")
    if adherence_hosp is not None and (
        not math.isfinite(float(adherence_hosp)) or adherence_hosp < 0.0 or adherence_hosp > 1.0
    ):
        raise ValueError(f"adherence_hospital must be finite and in [0, 1], got {adherence_hosp}")

    adherence_scaling_active = (
        not cfg.lock_adherence_scaling
        and adherence_ref is not None
        and adherence_hosp is not None
    )
    k = (float(adherence_hosp) / float(adherence_ref)) if adherence_scaling_active else 1.0
    low_adherence_warning = (
        adherence_scaling_active and adherence_hosp is not None and adherence_hosp < 0.84
    )

    # Effective stay reductions (capped at baseline)
    delta_icu = min(icu_usual, k * delta_icu_ref)
    delta_ward = min(ward_usual, k * delta_ward_ref)
    delta_abx = min(abx_usual, k * delta_abx_ref)

    has_stay_drop_ref = (icu_usual > 0.0 and delta_icu_ref > 0.0) or (
        ward_usual > 0.0 and delta_ward_ref > 0.0
    )

    # C. difficile guardrail: pause CDI when stay drop is active to avoid counting stay days twice
    if not cfg.include_cdi:
        cdi_status = "off_by_user"
        eff_delta_cdi_ref = 0.0
    elif p_cdi_usual <= 0.0 or delta_cdi_ref_raw <= 0.0:
        cdi_status = "zero_or_missing"
        eff_delta_cdi_ref = 0.0
    elif cfg.prevent_cdi_stay_double_count and has_stay_drop_ref:
        cdi_status = "suppressed_double_count"
        eff_delta_cdi_ref = 0.0
    else:
        cdi_status = "active"
        eff_delta_cdi_ref = delta_cdi_ref_raw

    delta_cdi = min(p_cdi_usual, k * eff_delta_cdi_ref)

    # AMR active only when both baseline risk and risk reduction are provided
    amr_active = (
        inputs.get("p_amr_usual") is not None
        and inputs.get("delta_p_amr_ref") is not None
        and p_amr_usual > 0.0
        and delta_amr_ref_raw > 0.0
    )
    delta_amr = min(p_amr_usual, k * delta_amr_ref_raw) if amr_active else 0.0

    # Unit costs and missing-cost detection
    cpi_mult = _compute_cpi_multiplier(inputs, cfg)
    costs = _effective_costs(inputs, cfg, cpi_mult)

    required_costs = ["cost_abx_day", "cost_pct_test"]
    if icu_usual > 0.0:
        required_costs.append("cost_icu_day")
    if ward_usual > 0.0:
        required_costs.append("cost_ward_day")
    if cdi_status == "active":
        required_costs.append("cost_cdi_case")
    if amr_active:
        required_costs.append("cost_amr_case")

    missing_costs = [key for key in required_costs if costs[key] is None]
    cost_ready = len(missing_costs) == 0

    pct_icu_days = icu_usual - delta_icu
    pct_ward_days = ward_usual - delta_ward
    pct_abx_days = abx_usual - delta_abx
    pct_cdi_prob = (p_cdi_usual - delta_cdi) if cdi_status == "active" else p_cdi_usual
    pct_amr_prob = (p_amr_usual - delta_amr) if amr_active else p_amr_usual

    if cost_ready:
        c_icu = costs["cost_icu_day"] or 0.0
        c_ward = costs["cost_ward_day"] or 0.0
        c_abx = costs["cost_abx_day"] or 0.0
        c_pct = costs["cost_pct_test"] or 0.0
        c_cdi = costs["cost_cdi_case"] or 0.0
        c_amr = costs["cost_amr_case"] or 0.0

        u_icu_c = icu_usual * c_icu
        u_ward_c = ward_usual * c_ward
        u_abx_c = abx_usual * c_abx
        u_cdi_c = (p_cdi_usual * c_cdi) if cdi_status == "active" else 0.0
        u_amr_c = (p_amr_usual * c_amr) if amr_active else 0.0
        u_total = u_icu_c + u_ward_c + u_abx_c + u_cdi_c + u_amr_c

        p_icu_c = pct_icu_days * c_icu
        p_ward_c = pct_ward_days * c_ward
        p_abx_c = pct_abx_days * c_abx
        p_cdi_c = (pct_cdi_prob * c_cdi) if cdi_status == "active" else 0.0
        p_amr_c = (pct_amr_prob * c_amr) if amr_active else 0.0
        p_test_c = pct_tests * c_pct
        p_total = p_icu_c + p_ward_c + p_abx_c + p_cdi_c + p_amr_c + p_test_c

        pharm_save = delta_abx * c_abx
        cdi_save = (delta_cdi * c_cdi) if cdi_status == "active" else 0.0
        amr_save = (delta_amr * c_amr) if amr_active else 0.0
        direct_gross = pharm_save + cdi_save + amr_save
        direct_net = direct_gross - p_test_c

        icu_bed_val = delta_icu * c_icu
        ward_bed_val = delta_ward * c_ward
        bed_val = icu_bed_val + ward_bed_val
        total_gross = direct_gross + bed_val
        total_net = total_gross - p_test_c
    else:
        u_icu_c = u_ward_c = u_abx_c = u_cdi_c = u_amr_c = u_total = None
        p_icu_c = p_ward_c = p_abx_c = p_cdi_c = p_amr_c = p_test_c = p_total = None
        pharm_save = cdi_save = amr_save = direct_gross = direct_net = None
        icu_bed_val = ward_bed_val = bed_val = total_gross = total_net = None

    usual_arm = ArmResult(
        icu_days=icu_usual,
        ward_days=ward_usual,
        abx_days=abx_usual,
        cdi_prob=p_cdi_usual,
        amr_prob=p_amr_usual,
        pct_tests=0.0,
        icu_cost=u_icu_c,
        ward_cost=u_ward_c,
        abx_cost=u_abx_c,
        cdi_cost=u_cdi_c,
        amr_cost=u_amr_c,
        pct_test_cost=0.0 if cost_ready else None,
        total_cost=u_total,
    )
    pct_arm = ArmResult(
        icu_days=pct_icu_days,
        ward_days=pct_ward_days,
        abx_days=pct_abx_days,
        cdi_prob=pct_cdi_prob,
        amr_prob=pct_amr_prob,
        pct_tests=pct_tests,
        icu_cost=p_icu_c,
        ward_cost=p_ward_c,
        abx_cost=p_abx_c,
        cdi_cost=p_cdi_c,
        amr_cost=p_amr_c,
        pct_test_cost=p_test_c,
        total_cost=p_total,
    )
    department = DepartmentBreakdown(
        lab_cost=p_test_c,
        pharmacy_cash_saving=pharm_save,
        cdi_cash_saving=cdi_save,
        amr_cash_saving=amr_save,
        direct_cash_gross_saving=direct_gross,
        direct_cash_net_saving=direct_net,
        icu_bed_accounting_value=icu_bed_val,
        ward_bed_accounting_value=ward_bed_val,
        bed_day_accounting_value=bed_val,
        total_gross_cost_difference=total_gross,
        total_net_cost_difference=total_net,
    )

    n_patients = inputs.get("annual_eligible_patients")
    annual: AnnualResult | None = None
    if n_patients is not None:
        n_val = _non_neg(n_patients, "annual_eligible_patients")
        annual = AnnualResult(
            annual_eligible_patients=n_val,
            abx_days_avoided=delta_abx * n_val,
            icu_days_freed=delta_icu * n_val,
            ward_days_freed=delta_ward * n_val,
            total_bed_days_freed=(delta_icu + delta_ward) * n_val,
            cdi_cases_avoided=delta_cdi * n_val,
            amr_cases_avoided=delta_amr * n_val,
            usual_total_cost=None if u_total is None else u_total * n_val,
            pct_total_cost=None if p_total is None else p_total * n_val,
            lab_cost=None if p_test_c is None else p_test_c * n_val,
            pharmacy_cash_saving=None if pharm_save is None else pharm_save * n_val,
            cdi_cash_saving=None if cdi_save is None else cdi_save * n_val,
            amr_cash_saving=None if amr_save is None else amr_save * n_val,
            direct_cash_net_saving=None if direct_net is None else direct_net * n_val,
            bed_day_accounting_value=None if bed_val is None else bed_val * n_val,
            total_net_cost_difference=None if total_net is None else total_net * n_val,
        )

    return ModelResult(
        currency=cfg.currency,
        cost_ready=cost_ready,
        missing_cost_inputs=missing_costs,
        cpi_multiplier=cpi_mult,
        adherence_scaling_active=adherence_scaling_active,
        scaling_factor_k=k,
        low_adherence_warning=low_adherence_warning,
        cdi_status=cdi_status,
        amr_active=amr_active,
        delta_icu_days=delta_icu,
        delta_ward_days=delta_ward,
        delta_abx_days=delta_abx,
        delta_cdi_prob=delta_cdi,
        delta_amr_prob=delta_amr,
        usual_arm=usual_arm,
        pct_arm=pct_arm,
        department=department,
        annual=annual,
        effective_unit_costs=costs,
    )
