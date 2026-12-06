"""Unit tests for break-even solvers, sensitivity analyses, validation, and presets.

Every formula test works out the expected values step by step by hand in its
docstring before asserting engine outputs.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import (
    PRESETS,
    SOURCED_ADHERENCE_GRID,
    SOURCED_TEST_PRICE_GRID_USD,
    build_mewes_validation,
    compute_adherence_curve,
    compute_break_even_summary,
    compute_test_price_curve,
    compute_tornado,
    compute_two_way_table,
    load_preset,
    run_model,
    solve_break_even_adherence,
    solve_break_even_test_price,
)


def test_break_even_adherence_piecewise_and_unreachable_cases() -> None:
    """Verify exact piecewise-linear break-even adherence and unreachable cases by hand.

    Hand-worked step-by-step calculations (preset us_icu_cost_a_task2, A_ref = 0.53):
    1. Base case ($49.66/test -> target test cost = 5 * 49.66 = $248.30):
       - Segment 1 slope per unit k:
         ABX (2.0 * 57.13 = $114.26) + CDI (0.016 * 11,287.72 = $180.60352) = $294.86352
       - First resource cap is CDI at k_cap = 0.025 / 0.016 = 1.5625 (A = 82.8125%),
         where cumulative saving = 1.5625 * 294.86352 = $460.72425 >= $248.30.
       - Break-even stays in Segment 1 (cap_hit = False):
         k_be = 248.30 / 294.86352 = 0.8420845007
         A_be = 0.53 * 248.30 / 294.86352 = 131.599 / 294.86352 = 0.4463047853 (44.63%)
         reachable = True, cap_hit = False.

    2. High test price ($95.81/test -> target test cost = 5 * 95.81 = $479.05):
       - Target $479.05 exceeds Segment 1 ceiling $460.72425 at k_cap = 1.5625 (A = 82.8125%),
         where CDI caps at 0.025 * 11,287.72 = $282.193 and ABX gives 1.5625 * 114.26 = $178.53125.
       - Remaining cost in Segment 2 (only ABX active, slope = $114.26 per unit k):
         rem = 479.05 - 460.72425 = $18.32575 (equivalently total ABX needed = 479.05 - 282.193 = $196.857)
         k_be = 1.5625 + 18.32575 / 114.26 = 196.857 / 114.26 = 1.7228863994
         A_be = 0.53 * (196.857 / 114.26) = 104.33421 / 114.26 = 0.9131297917 (91.31%)
         reachable = True, cap_hit = True.

    3. Drug-only (include_cdi=False, target = $248.30, ABX slope = $114.26):
       - k_be = 248.30 / 114.26 = 2.1731139506
       - A_be = 0.53 * 248.30 / 114.26 = 1.1517503938 (115.18% > 100%)
       - reachable = False, cap_hit = False.

    4. Non-existent break-even cases:
       - Zero savings terms (delta_abx_days_ref=0.0 and include_cdi=False) -> adherence is None.
       - Test cost $20,000 (5 * $4,000) > max baseline cap ($399.91 + $282.193 = $682.103)
         -> adherence is None, reachable = False, cap_hit = True.
       - adherence_locked=True -> adherence is None, reachable = False.
    """
    inputs, settings, _ = load_preset("us_icu_cost_a_task2")

    be_base = solve_break_even_adherence(inputs, settings)
    assert be_base.reachable is True
    assert be_base.cap_hit is False
    assert be_base.adherence == pytest.approx(0.53 * 248.30 / 294.86352, rel=1e-9)
    assert be_base.adherence == pytest.approx(0.4463, abs=1e-4)
    # Plug exact break-even adherence back into run_model to verify net == 0.
    check_base = run_model({**inputs, "adherence_hospital": be_base.adherence}, settings)
    assert check_base.full_cost_diff_net_per_patient == pytest.approx(0.0, abs=1e-8)

    high_price_in = {**inputs, "cost_pct_test": 95.81}
    be_high = solve_break_even_adherence(high_price_in, settings)
    assert be_high.reachable is True
    assert be_high.cap_hit is True
    assert be_high.adherence == pytest.approx(0.53 * (479.05 - 282.193) / 114.26, rel=1e-9)
    check_high = run_model({**high_price_in, "adherence_hospital": be_high.adherence}, settings)
    assert "cdi_prob" in check_high.capped_resources
    assert check_high.full_cost_diff_net_per_patient == pytest.approx(0.0, abs=1e-8)

    drug_only_cfg = dataclasses.replace(settings, include_cdi=False)
    be_drug = solve_break_even_adherence(inputs, drug_only_cfg)
    assert be_drug.reachable is False
    assert be_drug.cap_hit is False
    assert be_drug.adherence == pytest.approx(0.53 * 248.30 / 114.26, rel=1e-9)
    assert be_drug.adherence == pytest.approx(1.1518, abs=1e-4)

    be_zero_terms = solve_break_even_adherence({**inputs, "delta_abx_days_ref": 0.0}, drug_only_cfg)
    assert be_zero_terms.adherence is None
    assert be_zero_terms.reachable is False

    be_exceed_cap = solve_break_even_adherence({**inputs, "cost_pct_test": 4000.0}, settings)
    assert be_exceed_cap.adherence is None
    assert be_exceed_cap.reachable is False
    assert be_exceed_cap.cap_hit is True

    locked_cfg = dataclasses.replace(settings, adherence_locked=True)
    be_locked = solve_break_even_adherence(inputs, locked_cfg)
    assert be_locked.adherence is None
    assert be_locked.reachable is False


def test_break_even_test_price_and_summary() -> None:
    """Verify break-even PCT test price by hand and when test count is zero.

    Hand-worked step-by-step calculation (preset us_icu_cost_a_task2):
    - Gross saving per patient = $114.26 (ABX) + $180.60352 (CDI) = $294.86352
    - Serial PCT tests per patient = 5.0
    - Break-even price per test = 294.86352 / 5.0 = $58.972704
    - If pct_tests_per_patient == 0.0 -> break-even price is None (division by zero guard).
    - On Cost Table B ($95.81/test -> $479.05 test cost, $348.04 ABX saving, CDI pauses
      when stay > 0), ICU days needed for full break-even = (479.05 - 348.04) / 1,944.06
      = 131.01 / 1,944.06 = 0.0673899 days.
    """
    inputs, settings, _ = load_preset("us_icu_cost_a_task2")
    be_price = solve_break_even_test_price(inputs, settings)
    assert be_price is not None
    assert be_price == pytest.approx(294.86352 / 5.0, rel=1e-9)
    assert be_price == pytest.approx(58.972704, abs=1e-6)

    zero_net = run_model({**inputs, "cost_pct_test": be_price}, settings)
    assert zero_net.full_cost_diff_net_per_patient == pytest.approx(0.0, abs=1e-8)

    assert solve_break_even_test_price({**inputs, "pct_tests_per_patient": 0.0}, settings) is None

    summary_a = compute_break_even_summary(inputs, settings)
    assert summary_a.test_price_full == pytest.approx(58.972704, abs=1e-6)
    assert summary_a.icu_days_needed_for_full_break_even == pytest.approx(0.0, abs=1e-9)

    in_b, cfg_b, _ = load_preset("us_icu_cost_b_slide3")
    summary_b = compute_break_even_summary(in_b, cfg_b)
    assert summary_b.icu_days_needed_for_full_break_even == pytest.approx(131.01 / 1944.06, rel=1e-6)


def test_tornado_sorting_and_hand_worked_cost_pct_test_bar() -> None:
    """Verify one-way tornado sorting and the exact spread for cost_pct_test.

    Hand-worked step-by-step calculation for cost_pct_test on us_icu_cost_a_task2:
    - Gross saving fixed at $294.86352; 5 tests per patient.
    - At low_input = $27.22 (CMS CLFS):
      test cost = 5 * $27.22 = $136.10
      output_at_low = 294.86352 - 136.10 = +$158.76352
    - At high_input = $95.81 (Slide 3 Table B):
      test cost = 5 * $95.81 = $479.05
      output_at_high = 294.86352 - 479.05 = -$184.18648
    - Spread = |(-184.18648) - 158.76352| = 342.95 = 5 * (95.81 - 27.22).
    """
    inputs, settings, _ = load_preset("us_icu_cost_a_task2")
    rows = compute_tornado(inputs, settings)

    assert len(rows) >= 6
    for idx in range(len(rows) - 1):
        assert rows[idx].spread >= rows[idx + 1].spread

    by_name = {r.param_name: r for r in rows}
    assert "cost_pct_test" in by_name
    pct_row = by_name["cost_pct_test"]
    assert pct_row.low_input == pytest.approx(27.22, abs=1e-6)
    assert pct_row.high_input == pytest.approx(95.81, abs=1e-6)
    assert pct_row.output_at_low == pytest.approx(158.76352, abs=1e-5)
    assert pct_row.output_at_high == pytest.approx(-184.18648, abs=1e-5)
    assert pct_row.spread == pytest.approx(342.95, abs=1e-5)

    # Inactive channels (AMR, CPI indices, empty annual N) must not appear in base tornado.
    assert "p_amr_usual" not in by_name
    assert "cost_amr_case" not in by_name
    assert "cpi_med_2025" not in by_name
    assert "annual_eligible_patients" not in by_name


def test_two_way_table_dimensions_and_exact_cells() -> None:
    """Verify two-way sensitivity grid dimensions, sourced axes, and exact cell values.

    Hand-worked cell checks on us_icu_cost_a_task2:
    - Sourced test price rows (5): [27.22, 38.44, 49.66, 72.74, 95.81]
    - Sourced adherence cols (6):  [0.394, 0.44, 0.53, 0.648, 0.84, 0.908]
    - Cell (price=$27.22, A=0.53): 294.86352 - 5 * 27.22 = +$158.76352
    - Cell (price=$49.66, A=0.394): 219.2004136 - 248.30 = -$29.0995864
    - Cell (price=$49.66, A=0.53):  294.86352 - 248.30   = +$46.56352
    - Cell (price=$49.66, A=0.908): 477.9440943 - 248.30 = +$229.6440943
    - Cell (price=$95.81, A=0.53):  294.86352 - 5 * 95.81 = -$184.18648
    """
    inputs, settings, _ = load_preset("us_icu_cost_a_task2")
    table = compute_two_way_table(inputs, settings)

    assert table.adherence_locked is False
    assert table.adherence_cols == list(SOURCED_ADHERENCE_GRID)
    assert table.test_price_rows == list(SOURCED_TEST_PRICE_GRID_USD)
    assert len(table.cells_full_net) == 5
    assert all(len(row) == 6 for row in table.cells_full_net)

    assert table.cells_full_net[0][2] == pytest.approx(158.76352, abs=1e-5)
    assert table.cells_full_net[2][0] == pytest.approx(-29.0995864, abs=1e-4)
    assert table.cells_full_net[2][2] == pytest.approx(46.56352, abs=1e-5)
    assert table.cells_full_net[2][5] == pytest.approx(229.6440943, abs=1e-4)
    assert table.cells_full_net[4][2] == pytest.approx(-184.18648, abs=1e-5)

    # Sweep curves also include exact kink point (0.025 / 0.016 * 0.53 = 0.828125).
    adh_curve = compute_adherence_curve(inputs, settings)
    assert any(abs(pt["adherence"] - 0.828125) < 1e-5 for pt in adh_curve)
    price_curve = compute_test_price_curve(inputs, settings)
    assert len(price_curve) == 25
    assert price_curve[0]["full_cost_diff_net"] == pytest.approx(294.86352, abs=1e-5)


def test_mewes_validation_report_and_all_five_presets() -> None:
    """Verify Mewes 2019 validation rebuild and all five scenario presets by hand.

    Hand-worked Mewes et al. (2019) sepsis validation (2017 USD):
    1. Hospital-stay saving check:
       - 3.6 ICU days * $1,893.15/d  = $6,815.340
       - 0.7 ward days * $1,270.58/d =   $889.406
       - Engine stay saving = 6,815.340 + 889.406 = $7,704.746 vs published $7,704.75
         (gap = -$0.004, |gap_percent| = 0.00005% < 0.01%).
    2. Partial total saving check (from inputs recorded in team notes, CDI paused):
       - Stay ($7,704.746) + ABX (5.83 * $57.13 = $333.0679) - PCT (5 * $49.66 = $248.30)
         = $7,789.5139 vs published $11,310.57
       - Dollar gap = 7,789.5139 - 11,310.57 = -$3,521.0561
       - Percent gap = (-3,521.0561 / 11,310.57) * 100 = -31.13067% (-31.13%).
       - can_fully_rebuild_total is False with >= 4 missing resource lines listed.

    Hand-worked checks for all 5 presets:
    - us_icu_cost_a_task2:      +$46.56352
    - us_icu_cost_b_slide3:     2*174.02 (348.04) + 0.016*3909.25 (62.548) - 5*95.81 (479.05) = -$68.462
    - us_ward_lrti_cost_a_task2: 2.4*56.16 (134.784) + 180.60352 - 248.30 = +$67.08752
    - us_ward_lrti_cost_b_slide3: 2.4*174.02 (417.648) + 62.548 - 479.05 = +$1.146
    - de_icu_drg_tab1: starts incomplete (empty EUR costs -> can_compute is False),
      then computes +103.00 EUR when local EUR costs (50 ABX, 25 PCT, 8000 CDI) are entered:
      2.0*50 (100) + 0.016*8000 (128) - 5*25 (125) = +103.00 EUR.
    """
    report = build_mewes_validation()
    assert report.can_fully_rebuild_total is False
    assert len(report.missing_inputs_for_full_mewes_total) >= 4

    assert report.stay_saving_check.engine_value == pytest.approx(7704.746, abs=1e-4)
    assert report.stay_saving_check.target_value == pytest.approx(7704.75, abs=1e-4)
    assert abs(report.stay_saving_check.gap_percent) < 0.01
    assert report.stay_saving_check.is_complete_rebuild is True

    assert report.total_saving_check.engine_value == pytest.approx(7789.5139, abs=1e-4)
    assert report.total_saving_check.target_value == pytest.approx(11310.57, abs=1e-4)
    assert report.total_saving_check.gap_percent == pytest.approx(-31.1307, abs=0.01)
    assert report.total_saving_check.is_complete_rebuild is False

    assert report.hand_worked_base_check.engine_value == pytest.approx(46.56352, abs=1e-6)
    assert abs(report.hand_worked_base_check.gap_dollars) < 1e-9

    expected_us_nets = {
        "us_icu_cost_a_task2": 46.56352,
        "us_icu_cost_b_slide3": -68.462,
        "us_ward_lrti_cost_a_task2": 67.08752,
        "us_ward_lrti_cost_b_slide3": 1.146,
    }
    assert set(PRESETS.keys()) == set(expected_us_nets.keys()) | {"de_icu_drg_tab1"}

    for pid, expected_net in expected_us_nets.items():
        p_in, p_cfg, _ = load_preset(pid)
        p_res = run_model(p_in, p_cfg)
        assert p_res.can_compute is True, f"Preset {pid} failed to compute"
        assert p_res.headline_net_per_patient == pytest.approx(expected_net, abs=1e-5)

    de_in, de_cfg, _ = load_preset("de_icu_drg_tab1")
    de_empty = run_model(de_in, de_cfg)
    assert de_empty.can_compute is False
    assert "cost_abx_day" in de_empty.missing_inputs
    assert "cost_pct_test" in de_empty.missing_inputs
    assert de_empty.validation_errors == []

    de_filled = {
        **de_in,
        "cost_icu_day": 1500.0,
        "cost_ward_day": 600.0,
        "cost_abx_day": 50.0,
        "cost_pct_test": 25.0,
        "cost_cdi_case": 8000.0,
    }
    de_res = run_model(de_filled, de_cfg)
    assert de_res.can_compute is True
    assert de_res.currency == "EUR"
    assert de_res.headline_net_per_patient == pytest.approx(103.0, abs=1e-6)
