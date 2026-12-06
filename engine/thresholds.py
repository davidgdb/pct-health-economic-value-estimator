"""Scenario comparison and 'What Must Be True' break-even flip-threshold solvers.

Uses only the Python standard library.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass

from engine.breakeven import (
    BreakEvenSummary,
    compute_break_even_summary,
    solve_break_even_adherence,
    solve_break_even_test_price,
)
from engine.model import (
    ModelResult,
    ModelSettings,
    apply_stay_mode,
    effective_unit_costs,
    run_model,
)
from engine.params import PARAM_BY_NAME, STATUS_SEARCH_ONLY, default_ranges
from engine.presets import PRESETS, load_preset
from engine.sensitivity import SEARCH_SUMMARY_BOUND_PARAMS, active_param_unit


@dataclass(frozen=True)
class FlipThresholdRow:
    """Single-parameter threshold value that flips active headline net value to zero."""

    param_name: str
    label: str
    unit: str
    current_value: float
    threshold_value: float | None
    direction: str
    low_bound: float | None
    high_bound: float | None
    within_sourced_range: bool | None
    reachable: bool
    status: str
    source: str
    note: str


@dataclass(frozen=True)
class ScenarioComparison:
    """Side-by-side comparison of two scenario presets and stay-mode configurations."""

    preset_a_id: str
    preset_a_label: str
    stay_a: str
    result_a: ModelResult
    breakeven_a: BreakEvenSummary
    preset_b_id: str
    preset_b_label: str
    stay_b: str
    result_b: ModelResult
    breakeven_b: BreakEvenSummary
    same_currency: bool
    delta_b_minus_a_full_net: float | None
    delta_b_minus_a_cash_net: float | None
    delta_b_minus_a_bed_days: float | None


def _in_bounds(val: float | None, lo: float | None, hi: float | None) -> bool | None:
    if val is None or lo is None or hi is None:
        return None
    return (lo - 1e-9) <= val <= (hi + 1e-9)


def _make_row(
    key: str,
    cur_val: float,
    th_val: float | None,
    direction: str,
    reachable: bool,
    rng_map: dict[str, tuple[float | None, float | None]],
    cfg: ModelSettings,
    note: str,
    uses_default_ranges: bool = True,
) -> FlipThresholdRow:
    spec = PARAM_BY_NAME[key]
    currency = cfg.currency
    lo, hi = (None, None) if (currency == "EUR" and key.startswith("cost_")) else rng_map.get(key, (None, None))
    unit = active_param_unit(key, cfg, spec.unit)
    eff_th = th_val if reachable else None
    if currency == "EUR" and key.startswith("cost_"):
        row_status = "user entered"
    elif uses_default_ranges and key in SEARCH_SUMMARY_BOUND_PARAMS:
        row_status = STATUS_SEARCH_ONLY
    else:
        row_status = spec.status
    return FlipThresholdRow(
        param_name=key,
        label=spec.label,
        unit=unit,
        current_value=cur_val,
        threshold_value=eff_th,
        direction=direction,
        low_bound=lo,
        high_bound=hi,
        within_sourced_range=_in_bounds(eff_th, lo, hi),
        reachable=reachable,
        status=row_status,
        source=spec.source,
        note=note,
    )


def compute_flip_thresholds(
    inputs: dict[str, float | None],
    settings: ModelSettings | None = None,
    ranges: dict[str, tuple[float | None, float | None]] | None = None,
) -> list[FlipThresholdRow]:
    """Compute exact parameter thresholds where active headline net per patient equals 0."""
    cfg = settings if settings is not None else ModelSettings()
    base = run_model(inputs, cfg)
    if not base.can_compute:
        return []

    work = apply_stay_mode(inputs, cfg.stay_mode, is_ward_only=cfg.is_ward_only)
    costs, cpi_mult, _ = effective_unit_costs(work, cfg)
    uses_def = ranges is None
    rng = ranges if ranges is not None else default_ranges()
    view = cfg.accounting_view
    gross = base.direct_cash_gross_per_patient if view == "direct_cash" else base.full_cost_diff_gross_per_patient
    k = base.adherence_factor_k
    rows: list[FlipThresholdRow] = []

    if base.adherence_scaling_active and work.get("adherence_hospital") is not None:
        be_adh = solve_break_even_adherence(work, cfg, view=view)
        rows.append(
            _make_row(
                "adherence_hospital",
                float(work["adherence_hospital"] or 0.0),
                be_adh.adherence,
                "at least",
                bool(be_adh.reachable and be_adh.adherence is not None),
                rng,
                cfg,
                be_adh.reason,
                uses_def,
            )
        )

    be_price_eff = solve_break_even_test_price(work, cfg, view=view)
    if be_price_eff is not None and work.get("cost_pct_test") is not None:
        th_p_in = be_price_eff if cfg.pct_test_unscaled_in_cpi else (be_price_eff / cpi_mult)
        cpi_note = (
            f"Max input price for net >= 0 (effective {be_price_eff:.2f} {base.price_year_label})."
            if abs(cpi_mult - 1.0) > 1e-9 and not cfg.pct_test_unscaled_in_cpi
            else "Max unit test price for net >= 0."
        )
        rows.append(
            _make_row(
                "cost_pct_test", float(work["cost_pct_test"] or 0.0), th_p_in,
                "at most", th_p_in >= 0.0, rng, cfg, cpi_note, uses_def,
            )
        )

    if costs["pct"] > 0.0 and work.get("pct_tests_per_patient") is not None:
        th_n = gross / costs["pct"]
        rows.append(
            _make_row(
                "pct_tests_per_patient", float(work["pct_tests_per_patient"] or 0.0), th_n,
                "at most", th_n >= 0.0, rng, cfg,
                f"Max serial tests/patient before test spend exceeds gross saving ({th_n:.2f} tests).",
                uses_def,
            )
        )

    if costs["abx"] > 0.0 and work.get("delta_abx_days_ref") is not None:
        abx_u = float(work["abx_days_usual"] or 0.0)
        need_abx_val = max(0.0, base.test_cost_per_patient - (gross - base.abx_saving_per_patient))
        d_abx_need = need_abx_val / costs["abx"]
        if need_abx_val <= 1e-12:
            rows.append(
                _make_row(
                    "delta_abx_days_ref", float(work["delta_abx_days_ref"] or 0.0), 0.0,
                    "at least", True, rng, cfg, "Other active savings already cover PCT test spend.", uses_def,
                )
            )
        elif k > 1e-12 and d_abx_need <= abx_u + 1e-9:
            rows.append(
                _make_row(
                    "delta_abx_days_ref", float(work["delta_abx_days_ref"] or 0.0), d_abx_need / k,
                    "at least", True, rng, cfg,
                    f"Requires {d_abx_need:.2f} realized antibiotic days saved per patient.", uses_def,
                )
            )
        else:
            rows.append(
                _make_row(
                    "delta_abx_days_ref", float(work["delta_abx_days_ref"] or 0.0), None,
                    "at least", False, rng, cfg,
                    "Exceeds baseline usual-care antibiotic days even at 0 days in PCT arm.", uses_def,
                )
            )

    p_cdi_u = float(work.get("p_cdi_usual") or 0.0)
    if (
        cfg.include_cdi
        and base.cdi_status != "paused_stay_guard"
        and costs["cdi"] > 0.0
        and p_cdi_u > 0.0
        and work.get("delta_p_cdi_ref") is not None
    ):
        need_cdi_val = max(0.0, base.test_cost_per_patient - (gross - base.cdi_saving_per_patient))
        d_cdi_need = need_cdi_val / costs["cdi"]
        if need_cdi_val <= 1e-12:
            rows.append(
                _make_row(
                    "delta_p_cdi_ref", float(work["delta_p_cdi_ref"] or 0.0), 0.0,
                    "at least", True, rng, cfg, "Non-CDI savings already cover PCT test spend.", uses_def,
                )
            )
        elif k > 1e-12 and d_cdi_need <= p_cdi_u + 1e-9:
            rows.append(
                _make_row(
                    "delta_p_cdi_ref", float(work["delta_p_cdi_ref"] or 0.0), d_cdi_need / k,
                    "at least", True, rng, cfg,
                    f"Requires {d_cdi_need * 100.0:.2f}pp realized C. difficile risk reduction.", uses_def,
                )
            )
        else:
            rows.append(
                _make_row(
                    "delta_p_cdi_ref", float(work["delta_p_cdi_ref"] or 0.0), None,
                    "at least", False, rng, cfg, "Exceeds baseline usual-care C. difficile probability.", uses_def,
                )
            )

    icu_u = float(work.get("icu_days_usual") or 0.0)
    ward_u = float(work.get("ward_days_usual") or 0.0)
    if view == "full_accounting" and base.full_accounting_available:
        custom_cfg = dataclasses.replace(cfg, stay_mode="custom")
        if icu_u > 0.0 and costs["icu"] > 0.0:
            zero_icu_res = run_model({**work, "delta_icu_days_ref": 0.0}, custom_cfg)
            cur_d_icu = float(work.get("delta_icu_days_ref") or 0.0)
            non_cdi_sav = (
                base.abx_saving_per_patient + base.amr_saving_per_patient + base.ward_bed_value_per_patient
            )
            in_guard_dip = cur_d_icu > 1e-12 and base.full_cost_diff_net_per_patient < -1e-9
            if not in_guard_dip and zero_icu_res.can_compute and zero_icu_res.full_cost_diff_net_per_patient >= -1e-9:
                guard_d = max(0.0, base.test_cost_per_patient - non_cdi_sav) / costs["icu"]
                if cfg.prevent_cdi_stay_double_count and zero_icu_res.cdi_status == "active" and guard_d > 1e-9 and k > 1e-12:
                    z_note = f"Already net-positive at 0.0d; if >0d pauses CDI, needs >= {guard_d / k:.3f}d at A_ref."
                else:
                    z_note = "Already breaks even at 0.0 ICU days saved."
                rows.append(_make_row("delta_icu_days_ref", cur_d_icu, 0.0, "at least", True, rng, cfg, z_note, uses_def))
            else:
                non_icu_sav = non_cdi_sav + (0.0 if cfg.prevent_cdi_stay_double_count else base.cdi_saving_per_patient)
                d_icu_need = max(0.0, base.test_cost_per_patient - non_icu_sav) / costs["icu"]
                if k > 1e-12 and d_icu_need <= icu_u + 1e-9:
                    dip_extra = " (or 0.0d to restore CDI credit)" if in_guard_dip and zero_icu_res.full_cost_diff_net_per_patient >= 0.0 else ""
                    rows.append(
                        _make_row(
                            "delta_icu_days_ref", cur_d_icu, d_icu_need / k, "at least", True, rng, cfg,
                            f"Requires {d_icu_need:.3f} realized ICU days saved (accounts for CDI stay guard){dip_extra}.",
                            uses_def,
                        )
                    )
                else:
                    rows.append(
                        _make_row("delta_icu_days_ref", cur_d_icu, None, "at least", False, rng, cfg, "Unreachable within baseline ICU stay.", uses_def)
                    )
        elif ward_u > 0.0 and costs["ward"] > 0.0:
            zero_w_res = run_model({**work, "delta_ward_days_ref": 0.0}, custom_cfg)
            cur_d_w = float(work.get("delta_ward_days_ref") or 0.0)
            non_cdi_w = base.abx_saving_per_patient + base.amr_saving_per_patient
            in_w_dip = cur_d_w > 1e-12 and base.full_cost_diff_net_per_patient < -1e-9
            if not in_w_dip and zero_w_res.can_compute and zero_w_res.full_cost_diff_net_per_patient >= -1e-9:
                guard_w = max(0.0, base.test_cost_per_patient - non_cdi_w) / costs["ward"]
                w_note = (
                    f"Already net-positive at 0.0d; if >0d pauses CDI, needs >= {guard_w / k:.3f}d at A_ref."
                    if (cfg.prevent_cdi_stay_double_count and zero_w_res.cdi_status == "active" and guard_w > 1e-9 and k > 1e-12)
                    else "Already breaks even at 0.0 ward days saved."
                )
                rows.append(_make_row("delta_ward_days_ref", cur_d_w, 0.0, "at least", True, rng, cfg, w_note, uses_def))
            else:
                non_w_sav = non_cdi_w + (0.0 if cfg.prevent_cdi_stay_double_count else base.cdi_saving_per_patient)
                d_w_need = max(0.0, base.test_cost_per_patient - non_w_sav) / costs["ward"]
                if k > 1e-12 and d_w_need <= ward_u + 1e-9:
                    rows.append(
                        _make_row(
                            "delta_ward_days_ref", cur_d_w, d_w_need / k, "at least", True, rng, cfg,
                            f"Requires {d_w_need:.3f} realized ward days saved (accounts for CDI stay guard).", uses_def,
                        )
                    )
                else:
                    rows.append(
                        _make_row("delta_ward_days_ref", cur_d_w, None, "at least", False, rng, cfg, "Unreachable within baseline ward stay.", uses_def)
                    )

    return rows


def compare_scenarios(
    preset_a_id: str,
    stay_a: str,
    preset_b_id: str,
    stay_b: str,
    accounting_view: str | None = None,
    extra_overrides_a: dict[str, float | None] | None = None,
    extra_overrides_b: dict[str, float | None] | None = None,
) -> ScenarioComparison:
    """Run two labelled presets side by side and compute matched-currency deltas."""
    in_a, cfg_a, _ = load_preset(preset_a_id, stay_mode_override=stay_a)
    in_b, cfg_b, _ = load_preset(preset_b_id, stay_mode_override=stay_b)
    if extra_overrides_a:
        in_a.update(extra_overrides_a)
    if extra_overrides_b:
        in_b.update(extra_overrides_b)
    if accounting_view in ("full_accounting", "direct_cash"):
        cfg_a = dataclasses.replace(cfg_a, accounting_view=accounting_view)
        cfg_b = dataclasses.replace(cfg_b, accounting_view=accounting_view)

    res_a = run_model(in_a, cfg_a)
    res_b = run_model(in_b, cfg_b)
    be_a = compute_break_even_summary(in_a, cfg_a)
    be_b = compute_break_even_summary(in_b, cfg_b)

    both_ok = res_a.can_compute and res_b.can_compute
    same_cur = both_ok and (res_a.currency == res_b.currency)
    return ScenarioComparison(
        preset_a_id=preset_a_id,
        preset_a_label=PRESETS[preset_a_id].label,
        stay_a=stay_a,
        result_a=res_a,
        breakeven_a=be_a,
        preset_b_id=preset_b_id,
        preset_b_label=PRESETS[preset_b_id].label,
        stay_b=stay_b,
        result_b=res_b,
        breakeven_b=be_b,
        same_currency=same_cur,
        delta_b_minus_a_full_net=(
            res_b.full_cost_diff_net_per_patient - res_a.full_cost_diff_net_per_patient
            if (same_cur and res_a.full_accounting_available and res_b.full_accounting_available)
            else None
        ),
        delta_b_minus_a_cash_net=(
            res_b.direct_cash_net_per_patient - res_a.direct_cash_net_per_patient
            if same_cur
            else None
        ),
        delta_b_minus_a_bed_days=(
            res_b.bed_days_freed_per_patient - res_a.bed_days_freed_per_patient
            if both_ok
            else None
        ),
    )


__all__ = [
    "FlipThresholdRow",
    "ScenarioComparison",
    "compare_scenarios",
    "compute_flip_thresholds",
]
