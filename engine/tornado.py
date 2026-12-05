"""One-way tornado sensitivity analysis across sourced parameter bounds."""

from __future__ import annotations

from dataclasses import dataclass

from engine.model import ModelConfig, ModelResult, run_model
from engine.params import PARAMETER_SPECS, USD_2017_BOUNDS

# adherence_ref is coupled to delta_abx_days_ref in the reference trial and must not vary alone.
_EXCLUDED_TORNADO_PARAMS = frozenset({"adherence_ref"})


@dataclass(frozen=True)
class TornadoBar:
    """One-way sensitivity result for one parameter."""

    name: str
    label: str
    unit: str
    base_value: float
    low_value: float
    high_value: float
    net_at_base: float
    net_at_low: float
    net_at_high: float
    swing: float
    source: str
    status: str


def _eval_bound(
    inputs: dict[str, float | None],
    spec_name: str,
    spec_group: str,
    raw_val: float,
    is_2017: bool,
    cfg: ModelConfig,
    cpi_mult: float,
) -> ModelResult:
    """Run the model at one normalized low or high tornado bound."""
    unscale = (
        cfg.apply_cpi_2025
        and cpi_mult > 1.0
        and spec_group == "unit_costs"
        and not is_2017
        and not (spec_name == "cost_pct_test" and cfg.pct_test_price_unscaled_for_cpi)
    )
    bound_inputs = dict(inputs)
    bound_inputs[spec_name] = raw_val / cpi_mult if unscale else raw_val
    return run_model(bound_inputs, cfg)


def _tornado_unit(unit: str, group: str, spec_name: str, cfg: ModelConfig) -> str:
    if group != "unit_costs":
        return unit
    out = unit.replace("USD", cfg.currency)
    if cfg.currency != "USD":
        return out.replace(" (2017 base)", "")
    if not cfg.allow_cpi_2025:
        return out.replace("2017 base", "2019 base")
    if cfg.apply_cpi_2025 and not (spec_name == "cost_pct_test" and cfg.pct_test_price_unscaled_for_cpi):
        return out.replace("2017 base", "2025 CPI-adj.")
    return out


def compute_tornado(
    inputs: dict[str, float | None],
    config: ModelConfig | None = None,
    sources: dict[str, tuple[str, str]] | None = None,
) -> list[TornadoBar]:
    """Run one-way sensitivity across all parameters that have sourced bounds."""
    cfg = config or ModelConfig()
    base_res = run_model(inputs, cfg)
    if not base_res.cost_ready or base_res.department.total_net_cost_difference is None:
        return []
    net_base = base_res.department.total_net_cost_difference
    cpi_mult = base_res.cpi_multiplier

    bars: list[TornadoBar] = []
    for spec in PARAMETER_SPECS:
        if spec.name in _EXCLUDED_TORNADO_PARAMS:
            continue
        if cfg.currency != "USD" and spec.group == "unit_costs":
            continue
        base_val = inputs.get(spec.name)
        if base_val is None or (spec.low is None and spec.high is None):
            continue
        if spec.name in {"icu_days_usual", "ward_days_usual"} and float(base_val) == 0.0:
            continue
        low_val = spec.low if spec.low is not None else base_val
        high_val = spec.high if spec.high is not None else base_val
        if abs(high_val - low_val) < 1e-12:
            continue

        low_is_2017, high_is_2017 = USD_2017_BOUNDS.get(spec.name, (True, True))
        low_res = _eval_bound(inputs, spec.name, spec.group, float(low_val), low_is_2017, cfg, cpi_mult)
        high_res = _eval_bound(inputs, spec.name, spec.group, float(high_val), high_is_2017, cfg, cpi_mult)

        net_low = low_res.department.total_net_cost_difference
        net_high = high_res.department.total_net_cost_difference
        if net_low is None or net_high is None:
            continue

        swing = max(net_base, net_low, net_high) - min(net_base, net_low, net_high)
        if swing < 1e-9:
            continue

        eff_base = base_res.effective_unit_costs.get(spec.name) if spec.group == "unit_costs" else base_val
        eff_low = low_res.effective_unit_costs.get(spec.name) if spec.group == "unit_costs" else low_val
        eff_high = high_res.effective_unit_costs.get(spec.name) if spec.group == "unit_costs" else high_val
        src, status = sources.get(spec.name, (spec.source, spec.status)) if sources else (spec.source, spec.status)
        bars.append(
            TornadoBar(
                name=spec.name,
                label=spec.label,
                unit=_tornado_unit(spec.unit, spec.group, spec.name, cfg),
                base_value=float(eff_base if eff_base is not None else base_val),
                low_value=float(eff_low if eff_low is not None else low_val),
                high_value=float(eff_high if eff_high is not None else high_val),
                net_at_base=net_base,
                net_at_low=net_low,
                net_at_high=net_high,
                swing=swing,
                source=src,
                status=status,
            )
        )

    bars.sort(key=lambda b: b.swing, reverse=True)
    return bars
