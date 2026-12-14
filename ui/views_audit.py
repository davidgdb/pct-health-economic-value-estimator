"""Validation, source provenance, and assumptions views for the Streamlit app.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from engine.model import ModelSettings, apply_stay_mode
from engine.params import (
    EXTRA_TRACED_SOURCES,
    PARAM_BY_NAME,
    PARAMS,
    STATUS_AI_CONFIRMED,
    STATUS_NO_SOURCE,
    STATUS_SEARCH_ONLY,
    STATUS_TEAM_FILE,
    STATUS_USER_ENTERED,
)
from engine.presets import COST_TABLES, OPEN_CHOICES_SUMMARY, PRESETS
from engine.validation import ValidationCheckRow, build_mewes_validation
from reporting.exports import MEWES_INPUT_SOURCES
from ui.helpers import fmt_input_val, fmt_money
from ui.i18n import tr


def _fmt_pct(pct: float) -> str:
    """Format a percentage gap cleanly without negative zero."""
    val = 0.0 if abs(pct) < 0.005 else pct
    return f"{val:.2f}%"


def _plain_label(label: str) -> str:
    """Drop internal file names from a check label shown to readers."""
    return label.replace("MODEL.md Section 4 hand-worked", "Hand-worked")


def _all_columns_toggle(key: str) -> bool:
    """Small switch above a wide table; off shows only the columns most readers need."""
    return st.toggle("Show all columns", value=False, key=key)


def _check_table_row(chk: ValidationCheckRow) -> dict[str, str]:
    """Convert one ValidationCheckRow into a display dictionary."""
    signed_flag = abs(chk.target_value) < 100.0
    return {
        "Validation Check": _plain_label(chk.label),
        "Engine Output": fmt_money(chk.engine_value, "USD", signed=signed_flag),
        "Published / Target": fmt_money(chk.target_value, "USD", signed=signed_flag),
        "Dollar Gap": fmt_money(chk.gap_dollars, "USD", signed=True),
        "Percent Gap": _fmt_pct(chk.gap_percent),
        "Complete Rebuild": "Yes (exact)" if chk.is_complete_rebuild else "Partial",
        "Source": chk.source,
        "Status": chk.status,
    }


def render_validation_page(lang: str = "en") -> None:
    """Render external validation against Mewes et al. (2019) and internal hand checks."""
    report = build_mewes_validation()
    stay = report.stay_saving_check
    tot = report.total_saving_check
    hand = report.hand_worked_base_check

    st.header(tr("val_header", lang))
    st.markdown(
        "**What this page checks:** the model is run with the inputs of a published sepsis study and compared "
        "with that study's own results. The stay saving matches. The total is a **partial check, not an error**: "
        "the study also counts cost lines that are not in the team notes, so the rebuild leaves those out "
        "and comes out lower (the missing parts are listed in section 3). The third card checks the app "
        "against the base case worked out by hand."
    )
    st.caption(f"Target study: {report.study_name} | Source: {report.study_source}")

    c1, c2, c3 = st.columns(3)
    c1.metric(
        "Mewes Sepsis Stay Saving",
        fmt_money(stay.engine_value, "USD"),
        delta=f"{_fmt_pct(stay.gap_percent)} gap vs {fmt_money(stay.target_value, 'USD')}",
        delta_color="off",
        delta_arrow="off",
    )
    c2.metric(
        "Mewes Sepsis Partial Total",
        fmt_money(tot.engine_value, "USD"),
        delta=f"{_fmt_pct(tot.gap_percent)} gap vs {fmt_money(tot.target_value, 'USD')}",
        delta_color="off",
        delta_arrow="off",
    )
    c3.metric(
        "SAPS 2016 Base Hand Check",
        fmt_money(hand.engine_value, "USD", signed=True),
        delta=f"{_fmt_pct(hand.gap_percent)} gap vs +$46.56",
        delta_color="off",
        delta_arrow="off",
    )

    st.subheader("1. Published Benchmark and Hand-Worked Comparison")
    checks_df = pd.DataFrame([_check_table_row(stay), _check_table_row(tot), _check_table_row(hand)])
    all_val = _all_columns_toggle("val_all_cols")
    st.dataframe(
        checks_df,
        hide_index=True,
        width="stretch",
        column_order=None
        if all_val
        else ["Validation Check", "Engine Output", "Published / Target", "Percent Gap", "Complete Rebuild"],
    )

    for chk in (stay, tot, hand):
        src_txt = f" (`{chk.source}`, status: `{chk.status}`)" if all_val else ""
        st.markdown(f"- **{_plain_label(chk.label)}:** {chk.explanation}{src_txt}")

    st.subheader("2. Mewes et al. (2019) Sepsis Inputs Used in Engine Rebuild")
    input_rows: list[dict[str, str]] = []
    for key, val in report.mewes_inputs_used.items():
        spec = PARAM_BY_NAME.get(key)
        lbl = spec.label if spec is not None else key
        unit = spec.unit if spec is not None else ""
        src, st_tag = MEWES_INPUT_SOURCES.get(
            key,
            (spec.source if spec is not None else report.study_source, STATUS_TEAM_FILE),
        )
        input_rows.append(
            {
                "Parameter": key,
                "Label": lbl,
                "Value Used": f"{val:g}",
                "Unit": unit,
                "Status": st_tag,
                "Source": src,
            }
        )
    st.dataframe(
        pd.DataFrame(input_rows),
        hide_index=True,
        width="stretch",
        column_order=None if all_val else ["Label", "Value Used", "Unit", "Status"],
    )

    st.subheader("3. Missing Primary Sub-Table Inputs Explaining the -31.13% Gap")
    st.info(
        "No missing parameters were invented to force a 0% gap on total sepsis savings. "
        "The following Mewes 2019 inputs are absent from the team notes (status: no source found):"
    )
    for item in report.missing_inputs_for_full_mewes_total:
        st.markdown(f"- {item}")

    st.subheader("4. Validation Governance Notes")
    for note in report.notes:
        st.markdown(f"- {note}")


def render_sources_page(lang: str = "en") -> None:
    """Render full parameter, preset, cost-table, and benchmark provenance tables."""
    inputs: dict[str, float | None] = st.session_state["model_inputs"]
    meta: dict[str, dict[str, str]] = st.session_state["model_meta"]
    settings: ModelSettings = st.session_state["model_settings"]
    work = apply_stay_mode(inputs, settings.stay_mode, is_ward_only=settings.is_ward_only)

    st.header(tr("sources_header", lang))
    st.caption(
        f"Every value carries its citation and trace status: '{STATUS_TEAM_FILE}', "
        f"'{STATUS_SEARCH_ONLY}', '{STATUS_NO_SOURCE}', '{STATUS_USER_ENTERED}', "
        f"or '{STATUS_AI_CONFIRMED}'."
    )

    st.markdown(
        "**What this page shows:** where every number in the model comes from. The short view lists each input, "
        "its value now, and its source. Switch on all columns to see the sourced default and its low and high range."
    )
    all_src = _all_columns_toggle("src_all_cols")

    st.subheader("1. All 22 Model Parameters (Active Session vs Sourced Defaults)")
    param_rows: list[dict[str, str]] = []
    for spec in PARAMS:
        active_val = work.get(spec.name)
        m = meta.get(spec.name, {})
        active_status = STATUS_NO_SOURCE if active_val is None else m.get("status", spec.status)
        param_rows.append(
            {
                "Parameter": spec.name,
                "Label": spec.label,
                "Mode": spec.mode,
                "Active Value": fmt_input_val(active_val, spec.is_probability),
                "Sourced Default": fmt_input_val(spec.value, spec.is_probability),
                "Low Bound": "" if spec.low is None else f"{spec.low:g}",
                "High Bound": "" if spec.high is None else f"{spec.high:g}",
                "Unit": m.get("unit", spec.unit),
                "Active Status": active_status,
                "Active Source": m.get("source", spec.source),
            }
        )
    st.dataframe(
        pd.DataFrame(param_rows),
        hide_index=True,
        width="stretch",
        column_order=None
        if all_src
        else ["Label", "Active Value", "Unit", "Active Status", "Active Source"],
    )

    st.subheader("2. Scenario Presets and Cost Tables")
    preset_rows = [
        {
            "Type": "Scenario Preset",
            "ID": pid,
            "Label": p.label,
            "Currency": p.settings.currency,
            "Status": p.status,
            "Source File": p.source_file,
        }
        for pid, p in PRESETS.items()
    ]
    for cid, cspec in COST_TABLES.items():
        preset_rows.append(
            {
                "Type": "Cost Table",
                "ID": cid,
                "Label": str(cspec["label"]),
                "Currency": str(cspec["currency"]),
                "Status": str(cspec["status"]),
                "Source File": str(cspec["source_file"]),
            }
        )
    st.dataframe(
        pd.DataFrame(preset_rows),
        hide_index=True,
        width="stretch",
        column_order=None if all_src else ["Type", "Label", "Currency", "Status"],
    )

    st.subheader("3. Additional Traced Benchmarks from Team Files")
    extra_df = pd.DataFrame(
        [
            {
                "Benchmark ID": row["name"],
                "Value": row["value"],
                "Unit": row["unit"],
                "Status": row["status"],
                "Source": row["source"],
            }
            for row in EXTRA_TRACED_SOURCES
        ]
    )
    st.dataframe(
        extra_df,
        hide_index=True,
        width="stretch",
        column_order=None if all_src else ["Benchmark ID", "Value", "Unit", "Status"],
    )


def render_assumptions_page(lang: str = "en") -> None:
    """Render open team choices, model safeguards, and verification limits."""
    st.header(tr("assumptions_header", lang))
    st.markdown(
        "**What this page shows:** choices the team has not settled yet, the safeguards built into the model, "
        "and what must still be checked. The team and its supervisors make the open choices; the app offers "
        "each one as a preset or switch, with a suggestion."
    )

    st.subheader("1. Open Team and Supervisor Modeling Choices")
    choices_df = pd.DataFrame(
        [
            {
                "Open Choice": item["choice"],
                "Options in Team Files": item["options"],
                "Recommendation": item["recommendation"],
            }
            for item in OPEN_CHOICES_SUMMARY
        ]
    )
    st.dataframe(
        choices_df,
        hide_index=True,
        width="stretch",
        column_config={
            "Open Choice": st.column_config.TextColumn(width="medium"),
            "Options in Team Files": st.column_config.TextColumn(width="large"),
            "Recommendation": st.column_config.TextColumn(width="large"),
        },
    )

    st.subheader("2. Core Health-Economic Safeguards")
    st.markdown(
        "- **Clinician adherence applied once (`k = A / A_ref`):** Trial reductions already include "
        "trial protocol compliance (`input/slides.txt#L35`, `input/us_cost_task_2_midterm.txt#L48-50`, "
        f"status: `{STATUS_TEAM_FILE}`). When a study gives reference adherence `A_ref` (such as `0.53` "
        f"in SAPS 2016, `PARAMS.csv / evidence.jsonl#12`, status: `{STATUS_SEARCH_ONLY}`), hospital "
        "adherence `A` scales effects once by `k = A / A_ref`. Studies without a single `A_ref` lock "
        "`k = 1.0`. Below `84%` adherence (Malley et al. 2023, `input/us_cost_task_2_midterm.txt#L47`, "
        f"status: `{STATUS_TEAM_FILE}`), the app warns that linear scaling may overstate savings.\n"
        "- **Fixed DRG cash savings separated from bed-day capacity:** Under fixed DRG payment "
        f"(`input/Tab_1.txt#L175-184`, status: `{STATUS_TEAM_FILE}`), shorter ICU or ward stays free "
        "beds for waiting patients rather than returning immediate cash. Direct Variable Cash Savings "
        "(pharmacy, complication, and PCT assay spend) are always shown separately from Full Accounting "
        "Cost Differences and physical freed bed-days.\n"
        "- **C. difficile stay double-counting guard:** The default `$11,287.72` C. difficile case cost "
        f"includes extra hospital stay (`input/us_cost_task_2_midterm.txt#L68`, status: `{STATUS_TEAM_FILE}`). "
        "Whenever ICU or ward stay reduction is positive, the separate C. difficile cost saving pauses "
        "automatically so hospital days are not counted twice.\n"
        "- **Resource floor caps:** Antibiotic days, stay days, and complication probabilities cannot drop "
        "below zero regardless of adherence scaling."
    )

    st.subheader("3. Verification Limits Before Final Submission")
    st.markdown(
        f"- **Confirm `{STATUS_SEARCH_ONLY}` parameters in primary PDFs:** Verify SAPS 48-hour adherence "
        "(`53%`), Broyles 2017 C. difficile pre/post rates (`2.5%` to `0.9%`), CMS CLFS CPT 84145 (`$27.22`), "
        "Nelson 2021 MRSA/VRE/CRE costs (`$30,998`, `$6,835`, `$54,614`), and BLS Medical Care CPI (`475.3`, `580.5`).\n"
        f"- **Keep `{STATUS_NO_SOURCE}` inputs local:** Hospital annual eligible patients (`N`), standalone "
        "ICU AMR baseline and reduction, and all 6 German G-DRG EUR unit tariffs remain empty until supplied by the user.\n"
        "- **Scope boundary:** Hospital inpatient episode only; outpatient follow-up, societal productivity, "
        "and quality-adjusted life years (QALYs) are outside scope."
    )
