"""Seeded probabilistic sensitivity analysis across sourced parameter ranges.

Pure Python (stdlib random only). Only parameters with verified [low, high]
bounds in engine/params.py are sampled. Unsourced fields (annual patients, AMR,
missing German EUR unit costs) are never invented.
"""

from __future__ import annotations

from dataclasses import dataclass
import random

from engine.model import ModelConfig, run_model
from engine.params import PARAMETER_SPECS, PARAMS, USD_2017_BOUNDS

_NEVER_SAMPLE = frozenset({"adherence_ref", "annual_eligible_patients", "p_amr_usual", "delta_p_amr_ref"})


@dataclass(frozen=True)
class ProbabilisticResult:
    """Summary statistics and sample draws from a seeded Monte Carlo run."""

    cost_ready: bool
    seed: int
    n_runs: int
    sampled_params: list[str]
    net_mean: float | None
    net_median: float | None
    net_p05: float | None
    net_p95: float | None
    prob_cost_saving: float | None
    cash_net_mean: float | None
    cash_net_p05: float | None
    cash_net_p95: float | None
    prob_cash_saving: float | None
    samples_net: list[float]
    samples_cash_net: list[float]
    note: str


def _quantile(sorted_vals: list[float], q: float) -> float:
    """Linear-interpolation quantile on a non-empty sorted list."""
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    pos = q * (n - 1)
    lo = int(pos)
    hi = min(n - 1, lo + 1)
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def _sample_triangular(rng: random.Random, low: float, high: float, base: float) -> float:
    """Sample triangular(low, high, mode) with mode clamped inside [low, high]."""
    mode = min(high, max(low, base))
    return rng.triangular(low, high, mode)


