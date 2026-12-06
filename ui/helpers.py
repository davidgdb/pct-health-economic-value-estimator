"""Shared formatting, metadata provenance tracking, and state helpers for the UI.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

from collections.abc import MutableMapping
from typing import Any

import streamlit as st

from engine.model import ModelResult
from engine.params import (
    PARAM_BY_NAME,
    PARAMS,
    STATUS_AI_CONFIRMED,
    STATUS_AI_UNCONFIRMED,
    STATUS_NO_SOURCE,
    STATUS_USER_ENTERED,
)

SOURCE_USER_ENTERED = "Local hospital user input"
PARAM_WIDGET_KEYS: frozenset[str] = frozenset(
    {f"input_{spec.name}" for spec in PARAMS}
    | {
        "adv_study_anchor",
        "adv_include_cdi",
        "adv_cdi_guard",
        "adv_cpi_2025",
    }
)


def fmt_money(value: float | None, currency: str = "USD", signed: bool = False) -> str:
    """Format a monetary value in USD or EUR using plain ASCII characters."""
    if value is None:
        return "empty"
    sign = ""
    if value < -1e-9:
        sign = "-"
    elif signed and value > 1e-9:
        sign = "+"
    mag = f"{abs(value):,.2f}"
    if currency == "EUR":
        return f"{sign}EUR {mag}"
    return f"{sign}${mag}"


def fmt_input_val(value: float | None, is_probability: bool = False) -> str:
    """Format an input value or empty marker for tables and captions."""
    if value is None:
        return "empty (None)"
    if is_probability:
        return f"{value:.4f} ({value * 100.0:.2f}%)"
    return f"{value:,.4g}"


def accounting_basis_label(view: str) -> str:
    """Return plain-English label for the headline accounting basis switch."""
    if view == "direct_cash":
        return "Direct variable cash savings (pharmacy, lab, infection spend only)"
    return "Full accounting cost difference (includes bed-day capacity value)"


def values_differ(
    val: float | None, base_val: float | None, tol: float = 1e-6
) -> bool:
    """Return True when val differs from base_val beyond tolerance."""
    if val is None and base_val is None:
        return False
    if val is None or base_val is None:
        return True
    return abs(float(val) - float(base_val)) > tol


def sync_param_value(
    name: str,
    new_val: float | None,
    inputs: dict[str, float | None],
    baseline_inputs: dict[str, float | None],
    meta: dict[str, dict[str, str]],
    baseline_meta: dict[str, dict[str, str]],
) -> bool:
    """Update inputs[name] and meta[name] only when the widget value actually changed."""
    prev_val = inputs.get(name)
    if not values_differ(new_val, prev_val, tol=1e-6):
        return False
    inputs[name] = new_val
    base_entry = baseline_meta.get(name, {})
    unit = meta.get(name, {}).get("unit") or base_entry.get("unit", PARAM_BY_NAME[name].unit)
    if new_val is None:
        meta[name] = {
            "source": base_entry.get("source", PARAM_BY_NAME[name].source),
            "status": STATUS_NO_SOURCE,
            "unit": unit,
        }
    elif not values_differ(new_val, baseline_inputs.get(name), tol=1e-6):
        meta[name] = dict(base_entry)
    else:
        meta[name] = {
            "source": SOURCE_USER_ENTERED,
            "status": STATUS_USER_ENTERED,
            "unit": unit,
        }
    return True


def clear_input_widget_keys(
    state: MutableMapping[str, Any], param_names: list[str] | None = None
) -> None:
    """Remove cached parameter widget keys so reloaded preset values take effect."""
    if param_names is None:
        to_drop = [k for k in list(state.keys()) if str(k) in PARAM_WIDGET_KEYS]
    else:
        allowed = {f"input_{name}" for name in param_names} & PARAM_WIDGET_KEYS
        to_drop = [k for k in allowed if k in state]
    for key in to_drop:
        state.pop(key, None)


def _missing_cost_unit(key: str, spec_unit: str, currency: str) -> str:
    """Return currency-appropriate unit string for missing-input warnings."""
    if currency == "EUR" and key.startswith("cost_"):
        if key == "cost_pct_test":
            return "EUR/test"
        return "EUR/case" if key in ("cost_cdi_case", "cost_amr_case") else "EUR/day"
    return spec_unit


def render_missing_inputs_warning(result: ModelResult) -> None:
    """Display a clear warning listing missing local inputs or validation errors."""
    lines: list[str] = [
        "Calculation paused until required local hospital inputs are entered:"
    ]
    for key in result.missing_inputs:
        spec = PARAM_BY_NAME.get(key)
        if spec is not None:
            u_lbl = _missing_cost_unit(key, spec.unit, result.currency)
            lines.append(
                f"- **{spec.label}** (`{key}`, unit: {u_lbl}, status: {STATUS_NO_SOURCE})"
            )
        else:
            lines.append(f"- `{key}` (status: {STATUS_NO_SOURCE})")
    for err in result.validation_errors:
        lines.append(f"- Validation check: {err}")
    st.warning("\n".join(lines))
