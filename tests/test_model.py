"""Unit tests for the core PCT health economic model, presets, and input guards.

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
    AnnualResult,
    ModelSettings,
    PARAMS,
    STATUS_NO_SOURCE,
    STATUS_SEARCH_ONLY,
    STATUS_TEAM_FILE,
    apply_cost_table,
    apply_stay_mode,
    apply_study_anchor,
    default_input_values,
    load_preset,
    run_model,
)


def test_hand_worked_base_case_us_icu_cost_a() -> None:
    """Verify the SAPS 2016 + Broyles CDI + Mewes 2017 USD base case by hand.

    Hand-worked step-by-step calculation (preset us_icu_cost_a_task2):
    1. Adherence scaling:
       A = 0.53, A_ref = 0.53 -> k = 0.53 / 0.53 = 1.0 (applied once).
    2. Usual care arm per patient:
       - ICU bed cost:      5.3 d * $1,893.15/d  = $10,033.69500
       - Ward bed cost:     5.8 d * $1,270.58/d  =  $7,369.36400
       - Antibiotic cost:   7.0 d * $57.13/d     =    $399.91000
       - CDI expected cost: 0.025 * $11,287.72   =    $282.19300
       - Usual direct variable cost = 399.910 + 282.193 = $682.10300
       - Usual total accounting cost = 10,033.695 + 7,369.364 + 682.103 = $18,085.16200
    3. PCT-guided care arm per patient (stay_mode='off', so delta_icu=0, delta_ward=0):
       - ICU bed cost:      5.3 d * $1,893.15/d  = $10,033.69500
       - Ward bed cost:     5.8 d * $1,270.58/d  =  $7,369.36400
       - Antibiotic days:   7.0 - (1.0 * 2.0) = 5.0 d
       - Antibiotic cost:   5.0 d * $57.13/d     =    $285.65000
       - CDI probability:   0.025 - (1.0 * 0.016) = 0.009
       - CDI expected cost: 0.009 * $11,287.72   =    $101.58948
       - PCT lab test cost: 5.0 * $49.66/test    =    $248.30000
       - PCT direct variable cost = 285.650 + 101.58948 + 248.300 = $635.53948
       - PCT total accounting cost = 10,033.695 + 7,369.364 + 635.53948 = $18,038.59848
    4. Component deltas and net savings (Usual minus PCT):
       - Lab PCT test delta:    $0.00 - $248.30   = -$248.30000 (cost = +$248.30)
       - Pharmacy ABX saving:   2.0 * $57.13      = +$114.26000
       - CDI saving:            0.016 * $11,287.72 = +$180.60352
       - Bed-day value:         $0.00
       - Gross saving:          114.26 + 180.60352 = +$294.86352
       - Net saving per patient: 18,085.162 - 18,038.59848 = +$46.56352
    """
    inputs, settings, _ = load_preset("us_icu_cost_a_task2")
    res = run_model(inputs, settings)

    assert res.can_compute is True
    assert res.missing_inputs == []
    assert res.validation_errors == []
    assert res.cdi_status == "active"
    assert res.amr_active is False
    assert res.capped_resources == []

    assert res.usual_arm is not None
    assert res.pct_arm is not None

    assert res.usual_arm.icu_cost == pytest.approx(10033.695, abs=1e-6)
    assert res.usual_arm.ward_cost == pytest.approx(7369.364, abs=1e-6)
    assert res.usual_arm.abx_cost == pytest.approx(399.910, abs=1e-6)
    assert res.usual_arm.cdi_cost == pytest.approx(282.193, abs=1e-6)
    assert res.usual_arm.direct_variable_cost == pytest.approx(682.103, abs=1e-6)
    assert res.usual_arm.total_accounting_cost == pytest.approx(18085.162, abs=1e-6)

    assert res.pct_arm.icu_cost == pytest.approx(10033.695, abs=1e-6)
    assert res.pct_arm.ward_cost == pytest.approx(7369.364, abs=1e-6)
    assert res.pct_arm.abx_days == pytest.approx(5.0, abs=1e-9)
    assert res.pct_arm.abx_cost == pytest.approx(285.650, abs=1e-6)
    assert res.pct_arm.cdi_prob == pytest.approx(0.009, abs=1e-9)
    assert res.pct_arm.cdi_cost == pytest.approx(101.58948, abs=1e-6)
    assert res.pct_arm.pct_test_cost == pytest.approx(248.300, abs=1e-6)
    assert res.pct_arm.direct_variable_cost == pytest.approx(635.53948, abs=1e-6)
    assert res.pct_arm.total_accounting_cost == pytest.approx(18038.59848, abs=1e-6)

    assert res.test_cost_per_patient == pytest.approx(248.30, abs=1e-6)
    assert res.usual_arm.pct_test_cost - res.pct_arm.pct_test_cost == pytest.approx(-248.30, abs=1e-6)
    assert res.abx_saving_per_patient == pytest.approx(114.26, abs=1e-6)
    assert res.cdi_saving_per_patient == pytest.approx(180.60352, abs=1e-6)
    assert res.bed_day_value_per_patient == pytest.approx(0.0, abs=1e-9)
    assert res.direct_cash_gross_per_patient == pytest.approx(294.86352, abs=1e-6)
    assert res.direct_cash_net_per_patient == pytest.approx(46.56352, abs=1e-6)
    assert res.full_cost_diff_net_per_patient == pytest.approx(46.56352, abs=1e-6)
    assert res.headline_net_per_patient == pytest.approx(46.56352, abs=1e-6)
    assert (
        res.usual_arm.total_accounting_cost - res.pct_arm.total_accounting_cost
        == pytest.approx(46.56352, abs=1e-6)
    )


def test_adherence_applied_once_and_resource_caps() -> None:
    """Verify k = A / A_ref is applied once across SAPS, ProACT CAP, and ProHOSP.

    Hand-worked step-by-step calculations:
    Case 1 (SAPS reference A = 0.53, A_ref = 0.53):
       - k = 0.53 / 0.53 = 1.0 (NOT raw 0.53; ABX saved = 2.0 d, NOT 2.0 * 0.53 = 1.06 d).
       - Malley warning is True because 0.53 < 0.84.

    Case 2 (ProACT CAP low adherence A = 0.394, A_ref = 0.53):
       - k = 0.394 / 0.53 = 0.7433962264
       - ABX saved = 0.7433962264 * 2.0 = 1.4867924528 d
       - ABX saving = 1.4867924528 * $57.13 = $84.9404528
       - CDI saved = 0.7433962264 * 0.016 = 0.0118943396
       - CDI saving = 0.0118943396 * $11,287.72 = $134.2599608
       - Gross saving = 84.9404528 + 134.2599608 = $219.2004136
       - Net saving = 219.2004136 - 248.30 = -$29.0995864

    Case 3 (ProHOSP high adherence A = 0.908, A_ref = 0.53):
       - k = 0.908 / 0.53 = 1.7132075472
       - ABX saved = 1.7132075472 * 2.0 = 3.4264150943 d (<= 7.0 d, uncapped)
       - ABX saving = 3.4264150943 * $57.13 = $195.7510943
       - Uncapped CDI drop = 1.7132075472 * 0.016 = 0.0274113208 > 0.025 baseline!
       - Capped CDI drop = min(0.025, 0.0274113208) = 0.025 ('cdi_prob' in capped_resources)
       - Capped CDI saving = 0.025 * $11,287.72 = $282.1930000
       - Gross saving = 195.7510943 + 282.193 = $477.9440943
       - Net saving = 477.9440943 - 248.30 = +$229.6440943
       - Malley warning is False because 0.908 >= 0.84.
    """
    inputs, settings, _ = load_preset("us_icu_cost_a_task2")

    res_ref = run_model(inputs, settings)
    assert res_ref.adherence_scaling_active is True
    assert res_ref.adherence_factor_k == pytest.approx(1.0, abs=1e-9)
    assert res_ref.abx_days_saved_per_patient == pytest.approx(2.0, abs=1e-9)
    assert res_ref.abx_days_saved_per_patient != pytest.approx(2.0 * 0.53, abs=1e-3)
    assert res_ref.malley_low_adherence_warning is True

    res_low = run_model({**inputs, "adherence_hospital": 0.394}, settings)
    assert res_low.adherence_factor_k == pytest.approx(0.394 / 0.53, abs=1e-7)
    assert res_low.direct_cash_gross_per_patient == pytest.approx(219.2004136, abs=1e-4)
    assert res_low.full_cost_diff_net_per_patient == pytest.approx(-29.0995864, abs=1e-4)
    assert res_low.capped_resources == []
    assert res_low.malley_low_adherence_warning is True

    res_high = run_model({**inputs, "adherence_hospital": 0.908}, settings)
    assert res_high.adherence_factor_k == pytest.approx(0.908 / 0.53, abs=1e-7)
    assert res_high.abx_days_saved_per_patient == pytest.approx(3.4264151, abs=1e-6)
    assert res_high.abx_saving_per_patient == pytest.approx(195.7510943, abs=1e-4)
    assert "cdi_prob" in res_high.capped_resources
    assert res_high.cdi_prob_saved_per_patient == pytest.approx(0.025, abs=1e-9)
    assert res_high.pct_arm is not None and res_high.pct_arm.cdi_prob == pytest.approx(0.0, abs=1e-9)
    assert res_high.cdi_saving_per_patient == pytest.approx(282.193, abs=1e-6)
    assert res_high.full_cost_diff_net_per_patient == pytest.approx(229.6440943, abs=1e-4)
    assert res_high.malley_low_adherence_warning is False


def test_stay_modes_cdi_guard_and_cash_vs_full_separation() -> None:
    """Verify stay modes, CDI double-counting guard, and cash vs bed-day separation.

    Hand-worked step-by-step calculation for Balk conservative stay mode
    (preset us_icu_cost_a_task2 with stay_mode='conservative', k = 1.0):
    1. Stay reductions:
       - ICU days saved:  0.2 d * $1,893.15/d = $378.630
       - Ward days saved: 0.9 d * $1,270.58/d = $1,143.522
       - Bed-day value:   378.630 + 1,143.522 = $1,522.152 (1.1 bed-days freed)
    2. CDI double-counting guard:
       - Because stay reduction (1.1 d) > 0 and prevent_cdi_stay_double_count=True,
         cdi_status becomes 'paused_stay_guard' and CDI saving = $0.00.
    3. Direct variable cash vs full accounting cost difference:
       - Pharmacy ABX saving: 2.0 * $57.13 = $114.26
       - PCT lab test cost:   5.0 * $49.66 = $248.30
       - Direct cash net:     114.26 - 248.30 = -$134.04
       - Full accounting net: 1,522.152 + 114.26 - 248.30 = +$1,388.112

    Hand-worked check for published_model stay mode (Mewes 3.6 ICU + 0.7 ward days):
       - Bed-day value: 3.6 * 1,893.15 ($6,815.340) + 0.7 * 1,270.58 ($889.406) = $7,704.746
       - Direct cash net: -$134.04
       - Full accounting net: 7,704.746 - 134.04 = +$7,570.706
    """
    in_cons, cfg_cons, _ = load_preset("us_icu_cost_a_task2", stay_mode_override="conservative")
    res_cons = run_model(in_cons, cfg_cons)

    assert res_cons.cdi_status == "paused_stay_guard"
    assert res_cons.cdi_saving_per_patient == pytest.approx(0.0, abs=1e-9)
    assert res_cons.icu_days_saved_per_patient == pytest.approx(0.2, abs=1e-9)
    assert res_cons.ward_days_saved_per_patient == pytest.approx(0.9, abs=1e-9)
    assert res_cons.bed_days_freed_per_patient == pytest.approx(1.1, abs=1e-9)
    assert res_cons.icu_bed_value_per_patient == pytest.approx(378.63, abs=1e-6)
    assert res_cons.ward_bed_value_per_patient == pytest.approx(1143.522, abs=1e-6)
    assert res_cons.bed_day_value_per_patient == pytest.approx(1522.152, abs=1e-6)
    assert res_cons.direct_cash_net_per_patient == pytest.approx(-134.04, abs=1e-6)
    assert res_cons.full_cost_diff_net_per_patient == pytest.approx(1388.112, abs=1e-6)
    assert res_cons.headline_net_per_patient == pytest.approx(1388.112, abs=1e-6)

    # Switching accounting_view changes headline_net but keeps both underlying figures intact.
    cfg_cash = dataclasses.replace(cfg_cons, accounting_view="direct_cash")
    res_cash = run_model(in_cons, cfg_cash)
    assert res_cash.headline_net_per_patient == pytest.approx(-134.04, abs=1e-6)
    assert res_cash.direct_cash_net_per_patient == pytest.approx(-134.04, abs=1e-6)
    assert res_cash.full_cost_diff_net_per_patient == pytest.approx(1388.112, abs=1e-6)

    # Published model stay switch (3.6 ICU + 0.7 ward days).
    in_pub, cfg_pub, _ = load_preset("us_icu_cost_a_task2", stay_mode_override="published_model")
    res_pub = run_model(in_pub, cfg_pub)
    assert res_pub.cdi_status == "paused_stay_guard"
    assert res_pub.bed_day_value_per_patient == pytest.approx(7704.746, abs=1e-6)
    assert res_pub.direct_cash_net_per_patient == pytest.approx(-134.04, abs=1e-6)
    assert res_pub.full_cost_diff_net_per_patient == pytest.approx(7570.706, abs=1e-6)

    # Ward-only pathway zeros out ICU stay reduction under conservative stay mode.
    ward_only = apply_stay_mode(in_cons, "conservative", is_ward_only=True)
    assert ward_only["delta_icu_days_ref"] == 0.0
    assert ward_only["delta_ward_days_ref"] == 0.9


def test_optional_amr_activation_and_cpi_2025_scaling() -> None:
    """Verify optional AMR channel activation and 2025 BLS Medical Care CPI scaling.

    Hand-worked step-by-step calculations:
    1. AMR channel:
       - Default p_amr_usual=None, delta_p_amr_ref=None -> amr_active=False, saving=$0.00.
       - Supplying p_amr_usual=0.02, delta_p_amr_ref=0.005 with cost_amr_case=$30,998 at k=1.0:
         Usual AMR cost = 0.02 * $30,998 = $619.96
         PCT AMR cost   = 0.015 * $30,998 = $464.97
         AMR saving     = 0.005 * $30,998 = +$154.99
         New net saving = $46.56352 + $154.99 = +$201.55352
    2. 2025 BLS CPI bridge (cpi_med_2025 / cpi_med_2017 = 580.5 / 475.3):
       - Multiplier m = 580.5 / 475.3 = 1.2213338944
       - Base 2017 USD net = +$46.56352 (all Cost Table A unit prices are 2017 USD)
       - Scaled 2025 USD net = 46.56352 * (580.5 / 475.3) = +$56.8696066
    """
    inputs, settings, _ = load_preset("us_icu_cost_a_task2")
    base_res = run_model(inputs, settings)
    assert base_res.amr_active is False
    assert base_res.amr_saving_per_patient == pytest.approx(0.0, abs=1e-9)

    amr_inputs = {**inputs, "p_amr_usual": 0.02, "delta_p_amr_ref": 0.005}
    amr_res = run_model(amr_inputs, settings)
    assert amr_res.amr_active is True
    assert amr_res.amr_prob_saved_per_patient == pytest.approx(0.005, abs=1e-9)
    assert amr_res.amr_saving_per_patient == pytest.approx(154.99, abs=1e-6)
    assert amr_res.usual_arm is not None and amr_res.usual_arm.amr_cost == pytest.approx(619.96, abs=1e-6)
    assert amr_res.pct_arm is not None and amr_res.pct_arm.amr_cost == pytest.approx(464.97, abs=1e-6)
    assert amr_res.full_cost_diff_net_per_patient == pytest.approx(201.55352, abs=1e-6)

    cpi_in, cpi_cfg = apply_cost_table(inputs, settings, "cost_table_a_cpi2025")
    cpi_res = run_model(cpi_in, cpi_cfg)
    expected_mult = 580.5 / 475.3
    assert cpi_res.cpi_multiplier == pytest.approx(expected_mult, rel=1e-9)
    assert cpi_res.full_cost_diff_net_per_patient == pytest.approx(46.56352 * expected_mult, abs=1e-4)
    assert cpi_res.full_cost_diff_net_per_patient == pytest.approx(56.8696, abs=1e-4)

    # Verify study anchor helper locks adherence at 1.0x for ADAPT-Sepsis 2025 (-0.88d ABX).
    adapt_in, adapt_cfg = apply_study_anchor(inputs, settings, "adapt_sepsis_2025")
    adapt_res = run_model(adapt_in, adapt_cfg)
    # Hand check: 0.88 * 57.13 (50.2744) + 0.016 * 11287.72 (180.60352) - 248.30 = -17.42208
    assert adapt_res.adherence_scaling_active is False
    assert adapt_res.adherence_factor_k == pytest.approx(1.0, abs=1e-9)
    assert adapt_res.full_cost_diff_net_per_patient == pytest.approx(-17.42208, abs=1e-5)


def test_edge_cases_validation_guards_and_provenance() -> None:
    """Verify annual None/0/N cases, zero adherence, invalid inputs, and source rules.

    Hand-worked checks:
    - annual_eligible_patients = None -> annual is None.
    - annual_eligible_patients = 0 -> every numeric field in AnnualResult equals 0.0.
    - annual_eligible_patients = 500 -> 500 * $46.56352 = +$23,281.76 net, 1,000 ABX days saved.
    - adherence_hospital = 0.0 -> k = 0.0, gross clinical saving = $0.00, test cost = $248.30,
      so net per patient = -$248.30 (tests are still run and paid for).
    - Negative values or probabilities > 1.0 -> can_compute is False with validation_errors.
    - Parameter provenance: no row with status == 'no source found' has a non-None value/low/high.
    """
    inputs, settings, _ = load_preset("us_icu_cost_a_task2")

    res_none = run_model(inputs, settings)
    assert res_none.annual is None

    res_zero_n = run_model({**inputs, "annual_eligible_patients": 0}, settings)
    assert res_zero_n.can_compute is True
    assert res_zero_n.annual is not None
    for field_info in dataclasses.fields(AnnualResult):
        assert getattr(res_zero_n.annual, field_info.name) == pytest.approx(0.0, abs=1e-12)

    res_500 = run_model({**inputs, "annual_eligible_patients": 500}, settings)
    assert res_500.annual is not None
    assert res_500.annual.full_cost_diff_net == pytest.approx(500 * 46.56352, abs=1e-4)
    assert res_500.annual.test_cost_total == pytest.approx(500 * 248.30, abs=1e-4)
    assert res_500.annual.abx_days_saved == pytest.approx(1000.0, abs=1e-6)
    assert res_500.annual.cdi_cases_avoided == pytest.approx(8.0, abs=1e-6)

    res_zero_adh = run_model({**inputs, "adherence_hospital": 0.0}, settings)
    assert res_zero_adh.can_compute is True
    assert res_zero_adh.adherence_factor_k == pytest.approx(0.0, abs=1e-12)
    assert res_zero_adh.abx_saving_per_patient == pytest.approx(0.0, abs=1e-12)
    assert res_zero_adh.cdi_saving_per_patient == pytest.approx(0.0, abs=1e-12)
    assert res_zero_adh.test_cost_per_patient == pytest.approx(248.30, abs=1e-6)
    assert res_zero_adh.full_cost_diff_net_per_patient == pytest.approx(-248.30, abs=1e-6)
    assert res_zero_adh.direct_cash_net_per_patient == pytest.approx(-248.30, abs=1e-6)

    res_neg = run_model({**inputs, "cost_pct_test": -5.0}, settings)
    assert res_neg.can_compute is False
    assert len(res_neg.validation_errors) >= 1
    assert res_neg.usual_arm is None

    res_prob_gt1 = run_model({**inputs, "adherence_hospital": 1.15}, settings)
    assert res_prob_gt1.can_compute is False
    assert len(res_prob_gt1.validation_errors) >= 1

    res_cdi_gt1 = run_model({**inputs, "p_cdi_usual": 1.05}, settings)
    assert res_cdi_gt1.can_compute is False
    assert len(res_cdi_gt1.validation_errors) >= 1

    # Provenance check across all 22 parameters in PARAMS.
    assert len(PARAMS) == 22
    defaults = default_input_values()
    no_source_specs = [spec for spec in PARAMS if spec.status == STATUS_NO_SOURCE]
    assert len(no_source_specs) == 3
    for spec in PARAMS:
        assert spec.source.strip() != ""
        if spec.status == STATUS_NO_SOURCE:
            assert spec.value is None
            assert spec.low is None
            assert spec.high is None
            assert defaults[spec.name] is None
        else:
            assert spec.status in (STATUS_TEAM_FILE, STATUS_SEARCH_ONLY)
            assert spec.value is not None

    with pytest.raises(ValueError, match="Unknown stay_mode"):
        apply_stay_mode(inputs, "invalid_mode")
    with pytest.raises(KeyError, match="Unknown preset_id"):
        load_preset("nonexistent_preset")
    assert ModelSettings().stay_mode == "off"
