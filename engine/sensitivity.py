"""Sensitivity analysis, exact piecewise break-even, and two-way tables."""

from __future__ import annotations

from dataclasses import dataclass

from engine.model import ModelConfig, ModelResult, run_model
from engine.tornado import TornadoBar, compute_tornado

__all__ = [
    "AdherenceCurvePoint",
    "BreakEvenAdherenceResult",
    "TornadoBar",
    "TwoWayGrid",
    "break_even_adherence",
    "break_even_test_price",
    "compute_adherence_curve",
    "compute_tornado",
    "compute_two_way_grid",
]


@dataclass(frozen=True)
class BreakEvenAdherenceResult:
    """Result of exact piecewise linear break-even adherence search."""

    adherence: float | None
    status: str  # "ok", "above_100pct", "always_breaks_even", "impossible", "locked_no_a_ref", "missing_costs"
    test_cost_per_patient: float | None
    max_possible_gross_saving: float | None
    note: str


@dataclass(frozen=True)
class AdherenceCurvePoint:
    """One point on the adherence vs net saving curve."""

    adherence: float
    gross_saving: float
    pct_test_cost: float
    net_per_patient: float
    direct_cash_net_per_patient: float
    delta_abx_days: float
    cdi_status: str


@dataclass(frozen=True)
class TwoWayGrid:
    """Two-way net savings table across hospital adherence and PCT test price."""

    adherence_values: list[float]
    test_prices: list[float]
    net_per_patient_rows: list[list[float | None]]
    direct_cash_net_rows: list[list[float | None]]


def _effective_reduction_terms(
    inputs: dict[str, float | None],
    base_res: ModelResult,
    cfg: ModelConfig,
) -> tuple[list[tuple[float, float, float]], float, float]:
    """Return active (baseline, ref_delta, effective_unit_cost) terms, a_ref, and test_cost."""
    costs = base_res.effective_unit_costs
    a_ref = inputs.get("adherence_ref")
    if a_ref is None or not base_res.cost_ready or cfg.lock_adherence_scaling:
        return [], float(a_ref or 0.0), float(base_res.pct_arm.pct_test_cost or 0.0)

    c_icu = costs["cost_icu_day"] or 0.0
    c_ward = costs["cost_ward_day"] or 0.0
    c_abx = costs["cost_abx_day"] or 0.0
    c_cdi = costs["cost_cdi_case"] or 0.0
    c_amr = costs["cost_amr_case"] or 0.0

    terms: list[tuple[float, float, float]] = [
        (base_res.usual_arm.icu_days, float(inputs.get("delta_icu_days_ref") or 0.0), c_icu),
        (base_res.usual_arm.ward_days, float(inputs.get("delta_ward_days_ref") or 0.0), c_ward),
        (base_res.usual_arm.abx_days, float(inputs.get("delta_abx_days_ref") or 0.0), c_abx),
    ]
    if base_res.cdi_status == "active":
        terms.append(
            (base_res.usual_arm.cdi_prob, float(inputs.get("delta_p_cdi_ref") or 0.0), c_cdi)
        )
    if base_res.amr_active:
        terms.append(
            (base_res.usual_arm.amr_prob, float(inputs.get("delta_p_amr_ref") or 0.0), c_amr)
        )
    test_cost = float(base_res.pct_arm.pct_test_cost or 0.0)
    return terms, float(a_ref), test_cost


