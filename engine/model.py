"""Core per-patient and annual hospital pathway model for PCT stewardship.

Keeps accounting cost differences (including bed-day capacity value) separate
from direct variable cash savings, applies adherence once, and guards against
C. difficile stay double-counting.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import math

from engine.params import PARAM_BY_NAME
from engine.types import AnnualResult, ArmBreakdown, ModelResult, ModelSettings

SLIDE3_2019_PRESETS: frozenset[str] = frozenset(
    {"us_icu_cost_b_slide3", "us_ward_lrti_cost_b_slide3"}
)


def apply_stay_mode(
    inputs: dict[str, float | None], stay_mode: str, is_ward_only: bool = False
) -> dict[str, float | None]:
    """Update reference ICU and ward stay reductions according to stay_mode."""
    out = dict(inputs)
    if stay_mode == "off":
        out["delta_icu_days_ref"] = 0.0
        out["delta_ward_days_ref"] = 0.0
    elif stay_mode == "conservative":
        out["delta_icu_days_ref"] = 0.0 if is_ward_only else 0.2
        out["delta_ward_days_ref"] = 0.9
    elif stay_mode == "published_model":
        out["delta_icu_days_ref"] = 0.0 if is_ward_only else 3.6
        out["delta_ward_days_ref"] = 0.7
    elif stay_mode == "custom":
        pass
    else:
        raise ValueError(f"Unknown stay_mode: {stay_mode}")
    return out


def _validate_inputs(
    inputs: dict[str, float | None], settings: ModelSettings
) -> tuple[list[str], list[str]]:
    """Return (missing_inputs, validation_errors) for per-patient and annual fields."""
    errors: list[str] = []
    if settings.accounting_view not in ("full_accounting", "direct_cash"):
        errors.append("accounting_view must be 'full_accounting' or 'direct_cash'.")

    required = [
        "icu_days_usual",
        "ward_days_usual",
        "abx_days_usual",
        "pct_tests_per_patient",
        "delta_abx_days_ref",
        "delta_icu_days_ref",
        "delta_ward_days_ref",
        "cost_abx_day",
        "cost_pct_test",
    ]
    icu_pos = (inputs.get("icu_days_usual") or 0.0) > 0.0
    ward_pos = (inputs.get("ward_days_usual") or 0.0) > 0.0
    if settings.accounting_view == "full_accounting":
        if icu_pos:
            required.append("cost_icu_day")
        if ward_pos:
            required.append("cost_ward_day")

    a_ref = inputs.get("adherence_ref")
    scaling_on = (not settings.adherence_locked) and (a_ref is not None)
    if scaling_on:
        required.append("adherence_hospital")

    ref_stay_pos = (
        (icu_pos and (inputs.get("delta_icu_days_ref") or 0.0) > 0.0)
        or (ward_pos and (inputs.get("delta_ward_days_ref") or 0.0) > 0.0)
    )
    cdi_paused = settings.prevent_cdi_stay_double_count and ref_stay_pos
    if (
        settings.include_cdi
        and not cdi_paused
        and (inputs.get("delta_p_cdi_ref") or 0.0) > 0.0
    ):
        required.extend(["p_cdi_usual", "cost_cdi_case"])

    if (inputs.get("delta_p_amr_ref") or 0.0) > 0.0:
        required.extend(["p_amr_usual", "cost_amr_case"])
    elif (inputs.get("p_amr_usual") or 0.0) > 0.0:
        required.append("cost_amr_case")

    if (
        settings.apply_cpi_2025
        and settings.currency == "USD"
        and settings.preset_id not in SLIDE3_2019_PRESETS
    ):
        required.extend(["cpi_med_2017", "cpi_med_2025"])

    missing: list[str] = []
    seen_req: set[str] = set()
    for key in required:
        if key not in seen_req:
            seen_req.add(key)
            if inputs.get(key) is None:
                missing.append(key)

    for name, spec in PARAM_BY_NAME.items():
        val = inputs.get(name)
        if val is None:
            continue
        if not math.isfinite(val) or val < spec.min_value:
            errors.append(f"{spec.label} ({name}) must be >= {spec.min_value}.")
        elif spec.max_value is not None and val > spec.max_value:
            errors.append(f"{spec.label} ({name}) must be <= {spec.max_value}.")

    if scaling_on and (a_ref or 0.0) <= 0.0:
        errors.append("Reference study adherence (adherence_ref) must be > 0 when scaling is active.")

    return missing, errors


def _usd_base_year_label(inputs: dict[str, float | None], settings: ModelSettings) -> str:
    """Identify whether unscaled USD unit costs match 2017 Mewes or Slide 3 (2019 USD)."""
    abx = inputs.get("cost_abx_day") or 0.0
    pct = inputs.get("cost_pct_test") or 0.0
    cdi = inputs.get("cost_cdi_case") or 0.0
    if settings.preset_id in SLIDE3_2019_PRESETS:
        amr_active_b = (inputs.get("p_amr_usual") or 0.0) > 0.0 and inputs.get("cost_amr_case") is not None
        icu_b = settings.is_ward_only or abs((inputs.get("cost_icu_day") or 0.0) - 1944.06) < 1e-6
        ward_b = abs((inputs.get("cost_ward_day") or 0.0) - 1304.75) < 1e-6
        if not amr_active_b and icu_b and ward_b and abs(abx - 174.02) < 1e-6 and abs(pct - 95.81) < 1e-6 and abs(cdi - 3909.25) < 1e-6:
            return "2019 USD (Slide 3)"
    icu_ok = settings.is_ward_only or abs((inputs.get("cost_icu_day") or 0.0) - 1893.15) < 1e-6
    ward_ok = abs((inputs.get("cost_ward_day") or 0.0) - 1270.58) < 1e-6
    abx_ok = abs(abx - 57.13) < 1e-6 or abs(abx - 56.16) < 1e-6
    pct_ok = abs(pct - 49.66) < 1e-6
    cdi_ok = inputs.get("cost_cdi_case") is None or abs(cdi - 11287.72) < 1e-6
    if icu_ok and ward_ok and abx_ok and pct_ok and cdi_ok:
        return "2017 USD"
    return "Base USD"


def effective_unit_costs(
    inputs: dict[str, float | None], settings: ModelSettings
) -> tuple[dict[str, float], float, str]:
    """Compute effective unit costs after optional 2017-to-2025 US Medical Care CPI scaling."""
    cpi_mult = 1.0
    price_label = (
        "Local EUR (G-DRG)" if settings.currency == "EUR" else _usd_base_year_label(inputs, settings)
    )
    if (
        settings.currency == "USD"
        and settings.apply_cpi_2025
        and settings.preset_id not in SLIDE3_2019_PRESETS
    ):
        c17 = inputs.get("cpi_med_2017")
        c25 = inputs.get("cpi_med_2025")
        if c17 and c25 and c17 > 0 and c25 > 0:
            cpi_mult = c25 / c17
            price_label = f"2025 USD (BLS CPI x{cpi_mult:.3f})"

    raw_pct = inputs.get("cost_pct_test") or 0.0
    unscaled_pct = bool(settings.pct_test_unscaled_in_cpi)
    costs = {
        "icu": (inputs.get("cost_icu_day") or 0.0) * cpi_mult,
        "ward": (inputs.get("cost_ward_day") or 0.0) * cpi_mult,
        "abx": (inputs.get("cost_abx_day") or 0.0) * cpi_mult,
        "pct": raw_pct if unscaled_pct else raw_pct * cpi_mult,
        "cdi": (inputs.get("cost_cdi_case") or 0.0) * cpi_mult,
        "amr": (inputs.get("cost_amr_case") or 0.0) * cpi_mult,
    }
    return costs, cpi_mult, price_label


def run_model(
    inputs: dict[str, float | None], settings: ModelSettings | None = None
) -> ModelResult:
    """Run the per-patient and annual hospital PCT health economic model."""
    cfg = settings if settings is not None else ModelSettings()
    work_inputs = apply_stay_mode(inputs, cfg.stay_mode, is_ward_only=cfg.is_ward_only)
    missing, errors = _validate_inputs(work_inputs, cfg)
    if missing or errors:
        return ModelResult(
            can_compute=False,
            missing_inputs=missing,
            validation_errors=errors,
            currency=cfg.currency,
        )

    costs, cpi_mult, price_label = effective_unit_costs(work_inputs, cfg)

    icu_u = float(work_inputs["icu_days_usual"] or 0.0)
    ward_u = float(work_inputs["ward_days_usual"] or 0.0)
    full_avail = (icu_u <= 0.0 or work_inputs.get("cost_icu_day") is not None) and (
        ward_u <= 0.0 or work_inputs.get("cost_ward_day") is not None
    )
    abx_u = float(work_inputs["abx_days_usual"] or 0.0)
    p_cdi_u = float(work_inputs.get("p_cdi_usual") or 0.0)
    p_amr_u = float(work_inputs.get("p_amr_usual") or 0.0)
    n_pct = float(work_inputs["pct_tests_per_patient"] or 0.0)

    d_icu_ref = float(work_inputs["delta_icu_days_ref"] or 0.0)
    d_ward_ref = float(work_inputs["delta_ward_days_ref"] or 0.0)
    d_abx_ref = float(work_inputs["delta_abx_days_ref"] or 0.0)
    d_cdi_ref_raw = float(work_inputs.get("delta_p_cdi_ref") or 0.0)
    d_amr_ref_raw = float(work_inputs.get("delta_p_amr_ref") or 0.0)

    a_ref = work_inputs.get("adherence_ref")
    a_hosp = work_inputs.get("adherence_hospital")
    scaling_active = (
        (not cfg.adherence_locked) and (a_ref is not None) and (a_ref > 0.0) and (a_hosp is not None)
    )
    k = (float(a_hosp) / float(a_ref)) if scaling_active else 1.0  # type: ignore[arg-type]
    malley_warn = bool(scaling_active and a_hosp is not None and a_hosp < 0.84)

    raw_d_icu, raw_d_ward, raw_d_abx = k * d_icu_ref, k * d_ward_ref, k * d_abx_ref
    d_icu = min(icu_u, max(0.0, raw_d_icu))
    d_ward = min(ward_u, max(0.0, raw_d_ward))
    d_abx = min(abx_u, max(0.0, raw_d_abx))
    ref_has_stay = (
        (d_icu_ref if icu_u > 0.0 else 0.0) + (d_ward_ref if ward_u > 0.0 else 0.0)
    ) > 0.0

    cdi_has_cost = work_inputs.get("cost_cdi_case") is not None and p_cdi_u > 0.0
    if not cfg.include_cdi:
        cdi_status = "off"
        eff_d_cdi_ref = 0.0
        cdi_in_arms = False
    elif cfg.prevent_cdi_stay_double_count and ref_has_stay:
        cdi_status = "paused_stay_guard"
        eff_d_cdi_ref = 0.0
        cdi_in_arms = False
    elif not cdi_has_cost:
        cdi_status = "zero_or_missing"
        eff_d_cdi_ref = 0.0
        cdi_in_arms = False
    elif d_cdi_ref_raw <= 0.0:
        cdi_status = "zero_or_missing"
        eff_d_cdi_ref = 0.0
        cdi_in_arms = True
    else:
        cdi_status = "active"
        eff_d_cdi_ref = d_cdi_ref_raw
        cdi_in_arms = True

    amr_in_arms = (
        work_inputs.get("p_amr_usual") is not None
        and work_inputs.get("cost_amr_case") is not None
        and p_amr_u > 0.0
    )
    amr_active = bool(
        amr_in_arms and work_inputs.get("delta_p_amr_ref") is not None and d_amr_ref_raw > 0.0
    )
    eff_d_amr_ref = d_amr_ref_raw if amr_active else 0.0

    raw_d_cdi, raw_d_amr = k * eff_d_cdi_ref, k * eff_d_amr_ref
    d_cdi = min(p_cdi_u, max(0.0, raw_d_cdi)) if cdi_in_arms else 0.0
    d_amr = min(p_amr_u, max(0.0, raw_d_amr)) if amr_active else 0.0

    capped: list[str] = []
    if raw_d_icu > icu_u + 1e-12:
        capped.append("icu_days")
    if raw_d_ward > ward_u + 1e-12:
        capped.append("ward_days")
    if raw_d_abx > abx_u + 1e-12:
        capped.append("abx_days")
    if eff_d_cdi_ref > 0 and raw_d_cdi > p_cdi_u + 1e-12:
        capped.append("cdi_prob")
    if amr_active and raw_d_amr > p_amr_u + 1e-12:
        capped.append("amr_prob")

    u_icu_c, u_ward_c, u_abx_c = icu_u * costs["icu"], ward_u * costs["ward"], abx_u * costs["abx"]
    u_cdi_p = p_cdi_u if cdi_in_arms else 0.0
    u_amr_p = p_amr_u if amr_in_arms else 0.0
    u_cdi_c = u_cdi_p * costs["cdi"]
    u_amr_c = u_amr_p * costs["amr"]
    u_var_c = u_abx_c + u_cdi_c + u_amr_c
    u_tot_c = u_icu_c + u_ward_c + u_var_c

    p_icu_d, p_ward_d, p_abx_d = icu_u - d_icu, ward_u - d_ward, abx_u - d_abx
    p_cdi_p = (p_cdi_u - d_cdi) if cdi_in_arms else 0.0
    p_amr_p = (p_amr_u - d_amr) if amr_in_arms else 0.0

    p_icu_c, p_ward_c, p_abx_c = p_icu_d * costs["icu"], p_ward_d * costs["ward"], p_abx_d * costs["abx"]
    p_cdi_c = p_cdi_p * costs["cdi"]
    p_amr_c = p_amr_p * costs["amr"]
    p_test_c = n_pct * costs["pct"]
    p_var_c = p_abx_c + p_cdi_c + p_amr_c + p_test_c
    p_tot_c = p_icu_c + p_ward_c + p_var_c

    usual_arm = ArmBreakdown(
        icu_days=icu_u, ward_days=ward_u, abx_days=abx_u,
        cdi_prob=u_cdi_p, amr_prob=u_amr_p, pct_tests=0.0,
        icu_cost=u_icu_c, ward_cost=u_ward_c, abx_cost=u_abx_c,
        cdi_cost=u_cdi_c, amr_cost=u_amr_c, pct_test_cost=0.0,
        direct_variable_cost=u_var_c, total_accounting_cost=u_tot_c,
    )
    pct_arm = ArmBreakdown(
        icu_days=p_icu_d, ward_days=p_ward_d, abx_days=p_abx_d,
        cdi_prob=p_cdi_p, amr_prob=p_amr_p, pct_tests=n_pct,
        icu_cost=p_icu_c, ward_cost=p_ward_c, abx_cost=p_abx_c,
        cdi_cost=p_cdi_c, amr_cost=p_amr_c, pct_test_cost=p_test_c,
        direct_variable_cost=p_var_c, total_accounting_cost=p_tot_c,
    )

    abx_sav, cdi_sav, amr_sav = d_abx * costs["abx"], d_cdi * costs["cdi"], d_amr * costs["amr"]
    icu_val, ward_val = d_icu * costs["icu"], d_ward * costs["ward"]
    bed_val = icu_val + ward_val

    cash_gross = abx_sav + cdi_sav + amr_sav
    cash_net = cash_gross - p_test_c
    full_gross = cash_gross + bed_val
    full_net = full_gross - p_test_c
    headline_net = cash_net if cfg.accounting_view == "direct_cash" else full_net

    annual: AnnualResult | None = None
    n_pts = work_inputs.get("annual_eligible_patients")
    if n_pts is not None:
        n = float(n_pts)
        annual = AnnualResult(
            eligible_patients=n,
            usual_total_accounting_cost=u_tot_c * n,
            pct_total_accounting_cost=p_tot_c * n,
            test_cost_total=p_test_c * n,
            abx_saving_total=abx_sav * n,
            cdi_saving_total=cdi_sav * n,
            amr_saving_total=amr_sav * n,
            direct_cash_gross_saving=cash_gross * n,
            direct_cash_net_saving=cash_net * n,
            bed_day_capacity_value=bed_val * n,
            full_cost_diff_gross=full_gross * n,
            full_cost_diff_net=full_net * n,
            headline_net=headline_net * n,
            abx_days_saved=d_abx * n,
            icu_days_freed=d_icu * n,
            ward_days_freed=d_ward * n,
            total_bed_days_freed=(d_icu + d_ward) * n,
            cdi_cases_avoided=d_cdi * n,
            amr_cases_avoided=d_amr * n,
        )

    return ModelResult(
        can_compute=True, full_accounting_available=full_avail,
        currency=cfg.currency, price_year_label=price_label,
        cpi_multiplier=cpi_mult, adherence_scaling_active=scaling_active,
        adherence_factor_k=k, malley_low_adherence_warning=malley_warn,
        cdi_status=cdi_status, amr_active=amr_active, capped_resources=capped,
        usual_arm=usual_arm, pct_arm=pct_arm, test_cost_per_patient=p_test_c,
        abx_days_saved_per_patient=d_abx, icu_days_saved_per_patient=d_icu,
        ward_days_saved_per_patient=d_ward, bed_days_freed_per_patient=d_icu + d_ward,
        cdi_prob_saved_per_patient=d_cdi, amr_prob_saved_per_patient=d_amr,
        abx_saving_per_patient=abx_sav, cdi_saving_per_patient=cdi_sav,
        amr_saving_per_patient=amr_sav, icu_bed_value_per_patient=icu_val,
        ward_bed_value_per_patient=ward_val, bed_day_value_per_patient=bed_val,
        direct_cash_gross_per_patient=cash_gross, direct_cash_net_per_patient=cash_net,
        full_cost_diff_gross_per_patient=full_gross, full_cost_diff_net_per_patient=full_net,
        headline_net_per_patient=headline_net, annual=annual,
    )


__all__ = [
    "AnnualResult",
    "ArmBreakdown",
    "ModelResult",
    "ModelSettings",
    "SLIDE3_2019_PRESETS",
    "apply_stay_mode",
    "effective_unit_costs",
    "run_model",
]