def run_probabilistic_sensitivity(
    inputs: dict[str, float | None],
    config: ModelConfig | None = None,
    n_runs: int = 500,
    seed: int = 42,
    include_stay_uncertainty: bool = False,
) -> ProbabilisticResult:
    """Run seeded triangular Monte Carlo draws across sourced [low, high] bounds."""
    if n_runs < 1:
        raise ValueError(f"n_runs must be >= 1, got {n_runs}")

    cfg = config or ModelConfig()
    base_res = run_model(inputs, cfg)
    if not base_res.cost_ready:
        return ProbabilisticResult(
            cost_ready=False,
            seed=seed,
            n_runs=n_runs,
            sampled_params=[],
            net_mean=None,
            net_median=None,
            net_p05=None,
            net_p95=None,
            prob_cost_saving=None,
            cash_net_mean=None,
            cash_net_p05=None,
            cash_net_p95=None,
            prob_cash_saving=None,
            samples_net=[],
            samples_cash_net=[],
            note="Enter missing unit costs to run probabilistic sensitivity.",
        )

    cpi_mult = base_res.cpi_multiplier
    icu_usual = base_res.usual_arm.icu_days
    ward_usual = base_res.usual_arm.ward_days
    delta_icu_ref = float(inputs.get("delta_icu_days_ref") or 0.0)
    delta_ward_ref = float(inputs.get("delta_ward_days_ref") or 0.0)
    icu_stay_active = icu_usual > 0.0 and (include_stay_uncertainty or delta_icu_ref > 0.0)
    ward_stay_active = ward_usual > 0.0 and (include_stay_uncertainty or delta_ward_ref > 0.0)

    stay_will_suppress_cdi = (
        include_stay_uncertainty
        and cfg.prevent_cdi_stay_double_count
        and (icu_usual > 0.0 or ward_usual > 0.0)
    )
    sampled_specs = []
    for spec in PARAMETER_SPECS:
        if spec.name in _NEVER_SAMPLE:
            continue
        if spec.name == "delta_icu_days_ref" and not (include_stay_uncertainty and icu_usual > 0.0):
            continue
        if spec.name == "delta_ward_days_ref" and not (include_stay_uncertainty and ward_usual > 0.0):
            continue
        if spec.name in {"icu_days_usual", "cost_icu_day"} and not icu_stay_active:
            continue
        if spec.name in {"ward_days_usual", "cost_ward_day"} and not ward_stay_active:
            continue
        if spec.name == "adherence_hospital" and not base_res.adherence_scaling_active:
            continue
        if spec.group == "unit_costs" and cfg.currency != "USD":
            continue
        if spec.name == "cost_amr_case" and not base_res.amr_active:
            continue
        if spec.name in {"p_cdi_usual", "cost_cdi_case"} and (
            stay_will_suppress_cdi
            or base_res.cdi_status in {"off_by_user", "zero_or_missing"}
            or (not include_stay_uncertainty and base_res.cdi_status != "active")
        ):
            continue
        base_val = inputs.get(spec.name)
        if base_val is None or spec.low is None or spec.high is None:
            continue
        if spec.high <= spec.low:
            continue
        sampled_specs.append(spec)

    rng = random.Random(seed)
    samples_net: list[float] = []
    samples_cash: list[float] = []

    for _ in range(n_runs):
        draw_inputs = dict(inputs)
        for spec in sampled_specs:
            base_val = float(inputs[spec.name] or 0.0)
            low_val = float(spec.low)  # type: ignore[arg-type]
            high_val = float(spec.high)  # type: ignore[arg-type]

            if cfg.apply_cpi_2025 and cpi_mult > 1.0 and spec.group == "unit_costs":
                low_2017, high_2017 = USD_2017_BOUNDS.get(spec.name, (True, True))
                unscale_allowed = not (
                    spec.name == "cost_pct_test" and cfg.pct_test_price_unscaled_for_cpi
                )
                if not low_2017 and unscale_allowed:
                    low_val = low_val / cpi_mult
                if not high_2017 and unscale_allowed:
                    high_val = high_val / cpi_mult

            lo = min(low_val, high_val)
            hi = max(low_val, high_val)
            draw = lo if hi <= lo else _sample_triangular(rng, lo, hi, base_val)
            if spec.max_value is not None:
                draw = min(spec.max_value, draw)
            draw = max(spec.min_value, draw)
            draw_inputs[spec.name] = draw

        res = run_model(draw_inputs, cfg)
        if res.department.total_net_cost_difference is not None and res.department.direct_cash_net_saving is not None:
            samples_net.append(res.department.total_net_cost_difference)
            samples_cash.append(res.department.direct_cash_net_saving)

    sorted_net = sorted(samples_net)
    sorted_cash = sorted(samples_cash)
    count = len(samples_net)
    if count == 0:
        return ProbabilisticResult(
            cost_ready=False,
            seed=seed,
            n_runs=0,
            sampled_params=[s.name for s in sampled_specs],
            net_mean=None,
            net_median=None,
            net_p05=None,
            net_p95=None,
            prob_cost_saving=None,
            cash_net_mean=None,
            cash_net_p05=None,
            cash_net_p95=None,
            prob_cash_saving=None,
            samples_net=[],
            samples_cash_net=[],
            note="No valid cost-ready draws were produced.",
        )
    if include_stay_uncertainty and (icu_usual > 0.0 or ward_usual > 0.0):
        icu_hi = PARAMS["delta_icu_days_ref"].high or 0.0
        ward_hi = PARAMS["delta_ward_days_ref"].high or 0.0
        parts = []
        if icu_usual > 0.0:
            parts.append(f"0 to {icu_hi:.1f}d ICU")
        if ward_usual > 0.0:
            parts.append(f"0 to {ward_hi:.1f}d ward")
        suffix = "; CDI paused to avoid double count" if stay_will_suppress_cdi else ""
        stay_note = f"including stay uncertainty ({' / '.join(parts)}{suffix})"
    else:
        stay_note = "stay switch held fixed"
    return ProbabilisticResult(
        cost_ready=True,
        seed=seed,
        n_runs=count,
        sampled_params=[s.name for s in sampled_specs],
        net_mean=sum(samples_net) / count,
        net_median=_quantile(sorted_net, 0.50),
        net_p05=_quantile(sorted_net, 0.05),
        net_p95=_quantile(sorted_net, 0.95),
        prob_cost_saving=sum(1 for v in samples_net if v >= 0.0) / count,
        cash_net_mean=sum(samples_cash) / count,
        cash_net_p05=_quantile(sorted_cash, 0.05),
        cash_net_p95=_quantile(sorted_cash, 0.95),
        prob_cash_saving=sum(1 for v in samples_cash if v >= 0.0) / count,
        samples_net=samples_net,
        samples_cash_net=samples_cash,
        note=f"{count} seeded triangular draws (seed={seed}, {len(sampled_specs)} sourced ranges, {stay_note}).",
    )
