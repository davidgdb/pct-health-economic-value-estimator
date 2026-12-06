"""Sensitivity analysis: tornado ranges, sweep curves, and two-way table.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass

from engine.breakeven import (
    BreakEvenResult,
    BreakEvenSummary,
    compute_break_even_summary,
    solve_break_even_adherence,
    solve_break_even_test_price,
)
from engine.model import ModelResult, ModelSettings, SLIDE3_2019_PRESETS, apply_stay_mode, run_model
from engine.params import PARAMS, STATUS_SEARCH_ONLY, default_ranges

SOURCED_ADHERENCE_GRID: tuple[float, ...] = (0.394, 0.44, 0.53, 0.648, 0.84, 0.908)
SOURCED_TEST_PRICE_GRID_USD: tuple[float, ...] = (27.22, 38.44, 49.66, 72.74, 95.81)

SEARCH_SUMMARY_BOUND_PARAMS: frozenset[str] = frozenset(
    {
        "icu_days_usual",
        "ward_days_usual",
        "pct_tests_per_patient",
        "cost_icu_day",
        "cost_ward_day",
        "cost_pct_test",
        "cost_cdi_case",
    }
)


@dataclass(frozen=True)
class TornadoRow:
    """One bar in a one-way tornado sensitivity chart."""

    param_name: str
    label: str
    unit: str
    base_input: float
    low_input: float
    high_input: float
    base_output: float
    output_at_low: float
    output_at_high: float
    spread: float
    source: str
    status: str


@dataclass(frozen=True)
class TwoWayTable:
    """Two-way sensitivity matrix of net per-patient value across test price and adherence."""

    adherence_cols: list[float]
    test_price_rows: list[float]
    cells_full_net: list[list[float]]
    cells_direct_cash_net: list[list[float]]
    currency: str
    adherence_locked: bool
    full_accounting_available: bool = True


def _metric(res: ModelResult, use_annual: bool) -> float:
    if use_annual and res.annual is not None:
        return res.annual.headline_net
    return res.headline_net_per_patient


def active_param_unit(param_name: str, cfg: ModelSettings, fallback: str) -> str:
    """Return effective display unit accounting for EUR and Slide 3 2019 USD presets."""
    if cfg.currency == "EUR" and param_name.startswith("cost_"):
        if fallback.startswith("EUR/"):
            return fallback
        if param_name == "cost_pct_test":
            return "EUR/test"
        return "EUR/case" if param_name in ("cost_cdi_case", "cost_amr_case") else "EUR/day"
    if cfg.preset_id in SLIDE3_2019_PRESETS and "(default 2017)" in fallback:
        if param_name == "cost_cdi_case":
            return "USD/case (Slide 3)"
        if param_name in ("cost_icu_day", "cost_ward_day", "cost_abx_day", "cost_pct_test"):
            return fallback.replace("(default 2017)", "(Slide 3 / 2019)")
    return fallback


def compute_tornado(
    inputs: dict[str, float | None],
    settings: ModelSettings | None = None,
    ranges: dict[str, tuple[float | None, float | None]] | None = None,
    use_annual: bool = False,
) -> list[TornadoRow]:
    """Run one-way sensitivity over all active parameters with valid (low, high) ranges."""
    cfg = settings if settings is not None else ModelSettings()
    base_res = run_model(inputs, cfg)
    if not base_res.can_compute:
        return []

    work = apply_stay_mode(inputs, cfg.stay_mode, is_ward_only=cfg.is_ward_only)
    rng_map = ranges if ranges is not None else default_ranges()
    base_val_out = _metric(base_res, use_annual)
    rows: list[TornadoRow] = []

    cdi_channel_available = (
        cfg.include_cdi
        and (work.get("p_cdi_usual") or 0.0) > 0.0
        and work.get("cost_cdi_case") is not None
        and base_res.cdi_status != "paused_stay_guard"
    )
    amr_channel_available = (
        (work.get("p_amr_usual") or 0.0) > 0.0 and work.get("cost_amr_case") is not None
    )

    for spec in PARAMS:
        key = spec.name
        if key in ("cpi_med_2017", "cpi_med_2025"):
            continue
        if key == "annual_eligible_patients" and not (use_annual and base_res.annual is not None):
            continue
        if key in ("adherence_hospital", "adherence_ref") and not base_res.adherence_scaling_active:
            continue
        if key == "adherence_ref" and (ranges is None or "adherence_ref" not in ranges):
            continue
        if key in ("p_cdi_usual", "cost_cdi_case") and base_res.cdi_status != "active":
            continue
        if key == "p_cdi_usual" and (ranges is None or "p_cdi_usual" not in ranges):
            continue
        if key == "delta_p_cdi_ref" and not cdi_channel_available:
            continue
        if key in ("p_amr_usual", "cost_amr_case") and not base_res.amr_active:
            continue
        if key == "delta_p_amr_ref" and not amr_channel_available:
            continue
        if key in ("icu_days_usual", "delta_icu_days_ref", "cost_icu_day") and (
            cfg.accounting_view == "direct_cash" or (work.get("icu_days_usual") or 0.0) <= 0.0
        ):
            continue
        if key in ("ward_days_usual", "delta_ward_days_ref", "cost_ward_day") and (
            cfg.accounting_view == "direct_cash" or (work.get("ward_days_usual") or 0.0) <= 0.0
        ):
            continue

        base_in = work.get(key)
        if base_in is None:
            continue

        row_unit = active_param_unit(key, cfg, spec.unit)
        row_source = spec.source
        row_status = (
            STATUS_SEARCH_ONLY
            if (ranges is None and key in SEARCH_SUMMARY_BOUND_PARAMS)
            else spec.status
        )
        if cfg.currency == "EUR" and key.startswith("cost_"):
            if ranges is None:
                continue
            row_status = "user entered"
        low_in, high_in = rng_map.get(key, (None, None))
        if low_in is None or high_in is None or high_in <= low_in:
            continue
        if ranges is None:
            orig_lo, orig_hi = float(low_in), float(high_in)
            low_in = min(orig_lo, float(base_in))
            high_in = max(orig_hi, float(base_in))
            if (low_in < orig_lo - 1e-12 or high_in > orig_hi + 1e-12) and key not in ("delta_icu_days_ref", "delta_ward_days_ref"):
                row_status = "user entered"

        run_cfg = cfg
        if key in ("delta_icu_days_ref", "delta_ward_days_ref") and cfg.stay_mode != "custom":
            run_cfg = dataclasses.replace(cfg, stay_mode="custom")

        low_res = run_model({**work, key: low_in}, run_cfg)
        high_res = run_model({**work, key: high_in}, run_cfg)
        if not low_res.can_compute or not high_res.can_compute:
            continue

        if (
            key in ("delta_icu_days_ref", "delta_ward_days_ref")
            and low_res.cdi_status == "active"
            and high_res.cdi_status == "paused_stay_guard"
        ):
            row_source = f"{row_source} (note: high bound triggers CDI stay double-count guard)"

        out_low = _metric(low_res, use_annual)
        out_high = _metric(high_res, use_annual)
        spread = abs(out_high - out_low)
        if spread < 1e-6:
            continue

        rows.append(
            TornadoRow(
                param_name=key,
                label=spec.label,
                unit=row_unit,
                base_input=float(base_in),
                low_input=float(low_in),
                high_input=float(high_in),
                base_output=base_val_out,
                output_at_low=out_low,
                output_at_high=out_high,
                spread=spread,
                source=row_source,
                status=row_status,
            )
        )

    rows.sort(key=lambda r: (-r.spread, r.param_name))
    return rows


def compute_adherence_curve(
    inputs: dict[str, float | None],
    settings: ModelSettings | None = None,
    steps: int = 41,
) -> list[dict[str, float]]:
    """Sweep hospital adherence from 0% to 100%, including exact cap kink points."""
    cfg = settings if settings is not None else ModelSettings()
    base = run_model(inputs, cfg)
    if not base.can_compute:
        return []
    work = apply_stay_mode(inputs, cfg.stay_mode, is_ward_only=cfg.is_ward_only)
    pts = [i / max(1, steps - 1) for i in range(max(2, steps))]
    a_ref = work.get("adherence_ref")
    if base.adherence_scaling_active and a_ref and a_ref > 0:
        for b_key, d_key in (
            ("icu_days_usual", "delta_icu_days_ref"),
            ("ward_days_usual", "delta_ward_days_ref"),
            ("abx_days_usual", "delta_abx_days_ref"),
            ("p_cdi_usual", "delta_p_cdi_ref"),
            ("p_amr_usual", "delta_p_amr_ref"),
        ):
            b_val = work.get(b_key)
            d_val = work.get(d_key)
            if b_val and d_val and b_val > 0 and d_val > 0:
                a_kink = (b_val / d_val) * a_ref
                if 0.0 < a_kink < 1.0:
                    pts.append(a_kink)
    pts = sorted(set(round(p, 6) for p in pts))
    out: list[dict[str, float]] = []
    for a in pts:
        r = run_model({**work, "adherence_hospital": a}, cfg)
        if r.can_compute:
            out.append(
                {
                    "adherence": a,
                    "full_cost_diff_net": r.full_cost_diff_net_per_patient,
                    "direct_cash_net": r.direct_cash_net_per_patient,
                    "headline_net": r.headline_net_per_patient,
                    "abx_days_saved": r.abx_days_saved_per_patient,
                }
            )
    return out


def compute_test_price_curve(
    inputs: dict[str, float | None],
    settings: ModelSettings | None = None,
    max_price: float = 120.0,
    steps: int = 25,
) -> list[dict[str, float]]:
    """Sweep PCT test price from 0 to max_price to show break-even price crossing."""
    cfg = settings if settings is not None else ModelSettings()
    base = run_model(inputs, cfg)
    if not base.can_compute:
        return []
    work = apply_stay_mode(inputs, cfg.stay_mode, is_ward_only=cfg.is_ward_only)
    unscaled_cfg = dataclasses.replace(cfg, pct_test_unscaled_in_cpi=True)
    out: list[dict[str, float]] = []
    for i in range(max(2, steps)):
        p = max_price * i / max(1, steps - 1)
        r = run_model({**work, "cost_pct_test": p}, unscaled_cfg)
        if r.can_compute:
            out.append(
                {
                    "test_price": p,
                    "full_cost_diff_net": r.full_cost_diff_net_per_patient,
                    "direct_cash_net": r.direct_cash_net_per_patient,
                    "headline_net": r.headline_net_per_patient,
                }
            )
    return out


def compute_two_way_table(
    inputs: dict[str, float | None],
    settings: ModelSettings | None = None,
    adherence_levels: list[float] | None = None,
    test_prices: list[float] | None = None,
) -> TwoWayTable:
    """Build a two-way sensitivity grid across PCT test price and hospital adherence."""
    cfg = settings if settings is not None else ModelSettings()
    base = run_model(inputs, cfg)
    if not base.can_compute:
        return TwoWayTable([], [], [], [], cfg.currency, not base.adherence_scaling_active, False)

    work = apply_stay_mode(inputs, cfg.stay_mode, is_ward_only=cfg.is_ward_only)
    adh_cols = (
        list(adherence_levels)
        if adherence_levels is not None
        else (
            list(SOURCED_ADHERENCE_GRID)
            if base.adherence_scaling_active
            else [float(work.get("adherence_hospital") or 1.0)]
        )
    )
    eval_prices: list[float]
    if test_prices is not None:
        price_rows = list(test_prices)
        eval_prices = list(test_prices)
    elif cfg.currency == "EUR":
        raw_p0 = work.get("cost_pct_test")
        p0 = float(raw_p0) if raw_p0 is not None else 50.0
        price_rows = [round(p0 * m, 2) for m in (0.5, 0.75, 1.0, 1.25, 1.5)]
        eval_prices = list(price_rows)
    elif abs(base.cpi_multiplier - 1.0) > 1e-9:
        eval_prices = [p * base.cpi_multiplier for p in SOURCED_TEST_PRICE_GRID_USD]
        price_rows = [round(ep, 2) for ep in eval_prices]
    else:
        price_rows = list(SOURCED_TEST_PRICE_GRID_USD)
        eval_prices = list(price_rows)

    unscaled_cfg = dataclasses.replace(cfg, pct_test_unscaled_in_cpi=True)
    cells_full: list[list[float]] = []
    cells_cash: list[list[float]] = []
    for p_eval in eval_prices:
        row_f: list[float] = []
        row_c: list[float] = []
        for a in adh_cols:
            trial_in = {**work, "cost_pct_test": p_eval}
            if base.adherence_scaling_active:
                trial_in["adherence_hospital"] = a
            r = run_model(trial_in, unscaled_cfg)
            row_f.append(r.full_cost_diff_net_per_patient)
            row_c.append(r.direct_cash_net_per_patient)
        cells_full.append(row_f)
        cells_cash.append(row_c)

    return TwoWayTable(
        adherence_cols=adh_cols,
        test_price_rows=price_rows,
        cells_full_net=cells_full if base.full_accounting_available else [],
        cells_direct_cash_net=cells_cash,
        currency=cfg.currency,
        adherence_locked=not base.adherence_scaling_active,
        full_accounting_available=base.full_accounting_available,
    )


__all__ = [
    "BreakEvenResult",
    "BreakEvenSummary",
    "SEARCH_SUMMARY_BOUND_PARAMS",
    "SOURCED_ADHERENCE_GRID",
    "SOURCED_TEST_PRICE_GRID_USD",
    "TornadoRow",
    "TwoWayTable",
    "active_param_unit",
    "compute_adherence_curve",
    "compute_break_even_summary",
    "compute_test_price_curve",
    "compute_tornado",
    "compute_two_way_table",
    "solve_break_even_adherence",
    "solve_break_even_test_price",
]