def break_even_adherence(
    inputs: dict[str, float | None],
    config: ModelConfig | None = None,
) -> BreakEvenAdherenceResult:
    """Solve S(A) = C_test exactly across piecewise cap kinks."""
    cfg = config or ModelConfig()
    base_res = run_model(inputs, cfg)
    if not base_res.cost_ready:
        return BreakEvenAdherenceResult(
            adherence=None,
            status="missing_costs",
            test_cost_per_patient=None,
            max_possible_gross_saving=None,
            note="Enter missing unit costs to compute break-even adherence.",
        )

    if cfg.lock_adherence_scaling or inputs.get("adherence_ref") is None:
        return BreakEvenAdherenceResult(
            adherence=None,
            status="locked_no_a_ref",
            test_cost_per_patient=base_res.pct_arm.pct_test_cost,
            max_possible_gross_saving=base_res.department.total_gross_cost_difference,
            note="Study has no single reference adherence A_ref; adherence scaling is locked at 1.0x.",
        )

    terms, a_ref, test_cost = _effective_reduction_terms(inputs, base_res, cfg)
    max_saving = sum(base * cost for base, delta_ref, cost in terms if delta_ref > 0.0 and cost > 0.0)

    if test_cost <= 0.0:
        return BreakEvenAdherenceResult(
            adherence=0.0,
            status="always_breaks_even",
            test_cost_per_patient=test_cost,
            max_possible_gross_saving=max_saving,
            note="PCT test cost is zero, so net cost difference is never negative.",
        )

    active_terms = [
        (base, delta_ref, cost, a_ref * (base / delta_ref))
        for base, delta_ref, cost in terms
        if base > 0.0 and delta_ref > 0.0 and cost > 0.0
    ]
    if not active_terms or max_saving + 1e-12 < test_cost:
        return BreakEvenAdherenceResult(
            adherence=None,
            status="impossible",
            test_cost_per_patient=test_cost,
            max_possible_gross_saving=max_saving,
            note="Maximum possible capped saving is below the upfront PCT test cost.",
        )

    raw_kinks = sorted({0.0, *(cap_a for _, _, _, cap_a in active_terms)})
    kinks: list[float] = []
    for k_val in raw_kinks:
        if not kinks or k_val - kinks[-1] > 1e-12:
            kinks.append(k_val)

    def _gross_at(adh: float) -> float:
        k = adh / a_ref
        return sum(cost * min(base, k * delta_ref) for base, delta_ref, cost, _ in active_terms)

    for idx, a_left in enumerate(kinks):
        s_left = _gross_at(a_left)
        slope = sum(
            (cost * delta_ref / a_ref)
            for _, delta_ref, cost, cap_a in active_terms
            if cap_a > a_left + 1e-12
        )
        if slope <= 0.0:
            continue
        a_right = kinks[idx + 1] if idx + 1 < len(kinks) else float("inf")
        s_right = _gross_at(a_right) if a_right < float("inf") else max_saving
        if s_left <= test_cost <= s_right + 1e-12:
            a_be = a_left + max(0.0, test_cost - s_left) / slope
            if a_be <= 1.0 + 1e-12:
                a_clamped = min(1.0, a_be)
                return BreakEvenAdherenceResult(
                    adherence=a_clamped,
                    status="ok",
                    test_cost_per_patient=test_cost,
                    max_possible_gross_saving=max_saving,
                    note=f"Hospital breaks even at {a_clamped * 100:.1f}% adherence.",
                )
            return BreakEvenAdherenceResult(
                adherence=a_be,
                status="above_100pct",
                test_cost_per_patient=test_cost,
                max_possible_gross_saving=max_saving,
                note=f"Theoretical break-even ({a_be * 100:.1f}%) exceeds 100% adherence.",
            )

    return BreakEvenAdherenceResult(
        adherence=None,
        status="impossible",
        test_cost_per_patient=test_cost,
        max_possible_gross_saving=max_saving,
        note="Break-even adherence does not exist under these inputs.",
    )


def break_even_test_price(
    inputs: dict[str, float | None],
    config: ModelConfig | None = None,
    direct_cash_only: bool = False,
) -> float | None:
    """Maximum effective PCT test price (in active display year) at zero net saving."""
    probe = dict(inputs)
    if probe.get("cost_pct_test") is None:
        probe["cost_pct_test"] = 0.0
    res = run_model(probe, config)
    tests = res.pct_arm.pct_tests
    if not res.cost_ready or tests <= 0.0:
        return None
    gross = (
        res.department.direct_cash_gross_saving
        if direct_cash_only
        else res.department.total_gross_cost_difference
    )
    if gross is None:
        return None
    return gross / tests


