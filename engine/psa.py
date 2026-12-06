"""Seeded Monte Carlo probabilistic sensitivity analysis (PSA) over sourced ranges.

Uses only the Python standard library (random.Random triangular draws). Never
invents ranges for parameters whose low or high bound is missing in PARAMS.csv,
and holds the reference trial adherence anchor fixed by default.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import dataclasses
import random
from dataclasses import dataclass, field

from engine.model import ModelSettings, apply_stay_mode, run_model
from engine.params import PARAMS, default_ranges


@dataclass(frozen=True)
class PSAResult:
    """Summary statistics and draw distribution for a seeded probabilistic run."""

    can_compute: bool
    full_accounting_available: bool
    seed: int
    n_draws: int
    currency: str
    price_year_label: str
    sampled_params: list[str] = field(default_factory=list)
    fixed_without_range: list[str] = field(default_factory=list)
    widened_to_active_params: list[str] = field(default_factory=list)
    mean_full_net: float = 0.0
    p05_full_net: float = 0.0
    p50_full_net: float = 0.0
    p95_full_net: float = 0.0
    prob_positive_full: float = 0.0
    mean_cash_net: float = 0.0
    p05_cash_net: float = 0.0
    p50_cash_net: float = 0.0
    p95_cash_net: float = 0.0
    prob_positive_cash: float = 0.0
    draws_headline: list[float] = field(default_factory=list)


def _quantile(sorted_vals: list[float], q: float) -> float:
    """Compute linear-interpolated quantile q in [0, 1] on a non-empty sorted list."""
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    if n == 1:
        return sorted_vals[0]
    pos = q * (n - 1)
    lo_idx = int(pos)
    hi_idx = min(n - 1, lo_idx + 1)
    frac = pos - lo_idx
    return sorted_vals[lo_idx] * (1.0 - frac) + sorted_vals[hi_idx] * frac


def run_seeded_psa(
    inputs: dict[str, float | None],
    settings: ModelSettings | None = None,
    ranges: dict[str, tuple[float | None, float | None]] | None = None,
    n_draws: int = 1000,
    seed: int = 42,
    include_stay_ranges_when_off: bool = False,
    hold_adherence_fixed: bool = False,
) -> PSAResult:
    """Run deterministic seeded triangular Monte Carlo draws across sourced bounds."""
    cfg = settings if settings is not None else ModelSettings()
    base = run_model(inputs, cfg)
    if not base.can_compute or n_draws <= 0:
        return PSAResult(
            can_compute=False,
            full_accounting_available=False,
            seed=seed,
            n_draws=max(0, n_draws),
            currency=cfg.currency,
            price_year_label=base.price_year_label,
        )

    work = apply_stay_mode(inputs, cfg.stay_mode, is_ward_only=cfg.is_ward_only)
    rng_map = ranges if ranges is not None else default_ranges()

    sample_specs: list[tuple[str, float, float, float]] = []
    sampled_names: list[str] = []
    fixed_names: list[str] = []
    widened_names: list[str] = []

    sample_stay = (cfg.stay_mode != "off") or include_stay_ranges_when_off
    icu_active = (work.get("icu_days_usual") or 0.0) > 0.0
    ward_active = (work.get("ward_days_usual") or 0.0) > 0.0

    for spec in PARAMS:
        key = spec.name
        if key in ("annual_eligible_patients", "cpi_med_2017", "cpi_med_2025"):
            continue
        if key in ("adherence_hospital", "adherence_ref") and not base.adherence_scaling_active:
            continue
        if key == "adherence_hospital" and hold_adherence_fixed:
            fixed_names.append(key)
            continue
        if key == "adherence_ref" and (ranges is None or "adherence_ref" not in ranges):
            fixed_names.append(key)
            continue
        if key in ("p_cdi_usual", "delta_p_cdi_ref", "cost_cdi_case"):
            if base.cdi_status != "active" or (
                sample_stay and cfg.prevent_cdi_stay_double_count and (icu_active or ward_active)
            ):
                continue
            if key == "p_cdi_usual" and (ranges is None or "p_cdi_usual" not in ranges):
                fixed_names.append(key)
                continue
        if key in ("p_amr_usual", "delta_p_amr_ref", "cost_amr_case") and not base.amr_active:
            continue
        if key in ("icu_days_usual", "delta_icu_days_ref", "cost_icu_day"):
            if not icu_active or not base.full_accounting_available:
                continue
            if not sample_stay:
                if key == "delta_icu_days_ref":
                    fixed_names.append(key)
                continue
        if key in ("ward_days_usual", "delta_ward_days_ref", "cost_ward_day"):
            if not ward_active or not base.full_accounting_available:
                continue
            if not sample_stay:
                if key == "delta_ward_days_ref":
                    fixed_names.append(key)
                continue

        val = work.get(key)
        if val is None:
            continue
        if cfg.currency == "EUR" and key.startswith("cost_") and ranges is None:
            fixed_names.append(key)
            continue

        lo, hi = rng_map.get(key, (None, None))
        if lo is None or hi is None or hi <= lo:
            fixed_names.append(key)
            continue

        f_val = float(val)
        eff_lo = min(float(lo), f_val)
        eff_hi = max(float(hi), f_val)
        if eff_lo < float(lo) - 1e-12 or eff_hi > float(hi) + 1e-12:
            widened_names.append(key)
        sample_specs.append((key, eff_lo, eff_hi, f_val))
        sampled_names.append(key)

    eval_cfg = dataclasses.replace(cfg, stay_mode="custom") if sample_stay else cfg
    prng = random.Random(seed)
    full_draws: list[float] = []
    cash_draws: list[float] = []
    head_draws: list[float] = []

    for _ in range(n_draws):
        draw_in = dict(work)
        for key, lo, hi, mode in sample_specs:
            draw_in[key] = prng.triangular(lo, hi, mode)
        res = run_model(draw_in, eval_cfg)
        if res.can_compute:
            full_draws.append(res.full_cost_diff_net_per_patient)
            cash_draws.append(res.direct_cash_net_per_patient)
            head_draws.append(res.headline_net_per_patient)

    if not cash_draws:
        return PSAResult(
            can_compute=False,
            full_accounting_available=base.full_accounting_available,
            seed=seed,
            n_draws=0,
            currency=cfg.currency,
            price_year_label=base.price_year_label,
            sampled_params=sampled_names,
            fixed_without_range=fixed_names,
            widened_to_active_params=widened_names,
        )

    m = len(cash_draws)
    s_full = sorted(full_draws)
    s_cash = sorted(cash_draws)
    fa = base.full_accounting_available

    return PSAResult(
        can_compute=True,
        full_accounting_available=fa,
        seed=seed,
        n_draws=m,
        currency=cfg.currency,
        price_year_label=base.price_year_label,
        sampled_params=sampled_names,
        fixed_without_range=fixed_names,
        widened_to_active_params=widened_names,
        mean_full_net=(sum(full_draws) / m) if fa else 0.0,
        p05_full_net=_quantile(s_full, 0.05) if fa else 0.0,
        p50_full_net=_quantile(s_full, 0.50) if fa else 0.0,
        p95_full_net=_quantile(s_full, 0.95) if fa else 0.0,
        prob_positive_full=(sum(1 for x in full_draws if x > 0.0) / m) if fa else 0.0,
        mean_cash_net=sum(cash_draws) / m,
        p05_cash_net=_quantile(s_cash, 0.05),
        p50_cash_net=_quantile(s_cash, 0.50),
        p95_cash_net=_quantile(s_cash, 0.95),
        prob_positive_cash=sum(1 for x in cash_draws if x > 0.0) / m,
        draws_headline=head_draws,
    )


__all__ = ["PSAResult", "run_seeded_psa"]
