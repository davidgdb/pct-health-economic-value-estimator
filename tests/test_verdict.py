"""Tests for the plain-words verdict shown at the top of the Calculator.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.model import run_model
from engine.presets import load_preset
from engine.sensitivity import compute_break_even_summary
from ui.views_calc import build_verdict


def _base():
    inputs, settings, _ = load_preset("us_icu_cost_a_task2")
    return inputs, settings, run_model(inputs, settings)


def test_base_case_numbers_are_unchanged():
    inputs, settings, result = _base()
    assert round(result.headline_net_per_patient, 2) == 46.56
    be = compute_break_even_summary(inputs, settings).adherence_full
    assert round(be.adherence * 100.0, 1) == 44.6


def test_verdict_positive_mentions_break_even():
    _, _, result = _base()
    big, text, positive = build_verdict(result, 0.446)
    assert big == "+$46.56 per patient"
    assert positive
    assert "saves money" in text
    assert "44.6%" in text


def test_verdict_negative_and_no_break_even():
    inputs, settings, _ = _base()
    inputs = dict(inputs)
    inputs["cost_pct_test"] = 500.0
    result = run_model(inputs, settings)
    big, text, positive = build_verdict(result, None)
    assert big.startswith("-$")
    assert not positive
    assert "costs more" in text
    assert "pays for itself" not in text


def test_verdict_names_the_basis():
    _, _, result = _base()
    _, text_full, _ = build_verdict(result, 0.446, basis="full_accounting")
    _, text_cash, _ = build_verdict(result, 0.446, basis="direct_cash")
    assert "freed hospital beds" in text_full
    assert "cash only" in text_cash


def test_verdict_negative_gives_next_step():
    inputs, settings, _ = _base()
    inputs = dict(inputs)
    inputs["cost_pct_test"] = 100.0
    result = run_model(inputs, settings)
    be = compute_break_even_summary(inputs, settings)
    assert not be.adherence_full.reachable
    _, text, positive = build_verdict(
        result, None, adherence_unreachable=True, price_limit=be.test_price_full
    )
    assert not positive
    assert "does not pay" in text
    assert "$58.97" in text
    assert "101.0%" not in text


def test_verdict_german():
    _, _, result = _base()
    big, text, _ = build_verdict(result, 0.446, lang="de")
    assert big == "+$46.56 pro Patient"
    assert "spart" in text
    assert "44.6%" in text
