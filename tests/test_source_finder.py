"""Unit tests for Step 1 validated catalog lookup, Step 3 guardrails, confirm, exports, and Undo.

Runs 100% offline with zero network calls.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import csv
import io
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import (
    AICandidate,
    PARAM_BY_NAME,
    PARAMS,
    PRESETS,
    STATUS_AI_CONFIRMED,
    STATUS_AI_UNCONFIRMED,
    STATUS_NO_SOURCE,
    STATUS_SEARCH_ONLY,
    STATUS_TEAM_FILE,
    UndoEntry,
    apply_validated_hit,
    build_planned_external_search,
    check_candidate_guardrails,
    compute_break_even_summary,
    compute_tornado,
    confirm_ai_candidate,
    detect_currency_and_year,
    has_validated_source,
    list_active_input_provenance,
    load_preset,
    run_model,
    search_validated_sources,
    undo_last_confirmation,
    validated_source_catalog,
    verify_quote_and_number,
)
from reporting.charts_mpl import build_one_page_pdf_bytes
from reporting.exports import build_run_csv_string


def test_validated_catalog_provenance_synonyms_and_currency_filter() -> None:
    """Verify catalog integrity, synonym search, EUR currency filtering, and one-click apply.

    Hand-worked check when applying Slide 3 PCT test price ($95.81) onto Cost Table A:
    - Base Cost Table A net = +$46.56352 (test spend = 5 * $49.66 = $248.30).
    - New test spend = 5 * $95.81 = $479.05 (+$230.75 spend).
    - Updated net = 46.56352 - 230.75 = -$184.18648.
    """
    catalog = validated_source_catalog()
    assert len(catalog) >= 60
    seen_ids: set[str] = set()
    for hit in catalog:
        assert hit.hit_id not in seen_ids
        seen_ids.add(hit.hit_id)
        assert hit.param_name in PARAM_BY_NAME
        assert hit.source.strip() != ""
        assert hit.status in (STATUS_TEAM_FILE, STATUS_SEARCH_ONLY)

    in_a, cfg_a, meta_a = load_preset("us_icu_cost_a_task2")
    prov = list_active_input_provenance(in_a, cfg_a, meta_a)
    assert len(prov) == len(PARAMS) == 22
    by_param = {r.param_name: r for r in prov}
    assert by_param["cost_pct_test"].has_validated_hits is True
    assert by_param["annual_eligible_patients"].has_validated_hits is False
    assert by_param["p_amr_usual"].has_validated_hits is False
    assert by_param["delta_p_amr_ref"].has_validated_hits is False

    # Synonym expansion: 'procalcitonin tariff' -> cost_pct_test; 'clostridioides' -> CDI rows.
    pct_hits = search_validated_sources(query="procalcitonin tariff", currency="USD")
    assert any(h.param_name == "cost_pct_test" and h.value == pytest.approx(49.66) for h in pct_hits)
    cdi_hits = search_validated_sources(query="clostridioides", currency="USD")
    assert any(h.param_name == "cost_cdi_case" for h in cdi_hits)
    adh_hits = search_validated_sources(query="compliance saps", currency="USD")
    assert any(h.param_name in ("adherence_ref", "adherence_hospital") for h in adh_hits)

    # Germany EUR scenario filters out USD cost_* hits while retaining clinical trial days/rates.
    assert has_validated_source("cost_pct_test", currency="EUR") is False
    assert search_validated_sources(param_name="cost_pct_test", currency="EUR") == []
    eur_abx = search_validated_sources(param_name="delta_abx_days_ref", currency="EUR")
    assert len(eur_abx) >= 5

    # Planned external search question includes parameter name, unit, and confirmation rule.
    planned = build_planned_external_search("cost_pct_test", cfg_a, query="hospital")
    assert "cost_pct_test" in planned.exact_question
    assert "Use this value" in planned.confirmation_rule

    # Apply Slide 3 $95.81 PCT test hit to Cost Table A and verify model updates immediately.
    slide3_hit = next(h for h in pct_hits if h.hit_id == "cost_pct_test__slide3_cpct")
    next_in, next_cfg, next_meta = apply_validated_hit(slide3_hit, in_a, cfg_a, meta_a)
    updated = run_model(next_in, next_cfg)
    assert updated.headline_net_per_patient == pytest.approx(-184.18648, abs=1e-5)
    assert next_meta["cost_pct_test"]["status"] == STATUS_TEAM_FILE

    with pytest.raises(ValueError, match="Currency mismatch"):
        _, de_cfg, de_meta = load_preset("de_icu_drg_tab1")
        apply_validated_hit(slide3_hit, in_a, de_cfg, de_meta)


def test_verify_quote_and_number_strict_rules() -> None:
    """Verify literal quote matching, number matching, and adjacent-only percentage conversion."""
    src = (
        "In the US cost table the cost per ICU day was $1,893.15 and "
        "the cost per general ward day was $1,270.58 (2017 USD)."
    )
    ok, _ = verify_quote_and_number(1893.15, src, src)
    assert ok is True

    # Paraphrased quote not literally in source_text must fail.
    ok_para, reason_para = verify_quote_and_number(
        1893.15, "The ICU bed cost was $1,893.15 per day.", src
    )
    assert ok_para is False
    assert "verbatim" in reason_para.lower()

    # Number absent from quote must fail.
    ok_num, reason_num = verify_quote_and_number(49.66, src, src)
    assert ok_num is False
    assert "does not appear" in reason_num.lower()

    # Adjacent percentage ('53%' or '53 percent') converts to 0.53 for probability parameters.
    pct_src = "Clinician stopping compliance reached 53 percent at 48 hours."
    assert verify_quote_and_number(0.53, pct_src, pct_src, is_probability=True)[0] is True

    # Non-percentage token ('30') in a sentence containing '%' elsewhere must NOT pass as 0.30.
    trap_src = "The 30-day mortality rate was 8.6% in the intervention arm."
    assert verify_quote_and_number(0.30, trap_src, trap_src, is_probability=True)[0] is False
    assert verify_quote_and_number(0.086, trap_src, trap_src, is_probability=True)[0] is True


def test_guardrails_confirm_exports_and_undo_flow() -> None:
    """Verify currency/year detection, guardrail checks, export marks, and Undo restoration.

    Hand-worked AMR confirmation check on Cost Table A:
    - Base Cost Table A net = +$46.56352 (AMR inactive).
    - Confirm AI candidates p_amr_usual = 0.02 and delta_p_amr_ref = 0.005 (at $30,998/case):
      AMR saving = 0.005 * $30,998 = +$154.99 -> updated net = +$201.55352.
    - Undo twice restores both AMR fields to None ('no source found') and net to +$46.56352.
    """
    # Quote currency ('AED') must win over fallback USD unit; explicit price year beats author year.
    cur_aed, _ = detect_currency_and_year(
        "USD/test (default 2017)",
        "This equated to cost savings of 494.4 AED per patient per year.",
        pub_year="2026",
    )
    assert cur_aed == "AED"
    cur_usd, yr_2017 = detect_currency_and_year(
        "USD/test",
        "Mewes et al. (2019) reported a laboratory PCT assay cost of $49.66 in 2017 USD.",
        pub_year="2019",
    )
    assert cur_usd == "USD"
    assert yr_2017 == "2017"

    in_a, cfg_a, meta_a = load_preset("us_icu_cost_a_task2")

    # Hard bound rejections: adherence > 1.0 and adherence_ref == 0.0.
    bad_adh = check_candidate_guardrails(
        "adherence_hospital", 53.0, "proportion", "Adherence was 53%.", cfg_a, 0.53, STATUS_SEARCH_ONLY
    )
    assert bad_adh.hard_valid is False
    bad_aref = check_candidate_guardrails(
        "adherence_ref", 0.0, "proportion", "Adherence was 0.0 in control.", cfg_a, 0.53, STATUS_SEARCH_ONLY
    )
    assert bad_aref.hard_valid is False

    # Sub-1% percentage ('0.90%') passed as raw 0.9 proportion triggers 100x unit warning.
    pct_warn = check_candidate_guardrails(
        "p_cdi_usual", 0.9, "probability", "Post-intervention CDI incidence was 0.90%.", cfg_a, 0.025, STATUS_SEARCH_ONLY
    )
    assert pct_warn.unit_compatible is False
    assert any("100x" in w for w in pct_warn.warnings)

    # Out-of-range, foreign currency, and replace-validated warnings on cost_pct_test (EUR and CHF).
    eur_warn = check_candidate_guardrails(
        "cost_pct_test", 140.0, "EUR/test", "Hospital assay tariff was 140.0 EUR in 2022 EUR.", cfg_a, 49.66, STATUS_TEAM_FILE
    )
    assert eur_warn.hard_valid is True
    assert eur_warn.within_sourced_range is False
    assert eur_warn.currency_compatible is False
    assert eur_warn.replaces_validated is True

    chf_warn = check_candidate_guardrails(
        "cost_pct_test", 45.0, "USD/test", "Assay reagent cost was CHF 45 in 2019 CHF.", cfg_a, 49.66, STATUS_TEAM_FILE
    )
    assert chf_warn.detected_currency == "CHF"
    assert chf_warn.currency_compatible is False

    # Confirming an EUR AI candidate on de_icu_drg_tab1 preserves [EUR <year>] in active provenance.
    de_in, de_cfg, de_meta = load_preset("de_icu_drg_tab1")
    de_cand = AICandidate(
        value=24.5,
        unit="EUR/test",
        quote="Hospital laboratory procalcitonin fee was 24.50 EUR in 2024 EUR.",
        source_title="Hospital Tariff Schedule",
        link="https://doi.org/10.1000/de-pct",
        year="2024",
    )
    de_in2, de_cfg2, de_meta2 = confirm_ai_candidate(de_cand, "cost_pct_test", de_in, de_cfg, de_meta, [])
    de_prov = {r.param_name: r for r in list_active_input_provenance(de_in2, de_cfg2, de_meta2)}
    assert "[EUR 2024]" in de_prov["cost_pct_test"].unit

    # Confirming replacement of a validated input requires confirm_replace_validated=True.
    cand_replace = AICandidate(
        value=42.0,
        unit="USD/test",
        quote="The hospital laboratory PCT test cost was $42.00 in 2017 USD.",
        source_title="Hospital Tariff Schedule",
        link="https://doi.org/10.1000/example",
        year="2017",
        status=STATUS_AI_UNCONFIRMED,
    )
    undo_stack: list[UndoEntry] = []
    with pytest.raises(ValueError, match="Confirmation required"):
        confirm_ai_candidate(
            cand_replace, "cost_pct_test", in_a, cfg_a, meta_a, undo_stack, confirm_replace_validated=False
        )

    # Confirm two AI candidates for unvalidated AMR inputs, check model + CSV + PDF exports, then Undo.
    cand_amr_base = AICandidate(
        value=0.02,
        unit="probability",
        quote="Baseline resistant infection incidence was 2.0% in usual care.",
        source_title="ICU Cohort Study",
        link="https://doi.org/10.1000/amr1",
        journal="J Crit Care",
        year="2024",
    )
    cand_amr_drop = AICandidate(
        value=0.005,
        unit="probability",
        quote="PCT stewardship reduced resistant infection risk by 0.5% absolute.",
        source_title="ICU Cohort Study",
        link="https://doi.org/10.1000/amr1",
        journal="J Crit Care",
        year="2024",
    )
    in_1, cfg_1, meta_1 = confirm_ai_candidate(
        cand_amr_base, "p_amr_usual", in_a, cfg_a, meta_a, undo_stack
    )
    in_2, cfg_2, meta_2 = confirm_ai_candidate(
        cand_amr_drop, "delta_p_amr_ref", in_1, cfg_1, meta_1, undo_stack
    )
    assert len(undo_stack) == 2
    assert meta_2["p_amr_usual"]["status"] == STATUS_AI_CONFIRMED
    assert meta_2["delta_p_amr_ref"]["status"] == STATUS_AI_CONFIRMED

    res_amr = run_model(in_2, cfg_2)
    assert res_amr.headline_net_per_patient == pytest.approx(201.55352, abs=1e-5)

    be_amr = compute_break_even_summary(in_2, cfg_2)
    csv_out = build_run_csv_string(PRESETS[cfg_2.preset_id].label, in_2, cfg_2, meta_2, res_amr, be_amr)
    assert STATUS_AI_CONFIRMED in csv_out
    csv_rows = {r[1]: r for r in csv.reader(io.StringIO(csv_out)) if len(r) >= 7}
    assert csv_rows["p_amr_usual"][6] == STATUS_AI_CONFIRMED
    assert csv_rows["delta_p_amr_ref"][6] == STATUS_AI_CONFIRMED
    assert csv_rows["headline_net_per_patient"][6] == STATUS_AI_CONFIRMED

    pdf_bytes = build_one_page_pdf_bytes(
        PRESETS[cfg_2.preset_id].label,
        in_2,
        cfg_2,
        res_amr,
        be_amr,
        compute_tornado(in_2, cfg_2),
        meta=meta_2,
    )
    assert pdf_bytes.startswith(b"%PDF-") and len(pdf_bytes) > 1500

    # Undo both confirmations and verify exact restoration.
    in_u1, cfg_u1, meta_u1, _ = undo_last_confirmation(in_2, cfg_2, meta_2, undo_stack)
    in_u2, cfg_u2, meta_u2, _ = undo_last_confirmation(in_u1, cfg_u1, meta_u1, undo_stack)
    assert undo_stack == []
    assert in_u2["p_amr_usual"] is None
    assert in_u2["delta_p_amr_ref"] is None
    assert meta_u2["p_amr_usual"]["status"] == STATUS_NO_SOURCE
    assert run_model(in_u2, cfg_u2).headline_net_per_patient == pytest.approx(46.56352, abs=1e-6)


def test_keyword_query_drops_parameter_keys_and_filler():
    """A live search returned 0 papers when the query carried the internal key and 'peer-reviewed'."""
    from engine.europe_pmc import build_keyword_query

    q = build_keyword_query(
        "What is a peer-reviewed or official public hospital figure for 'Cost per PCT test' "
        "(parameter 'cost_pct_test', unit: USD/test (default 2017)) in adult ICU suspected sepsis?"
    )
    assert "cost_pct_test" not in q
    assert "peer-reviewed" not in q
    assert "USD" not in q
    assert q.split()[:3] == ["cost", "procalcitonin", "test"]
