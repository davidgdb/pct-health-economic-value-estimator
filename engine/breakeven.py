"""Piecewise-linear break-even adherence, test-price, and ICU-day solvers.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

from dataclasses import dataclass

from engine.model import ModelSettings, apply_stay_mode, effective_unit_costs, run_model


@dataclass(frozen=True)
class BreakEvenResult:
    """Break-even adherence solution across piecewise-linear resource caps."""

    adherence: float | None
    reachable: bool
    cap_hit: bool
    reason: str


@dataclass(frozen=True)
class BreakEvenSummary:
    """Break-even thresholds for adherence and test price under both accounting views."""

    adherence_full: BreakEvenResult
    adherence_direct_cash: BreakEvenResult
    test_price_full: float | None
    test_price_direct_cash: float | None
    icu_days_needed_for_full_break_even: float | None


def _piecewise_solve_adherence(
    target_cost: float, a_ref: float, terms: list[tuple[float, float, float]]
) -> BreakEvenResult:
    """Solve sum_i min(B_i, (A / a_ref) * d_i) * c_i == target_cost."""
    if target_cost <= 1e-12:
        return BreakEvenResult(0.0, True, False, "Test cost is zero, so PCT breaks even at 0% adherence.")
    if a_ref <= 0.0:
        return BreakEvenResult(None, False, False, "Reference adherence A_ref is missing or zero.")

    active = [(b, d, c) for (b, d, c) in terms if b > 0.0 and d > 0.0 and c > 0.0]
    if not active:
        return BreakEvenResult(None, False, False, "No active positive savings terms exist to offset test cost.")

    max_saving = sum(b * c for (b, _, c) in active)
    if target_cost > max_saving + 1e-9:
        return BreakEvenResult(
            None, False, True, "Cannot break even even if every active resource hits zero."
        )

    caps: list[float] = []
    for b, d, _ in sorted(active, key=lambda t: t[0] / t[1]):
        k_cap = b / d
        if not caps or k_cap - caps[-1] > 1e-12:
            caps.append(k_cap)

    k_prev = 0.0
    sav_prev = 0.0
    for k_next in caps:
        slope = sum(d * c for (b, d, c) in active if (b / d) > k_prev + 1e-12)
        if slope <= 1e-12:
            break
        sav_next = sav_prev + slope * (k_next - k_prev)
        if target_cost <= sav_next + 1e-9:
            k_be = k_prev + max(0.0, target_cost - sav_prev) / slope
            a_be = k_be * a_ref
            reachable = a_be <= 1.0 + 1e-9
            cap_hit = k_prev > 1e-12
            if reachable:
                note = f"Requires at least {a_be * 100:.1f}% clinician adherence."
            else:
                note = f"Requires {a_be * 100:.1f}% adherence (>100%), so break-even is not reachable."
            return BreakEvenResult(a_be, reachable, cap_hit, note)
        k_prev = k_next
        sav_prev = sav_next

    return BreakEvenResult(None, False, True, "Break-even does not exist within resource caps.")


def solve_break_even_adherence(
    inputs: dict[str, float | None],
    settings: ModelSettings | None = None,
    view: str = "full_accounting",
) -> BreakEvenResult:
    """Compute exact break-even hospital adherence for full accounting or direct cash."""
    cfg = settings if settings is not None else ModelSettings()
    base = run_model(inputs, cfg)
    if not base.can_compute:
        return BreakEvenResult(None, False, False, "Model inputs are incomplete.")
    if view != "direct_cash" and not base.full_accounting_available:
        return BreakEvenResult(
            None, False, False, "Full accounting requires local ICU and ward bed-day tariffs."
        )
    work = apply_stay_mode(inputs, cfg.stay_mode, is_ward_only=cfg.is_ward_only)
    a_ref = work.get("adherence_ref")
    if cfg.adherence_locked or a_ref is None or a_ref <= 0.0:
        return BreakEvenResult(
            None,
            False,
            False,
            "Adherence scaling is locked at 1.0x (study reports no single A_ref).",
        )

    costs, _, _ = effective_unit_costs(work, cfg)
    icu_u = float(work["icu_days_usual"] or 0.0)
    ward_u = float(work["ward_days_usual"] or 0.0)
    d_icu_ref = float(work["delta_icu_days_ref"] or 0.0)
    d_ward_ref = float(work["delta_ward_days_ref"] or 0.0)
    ref_has_stay = ((d_icu_ref if icu_u > 0 else 0.0) + (d_ward_ref if ward_u > 0 else 0.0)) > 0.0

    cdi_sweep_active = bool(
        cfg.include_cdi
        and (work.get("p_cdi_usual") or 0.0) > 0.0
        and (work.get("delta_p_cdi_ref") or 0.0) > 0.0
        and work.get("cost_cdi_case") is not None
        and not (cfg.prevent_cdi_stay_double_count and ref_has_stay)
    )
    eff_cdi_ref = float(work.get("delta_p_cdi_ref") or 0.0) if cdi_sweep_active else 0.0
    eff_amr_ref = float(work.get("delta_p_amr_ref") or 0.0) if base.amr_active else 0.0

    direct_terms: list[tuple[float, float, float]] = [
        (float(work["abx_days_usual"] or 0.0), float(work["delta_abx_days_ref"] or 0.0), costs["abx"]),
        (float(work.get("p_cdi_usual") or 0.0) if cdi_sweep_active else 0.0, eff_cdi_ref, costs["cdi"]),
        (float(work.get("p_amr_usual") or 0.0) if base.amr_active else 0.0, eff_amr_ref, costs["amr"]),
    ]
    if view == "direct_cash":
        terms = direct_terms
    else:
        terms = [
            (icu_u, d_icu_ref, costs["icu"]),
            (ward_u, d_ward_ref, costs["ward"]),
            *direct_terms,
        ]
    return _piecewise_solve_adherence(base.test_cost_per_patient, float(a_ref), terms)


def solve_break_even_test_price(
    inputs: dict[str, float | None],
    settings: ModelSettings | None = None,
    view: str = "full_accounting",
) -> float | None:
    """Compute maximum PCT test price (in effective display currency) that breaks even.

    Note: when settings.apply_cpi_2025 is True, the returned figure is already in
    effective 2025 USD (matching compute_test_price_curve); pass pct_test_unscaled_in_cpi=True
    when substituting it directly into run_model.
    """
    cfg = settings if settings is not None else ModelSettings()
    res = run_model(inputs, cfg)
    if not res.can_compute:
        return None
    if view != "direct_cash" and not res.full_accounting_available:
        return None
    n_tests = float((inputs.get("pct_tests_per_patient")) or 0.0)
    if n_tests <= 0.0:
        return None
    gross = res.direct_cash_gross_per_patient if view == "direct_cash" else res.full_cost_diff_gross_per_patient
    return gross / n_tests


def compute_break_even_summary(
    inputs: dict[str, float | None], settings: ModelSettings | None = None
) -> BreakEvenSummary:
    """Compute adherence, test-price, and realized ICU-stay break-even metrics together."""
    cfg = settings if settings is not None else ModelSettings()
    res = run_model(inputs, cfg)
    adh_full = solve_break_even_adherence(inputs, cfg, view="full_accounting")
    adh_cash = solve_break_even_adherence(inputs, cfg, view="direct_cash")
    price_full = solve_break_even_test_price(inputs, cfg, view="full_accounting")
    price_cash = solve_break_even_test_price(inputs, cfg, view="direct_cash")

    icu_needed: float | None = None
    if res.can_compute and res.full_accounting_available:
        work = apply_stay_mode(inputs, cfg.stay_mode, is_ward_only=cfg.is_ward_only)
        costs, _, _ = effective_unit_costs(work, cfg)
        icu_u = float(work.get("icu_days_usual") or 0.0)
        if costs["icu"] > 0.0 and icu_u > 0.0:
            gap = res.test_cost_per_patient - res.direct_cash_gross_per_patient
            if gap <= 0.0 and res.bed_day_value_per_patient >= 0.0:
                icu_needed = 0.0
            elif res.adherence_scaling_active and res.adherence_factor_k <= 1e-12:
                icu_needed = None
            else:
                non_cdi_direct = res.abx_saving_per_patient + res.amr_saving_per_patient
                rem = (
                    max(0.0, res.test_cost_per_patient - non_cdi_direct - res.ward_bed_value_per_patient)
                    if (res.cdi_status == "active" and cfg.prevent_cdi_stay_double_count)
                    else max(0.0, gap - res.ward_bed_value_per_patient)
                )
                cand = rem / costs["icu"]
                icu_needed = cand if cand <= icu_u + 1e-9 else None

    return BreakEvenSummary(
        adherence_full=adh_full,
        adherence_direct_cash=adh_cash,
        test_price_full=price_full,
        test_price_direct_cash=price_cash,
        icu_days_needed_for_full_break_even=icu_needed,
    )