def compute_adherence_curve(
    inputs: dict[str, float | None],
    config: ModelConfig | None = None,
    steps: int = 21,
) -> list[AdherenceCurvePoint]:
    """Compute net and direct cash savings across adherence from 0% to 100%."""
    cfg = config or ModelConfig()
    if steps < 2:
        steps = 2
    grid = {round(i / (steps - 1), 6) for i in range(steps)}
    current_a = inputs.get("adherence_hospital")
    if current_a is not None and 0.0 <= current_a <= 1.0:
        grid.add(float(current_a))
    be = break_even_adherence(inputs, cfg)
    if be.adherence is not None and 0.0 <= be.adherence <= 1.0:
        grid.add(float(be.adherence))
    base_res = run_model(inputs, cfg)
    terms, a_ref, _ = _effective_reduction_terms(inputs, base_res, cfg)
    for base, delta_ref, cost in terms:
        if base > 0.0 and delta_ref > 0.0 and cost > 0.0 and a_ref > 0.0:
            cap_a = a_ref * (base / delta_ref)
            if 0.0 < cap_a < 1.0:
                grid.add(round(cap_a, 6))

    points: list[AdherenceCurvePoint] = []
    for adh in sorted(grid):
        trial_inputs = dict(inputs)
        trial_inputs["adherence_hospital"] = adh
        res = run_model(trial_inputs, cfg)
        if not res.cost_ready:
            continue
        points.append(
            AdherenceCurvePoint(
                adherence=adh,
                gross_saving=float(res.department.total_gross_cost_difference or 0.0),
                pct_test_cost=float(res.department.lab_cost or 0.0),
                net_per_patient=float(res.department.total_net_cost_difference or 0.0),
                direct_cash_net_per_patient=float(res.department.direct_cash_net_saving or 0.0),
                delta_abx_days=res.delta_abx_days,
                cdi_status=res.cdi_status,
            )
        )
    return points


def compute_two_way_grid(
    inputs: dict[str, float | None],
    config: ModelConfig | None = None,
    adherence_values: list[float] | None = None,
    test_prices: list[float] | None = None,
) -> TwoWayGrid:
    """Compute a two-way adherence x PCT test price net-saving grid."""
    cfg = config or ModelConfig()
    base_res = run_model(inputs, cfg)
    cpi_mult = base_res.cpi_multiplier
    scale_price = cfg.apply_cpi_2025 and cpi_mult > 1.0 and not cfg.pct_test_price_unscaled_for_cpi

    adhs = adherence_values if adherence_values is not None else [0.394, 0.53, 0.648, 0.84, 0.908]
    if test_prices is not None:
        prices = list(test_prices)
    elif scale_price:
        prices = [27.22, round(49.66 * cpi_mult, 2), 95.81]
    else:
        prices = [27.22, 49.66, 95.81]

    net_rows: list[list[float | None]] = []
    cash_rows: list[list[float | None]] = []
    for adh in adhs:
        net_row: list[float | None] = []
        cash_row: list[float | None] = []
        for eff_price in prices:
            cell_inputs = dict(inputs)
            cell_inputs["adherence_hospital"] = adh
            cell_inputs["cost_pct_test"] = (eff_price / cpi_mult) if scale_price else eff_price
            res = run_model(cell_inputs, cfg)
            net_row.append(res.department.total_net_cost_difference)
            cash_row.append(res.department.direct_cash_net_saving)
        net_rows.append(net_row)
        cash_rows.append(cash_row)

    return TwoWayGrid(
        adherence_values=list(adhs),
        test_prices=prices,
        net_per_patient_rows=net_rows,
        direct_cash_net_rows=cash_rows,
    )
