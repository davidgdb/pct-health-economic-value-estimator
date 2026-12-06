"""Hybrid Source Finder (Step 1 offline validated lookup + Step 2 planned external query).

Implements Step 1 across the validated parameter, trial, and cost tables shipped with
the app, and constructs the exact Step 2 research prompt and human-confirmation rule
for inputs without a validated source. Uses only the Python standard library; makes
zero network calls and invents zero clinical or cost numbers.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass

from engine.model import ModelSettings, apply_stay_mode
from engine.params import (
    PARAM_BY_NAME,
    PARAMS,
    STATUS_NO_SOURCE,
    STATUS_SEARCH_ONLY,
    STATUS_TEAM_FILE,
)
from engine.sensitivity import active_param_unit

EXTERNAL_AI_BOX_TITLE = "External AI & Literature Search (Step 2)"
EXTERNAL_AI_RULE_TEXT = (
    "Rule: A person must inspect the verbatim quote and primary link and click "
    "'Use this value' before any AI-found figure enters the model."
)
EXTERNAL_AI_STATUS_NOTE = (
    "Supports local model + Europe PMC agent mode (default) and optional GEMINI_API_KEY grounding."
)


@dataclass(frozen=True)
class InputProvenanceRow:
    """Active value, unit, citation, and trace status for one model parameter."""

    param_name: str
    label: str
    mode: str
    value: float | None
    unit: str
    source: str
    status: str
    has_validated_hits: bool


@dataclass(frozen=True)
class ValidatedSourceHit:
    """One traced candidate value from the app's shipped validated source tables."""

    hit_id: str
    param_name: str
    param_label: str
    option_label: str
    value: float
    unit: str
    currency: str | None
    source: str
    status: str


@dataclass(frozen=True)
class PlannedExternalSearch:
    """Honest Step 2 external search specification when no validated source exists."""

    box_title: str
    param_name: str | None
    param_label: str
    unit: str
    exact_question: str
    confirmation_rule: str
    status_note: str


def _h(
    suffix: str,
    param_name: str,
    option_label: str,
    value: float,
    unit: str,
    currency: str | None,
    source: str,
    status: str,
) -> ValidatedSourceHit:
    return ValidatedSourceHit(
        hit_id=f"{param_name}__{suffix}",
        param_name=param_name,
        param_label=PARAM_BY_NAME[param_name].label,
        option_label=option_label,
        value=value,
        unit=unit,
        currency=currency,
        source=source,
        status=status,
    )


VALIDATED_CATALOG: tuple[ValidatedSourceHit, ...] = (
    # Usual care hospital stay (days/patient)
    _h("balk_icu", "icu_days_usual", "Balk 2017 US hospital cohort ICU baseline", 5.3, "days/patient", None, "input/us_cost_task_2_midterm.txt#L31 (Balk 2017 ICU 5.3d)", STATUS_TEAM_FILE),
    _h("mewes_icu", "icu_days_usual", "Mewes 2019 US sepsis ICU baseline", 12.0, "days/patient", None, "input/us_cost_task_2_midterm.txt#L34 (Mewes 2019 sepsis 12.0d)", STATUS_TEAM_FILE),
    _h("ohsfeldt_icu", "icu_days_usual", "Ohsfeldt 2021 US hospital median ICU LOS", 5.0, "days/patient", None, "PARAMS.csv / cost.jsonl#7 (Ohsfeldt 2021 5.0d)", STATUS_SEARCH_ONLY),
    _h("ward_only_icu", "icu_days_usual", "Non-ICU general ward pathway (zero ICU days)", 0.0, "days/patient", None, "General ward LRTI pathway (0.0 ICU days)", STATUS_TEAM_FILE),
    _h("mewes_ward", "ward_days_usual", "Mewes 2019 US sepsis general ward stay", 5.8, "days/patient", None, "input/us_cost_task_2_midterm.txt#L35 (Mewes 2019 sepsis 5.8d)", STATUS_TEAM_FILE),
    _h("proact_ward", "ward_days_usual", "ProACT 2018 US LRTI control hospital LOS", 4.7, "days/patient", None, "input/MEWES_paper.txt#L73 (ProACT control LOS 4.7d)", STATUS_TEAM_FILE),
    _h("nih_ward_low", "ward_days_usual", "Non-ICU ward sepsis median low bound", 3.7, "days/patient", None, "PARAMS.csv / search-gaps.md#L21 (nih.gov 3.7d)", STATUS_SEARCH_ONLY),
    _h("nih_ward_high", "ward_days_usual", "Post-ICU ward sepsis survivor high bound", 14.0, "days/patient", None, "PARAMS.csv / search-gaps.md#L21 (nih.gov 14.0d)", STATUS_SEARCH_ONLY),
    # Usual care antibiotic duration (days/patient)
    _h("saps_abx", "abx_days_usual", "SAPS 2016 Dutch ICU RCT control median", 7.0, "days/patient", None, "input/us_cost_task_2_midterm.txt#L19 (SAPS 2016 control 7.0d)", STATUS_TEAM_FILE),
    _h("adapt_abx", "abx_days_usual", "ADAPT-Sepsis 2025 UK ICU RCT control mean", 10.7, "days/patient", None, "input/us_cost_task_2_midterm.txt#L25 (Dark et al. 2025 10.7d)", STATUS_TEAM_FILE),
    _h("prorata_abx", "abx_days_usual", "ProRATA 2010 ICU sepsis RCT control", 9.9, "days/patient", None, "input/MEWES_paper.txt#L49-53 (Bouadma et al. 2010 9.9d)", STATUS_TEAM_FILE),
    _h("schuetz_abx", "abx_days_usual", "Schuetz 2018 26-RCT meta-analysis control", 8.1, "days/patient", None, "input/us_cost_task_2_midterm.txt#L14 & input/MEWES_paper.txt#L34 (8.1d)", STATUS_TEAM_FILE),
    _h("prohosp_abx", "abx_days_usual", "ProHOSP 2009 LRTI RCT control", 8.7, "days/patient", None, "input/MEWES_paper.txt#L18 (ProHOSP 8.7d)", STATUS_TEAM_FILE),
    _h("proact_abx", "abx_days_usual", "ProACT 2018 US LRTI RCT control", 4.3, "days/patient", None, "input/MEWES_paper.txt#L70 & input/us_cost_task_2_midterm.txt#L22 (4.3d)", STATUS_TEAM_FILE),
    _h("mewes_sepsis_abx", "abx_days_usual", "Mewes 2019 US sepsis model baseline", 13.37, "days/patient", None, "input/us_cost_task_2_midterm.txt#L34 (Mewes sepsis 13.37d)", STATUS_TEAM_FILE),
    _h("mewes_lrti_abx", "abx_days_usual", "Mewes 2019 US LRTI model baseline", 11.9, "days/patient", None, "input/us_cost_task_2_midterm.txt#L35-36 (Mewes LRTI 11.90d)", STATUS_TEAM_FILE),
    _h("balk_abx", "abx_days_usual", "Balk 2017 US hospital ICU observational control", 16.9, "days/patient", None, "input/us_cost_task_2_midterm.txt#L30 (Balk 2017 16.9d)", STATUS_TEAM_FILE),
    # C. difficile baseline & PCT assay count
    _h("broyles_cdi_pre", "p_cdi_usual", "Broyles 2017 US hospital cohort pre-PCT CDI rate", 0.025, "probability", None, "PARAMS.csv / evidence.jsonl#36 (Broyles 2017 2.5% pre-PCT)", STATUS_SEARCH_ONLY),
    _h("mewes_tests", "pct_tests_per_patient", "Mewes 2019 serial PCT protocol (5 tests)", 5.0, "tests/patient", None, "input/us_cost_task_2_midterm.txt#L65 (Mewes 2019 5 tests)", STATUS_TEAM_FILE),
    _h("garnfeldt_tests", "pct_tests_per_patient", "Garnfeldt 2023 low serial assay count", 3.0, "tests/patient", None, "PARAMS.csv / models.jsonl#12 (Garnfeldt 2023 3 tests)", STATUS_SEARCH_ONLY),
    _h("adapt_tests", "pct_tests_per_patient", "ADAPT-Sepsis 2025 ICU RCT mean serial tests", 7.0, "tests/patient", None, "PARAMS.csv / evidence.jsonl#18 (ADAPT-Sepsis 7.0 tests)", STATUS_SEARCH_ONLY),
    # Reference and hospital clinician adherence
    _h("saps_48h_ref", "adherence_ref", "SAPS 2016 48-hour stopping adherence (53%)", 0.53, "proportion", None, "PARAMS.csv / evidence.jsonl#12 (SAPS 48h 53%)", STATUS_SEARCH_ONLY),
    _h("saps_24h_ref", "adherence_ref", "SAPS 2016 24-hour stopping adherence (44%)", 0.44, "proportion", None, "PARAMS.csv / evidence.jsonl#12 (SAPS 24h 44%)", STATUS_SEARCH_ONLY),
    _h("proact_ref", "adherence_ref", "ProACT 2018 overall US trial adherence (64.8%)", 0.648, "proportion", None, "input/MEWES_paper.txt#L68 & input/us_cost_task_2_midterm.txt#L23", STATUS_TEAM_FILE),
    _h("prohosp_ref", "adherence_ref", "ProHOSP 2009 overall trial adherence (90.8%)", 0.908, "proportion", None, "input/MEWES_paper.txt#L15 (ProHOSP 90.8%)", STATUS_TEAM_FILE),
    _h("saps_hosp", "adherence_hospital", "SAPS 2016 Dutch ICU adherence benchmark (53%)", 0.53, "proportion", None, "PARAMS.csv / evidence.jsonl#12 (SAPS 48h 53%)", STATUS_SEARCH_ONLY),
    _h("proact_cap_hosp", "adherence_hospital", "ProACT 2018 US pneumonia adherence low bound (39.4%)", 0.394, "proportion", None, "input/MEWES_paper.txt#L74,L129 (ProACT CAP 39.4%)", STATUS_TEAM_FILE),
    _h("proact_all_hosp", "adherence_hospital", "ProACT 2018 overall US hospital adherence (64.8%)", 0.648, "proportion", None, "input/us_cost_task_2_midterm.txt#L46 & input/MEWES_paper.txt#L129", STATUS_TEAM_FILE),
    _h("malley_thresh", "adherence_hospital", "Malley 2023 adherence effectiveness threshold (84%)", 0.84, "proportion", None, "input/us_cost_task_2_midterm.txt#L47 (Malley et al. 2023 84%)", STATUS_TEAM_FILE),
    _h("prohosp_hosp", "adherence_hospital", "ProHOSP 2009 enforced stewardship adherence (90.8%)", 0.908, "proportion", None, "input/MEWES_paper.txt#L15 & input/slides.txt#L55 (90.8%)", STATUS_TEAM_FILE),
    # Clinical reductions at A_ref
    _h("saps_dabx", "delta_abx_days_ref", "SAPS 2016 ICU RCT (-2.0d: 7.0 to 5.0d)", 2.0, "days/patient", None, "input/us_cost_task_2_midterm.txt#L19-20 (SAPS 2.0d saved)", STATUS_TEAM_FILE),
    _h("adapt_dabx", "delta_abx_days_ref", "ADAPT-Sepsis 2025 ICU RCT (-0.88d: 10.7 to 9.8d)", 0.88, "days/patient", None, "input/us_cost_task_2_midterm.txt#L25-26 (ADAPT-Sepsis 0.88d)", STATUS_TEAM_FILE),
    _h("prorata_dabx", "delta_abx_days_ref", "ProRATA 2010 ICU sepsis RCT (-3.3d: 9.9 to 6.6d)", 3.3, "days/patient", None, "input/MEWES_paper.txt#L49-53 (ProRATA 3.3d saved)", STATUS_TEAM_FILE),
    _h("schuetz_dabx", "delta_abx_days_ref", "Schuetz 2018 26-RCT meta-analysis (-2.4d)", 2.4, "days/patient", None, "input/us_cost_task_2_midterm.txt#L14-15 & input/MEWES_paper.txt#L30", STATUS_TEAM_FILE),
    _h("schuetz_icu_dabx", "delta_abx_days_ref", "Schuetz 2018 ICU subgroup (-1.4d)", 1.4, "days/patient", None, "input/MEWES_paper.txt#L42-43 (Schuetz ICU 1.4d saved)", STATUS_TEAM_FILE),
    _h("prohosp_dabx", "delta_abx_days_ref", "ProHOSP 2009 LRTI RCT (-3.0d: 8.7 to 5.7d)", 3.0, "days/patient", None, "input/MEWES_paper.txt#L16-20 (ProHOSP 3.0d saved)", STATUS_TEAM_FILE),
    _h("proact_dabx", "delta_abx_days_ref", "ProACT 2018 US LRTI RCT (-0.05d: 4.3 to 4.2d)", 0.05, "days/patient", None, "input/MEWES_paper.txt#L68 (ProACT 0.05d)", STATUS_TEAM_FILE),
    _h("mewes_sepsis_dabx", "delta_abx_days_ref", "Mewes 2019 US sepsis model (-5.83d)", 5.83, "days/patient", None, "input/MEWES_paper.txt#L80 (Mewes sepsis 5.83d)", STATUS_TEAM_FILE),
    _h("mewes_lrti_dabx", "delta_abx_days_ref", "Mewes 2019 US LRTI model (-4.91d)", 4.91, "days/patient", None, "input/MEWES_paper.txt#L88 (Mewes LRTI 4.91d)", STATUS_TEAM_FILE),
    _h("rct_dicu", "delta_icu_days_ref", "RCT consensus: 0.0 ICU days saved", 0.0, "days/patient", None, "input/MEWES_paper.txt#L51,L60 & input/slides.txt#L50", STATUS_TEAM_FILE),
    _h("balk_dicu", "delta_icu_days_ref", "Balk 2017 conservative observational (-0.2 ICU days)", 0.2, "days/patient", None, "input/us_cost_task_2_midterm.txt#L31-32 (5.3 to 5.1d)", STATUS_TEAM_FILE),
    _h("mewes_dicu", "delta_icu_days_ref", "Mewes 2019 published sepsis model (-3.6 ICU days)", 3.6, "days/patient", None, "input/us_cost_task_2_midterm.txt#L43 (Mewes 3.6d)", STATUS_TEAM_FILE),
    _h("rct_dward", "delta_ward_days_ref", "RCT consensus: 0.0 ward days saved", 0.0, "days/patient", None, "input/MEWES_paper.txt#L19,L34 & input/slides.txt#L50", STATUS_TEAM_FILE),
    _h("balk_dward", "delta_ward_days_ref", "Balk 2017 derived non-ICU ward drop (-0.9 days)", 0.9, "days/patient", None, "input/us_cost_task_2_midterm.txt#L30-32 (1.1 total minus 0.2 ICU)", STATUS_TEAM_FILE),
    _h("mewes_dward", "delta_ward_days_ref", "Mewes 2019 published model (-0.7 ward days)", 0.7, "days/patient", None, "input/us_cost_task_2_midterm.txt#L35-36 (5.8 to 5.1d)", STATUS_TEAM_FILE),
    _h("broyles_dcdi", "delta_p_cdi_ref", "Broyles 2017 US cohort CDI drop (-1.6pp: 2.5% to 0.9%)", 0.016, "probability", None, "PARAMS.csv / evidence.jsonl#36 (Broyles 2017 1.6pp drop)", STATUS_SEARCH_ONLY),
    # US unit costs (currency == "USD" only; zero EUR tariffs exist in team files)
    _h("mewes_c_icu", "cost_icu_day", "Cost Table A: Mewes 2019 ICU bed-day (2017 USD)", 1893.15, "USD/day (2017)", "USD", "input/us_cost_task_2_midterm.txt#L58 (Mewes $1,893.15)", STATUS_TEAM_FILE),
    _h("slide3_c_icu", "cost_icu_day", "Cost Table B: Slide 3 hospital ICU day (2019 USD)", 1944.06, "USD/day (Slide 3 / 2019)", "USD", "input/slides.txt#L65 & cost.jsonl#6 ($1,944.06)", STATUS_TEAM_FILE),
    _h("ohsfeldt_c_icu", "cost_icu_day", "Ohsfeldt 2021 US hospital ICU day (2020 USD)", 2902.00, "USD/day (2020)", "USD", "params_traced.csv#L123 / cost.jsonl#7 (Ohsfeldt $2,902)", STATUS_SEARCH_ONLY),
    _h("dasta_c_icu", "cost_icu_day", "Dasta 2005 ventilated ICU high bound (2002 USD)", 4772.00, "USD/day (2002)", "USD", "PARAMS.csv / cost.jsonl#5 (Dasta $4,772)", STATUS_SEARCH_ONLY),
    _h("mewes_c_ward", "cost_ward_day", "Cost Table A: Mewes 2019 ward bed-day (2017 USD)", 1270.58, "USD/day (2017)", "USD", "input/us_cost_task_2_midterm.txt#L60 (Mewes $1,270.58)", STATUS_TEAM_FILE),
    _h("slide3_c_ward", "cost_ward_day", "Cost Table B: Slide 3 hospital ward day (2019 USD)", 1304.75, "USD/day (Slide 3 / 2019)", "USD", "input/slides.txt#L69 & cost.jsonl#2 ($1,304.75)", STATUS_TEAM_FILE),
    _h("ohsfeldt_c_ward", "cost_ward_day", "Ohsfeldt 2021 US hospital ward day (2020 USD)", 1772.00, "USD/day (2020)", "USD", "params_traced.csv#L124 / cost.jsonl#3 (Ohsfeldt $1,772)", STATUS_SEARCH_ONLY),
    _h("kff_c_ward", "cost_ward_day", "US national inpatient survey average day (2023 USD)", 3132.00, "USD/day (2023)", "USD", "PARAMS.csv / cost.jsonl#1 (2023 US inpatient $3,132)", STATUS_SEARCH_ONLY),
    _h("mewes_sepsis_cabx", "cost_abx_day", "Cost Table A: Mewes 2019 sepsis antibiotic day (2017 USD)", 57.13, "USD/day (2017)", "USD", "input/us_cost_task_2_midterm.txt#L62 (Mewes sepsis $57.13)", STATUS_TEAM_FILE),
    _h("mewes_lrti_cabx", "cost_abx_day", "Cost Table A: Mewes 2019 LRTI antibiotic day (2017 USD)", 56.16, "USD/day (2017)", "USD", "input/us_cost_task_2_midterm.txt#L62 (Mewes LRTI $56.16)", STATUS_TEAM_FILE),
    _h("slide3_cabx", "cost_abx_day", "Cost Table B: Slide 3 hospital antibiotic day (2019 USD)", 174.02, "USD/day (Slide 3 / 2019)", "USD", "input/slides.txt#L77 & cost.jsonl#8 ($174.02)", STATUS_TEAM_FILE),
    _h("mewes_cpct", "cost_pct_test", "Cost Table A: Mewes 2019 PCT test cost (2017 USD)", 49.66, "USD/test (2017)", "USD", "input/us_cost_task_2_midterm.txt#L65 (Mewes $49.66)", STATUS_TEAM_FILE),
    _h("slide3_cpct", "cost_pct_test", "Cost Table B: Slide 3 hospital PCT test (2019 USD)", 95.81, "USD/test (Slide 3 / 2019)", "USD", "input/slides.txt#L73 & cost.jsonl#15 ($95.81)", STATUS_TEAM_FILE),
    _h("cms_cpct", "cost_pct_test", "CMS CLFS CPT 84145 national limit (2024-2026 USD)", 27.22, "USD/test (2024-2026)", "USD", "PARAMS.csv / cost.jsonl#11 (CMS CLFS $27.22)", STATUS_SEARCH_ONLY),
    _h("mewes_ccdi", "cost_cdi_case", "Cost Table A: Mewes 2019 attributable CDI case (2017 USD)", 11287.72, "USD/case (2017)", "USD", "input/us_cost_task_2_midterm.txt#L68 (Mewes $11,287.72)", STATUS_TEAM_FILE),
    _h("slide3_ccdi", "cost_cdi_case", "Cost Table B: Slide 3 hospital CDI event cost", 3909.25, "USD/case (Slide 3)", "USD", "input/slides.txt#L81 (Slide 3 $3,909.25)", STATUS_TEAM_FILE),
    _h("zhang_all_ccdi", "cost_cdi_case", "Zhang 2016 meta-analysis overall CDI cost (2015 USD)", 21448.00, "USD/case (2015)", "USD", "input/us_cost_task_2_midterm.txt#L68-70 (Zhang $21,448)", STATUS_TEAM_FILE),
    _h("zhang_ho_ccdi", "cost_cdi_case", "Zhang 2016 hospital-onset CDI high bound (2015 USD)", 34157.00, "USD/case (2015)", "USD", "input/us_cost_task_2_midterm.txt#L68-70 (Zhang HO-CDI $34,157)", STATUS_TEAM_FILE),
    _h("gupta_ccdi", "cost_cdi_case", "Gupta 2021 review CDI low bound", 3427.00, "USD/case", "USD", "PARAMS.csv / cost.jsonl#17 (Gupta $3,427)", STATUS_SEARCH_ONLY),
    _h("nelson_mrsa", "cost_amr_case", "Nelson 2021 hospital-onset invasive MRSA (2017 USD)", 30998.00, "USD/case (2017)", "USD", "PARAMS.csv / cost.jsonl#21 (Nelson MRSA $30,998)", STATUS_SEARCH_ONLY),
    _h("nelson_vre", "cost_amr_case", "Nelson 2021 noninvasive VRE low bound (2017 USD)", 6835.00, "USD/case (2017)", "USD", "PARAMS.csv / cost.jsonl#21 (Nelson VRE $6,835)", STATUS_SEARCH_ONLY),
    _h("nelson_cre", "cost_amr_case", "Nelson 2021 invasive CRE high bound (2017 USD)", 54614.00, "USD/case (2017)", "USD", "PARAMS.csv / cost.jsonl#22 (Nelson CRE $54,614)", STATUS_SEARCH_ONLY),
    # US BLS Medical Care CPI indices
    _h("bls_cpi_2017", "cpi_med_2017", "BLS US Medical Care CPI 2017 (CUUR0000SAM)", 475.3, "index (1982-84=100)", None, "PARAMS.csv / cost.jsonl#26 (BLS 2017 CPI 475.3)", STATUS_SEARCH_ONLY),
    _h("bls_cpi_2025", "cpi_med_2025", "BLS US Medical Care CPI 2025 (CUUR0000SAM)", 580.5, "index (1982-84=100)", None, "PARAMS.csv / cost.jsonl#26 (BLS 2025 CPI 580.5)", STATUS_SEARCH_ONLY),
)


def validated_source_catalog() -> tuple[ValidatedSourceHit, ...]:
    """Return the immutable validated source catalog shipped with the prototype."""
    return VALIDATED_CATALOG


def has_validated_source(param_name: str, currency: str = "USD") -> bool:
    """Return True if at least one shipped validated source matches (param_name, currency)."""
    return any(
        h.param_name == param_name and (h.currency is None or h.currency == currency)
        for h in VALIDATED_CATALOG
    )


def list_active_input_provenance(
    inputs: dict[str, float | None],
    settings: ModelSettings,
    meta: dict[str, dict[str, str]],
) -> list[InputProvenanceRow]:
    """List all 22 model parameters with active value, unit, source, and status."""
    work = apply_stay_mode(inputs, settings.stay_mode, is_ward_only=settings.is_ward_only)
    rows: list[InputProvenanceRow] = []
    for spec in PARAMS:
        val = work.get(spec.name)
        m = meta.get(spec.name, {})
        unit = active_param_unit(spec.name, settings, m.get("unit", spec.unit))
        status = STATUS_NO_SOURCE if val is None else m.get("status", spec.status)
        source = m.get("source", spec.source)
        rows.append(
            InputProvenanceRow(
                param_name=spec.name,
                label=spec.label,
                mode=spec.mode,
                value=val,
                unit=unit,
                source=source,
                status=status,
                has_validated_hits=has_validated_source(spec.name, settings.currency),
            )
        )
    return rows


SYNONYM_GROUPS: tuple[tuple[str, ...], ...] = (
    ("pct", "procalcitonin", "assay", "biomarker"),
    ("abx", "antibiotic", "antibiotics", "antimicrobial", "drug"),
    ("cdi", "difficile", "clostridioides", "clostridium"),
    ("amr", "resistant", "resistance", "mrsa", "vre", "cre"),
    ("adherence", "compliance", "stopping", "override"),
    ("los", "stay", "bed", "hospitalization", "days"),
    ("cost", "price", "tariff", "fee", "spend", "reimbursement"),
    ("icu", "intensive", "critical"),
    ("ward", "general", "lrti", "respiratory"),
)


def _expand_token_variants(tok: str) -> tuple[str, ...]:
    """Return synonym variants for common clinical and health-economic search terms."""
    for grp in SYNONYM_GROUPS:
        if tok in grp:
            return grp
    return (tok,)


def search_validated_sources(
    param_name: str | None = None,
    query: str = "",
    currency: str = "USD",
) -> list[ValidatedSourceHit]:
    """Search shipped validated sources by parameter name, synonyms, unit, study, and currency."""
    target_param = None if param_name in (None, "", "__all__") else param_name
    raw_tokens = [tok.strip(",.;:()[]") for tok in query.strip().lower().split() if tok.strip(",.;:()[]")]
    matches: list[ValidatedSourceHit] = []
    for hit in VALIDATED_CATALOG:
        if hit.currency is not None and hit.currency != currency:
            continue
        if target_param is not None and hit.param_name != target_param:
            continue
        if raw_tokens:
            haystack = (
                f"{hit.param_name} {hit.param_label} {hit.option_label} "
                f"{hit.value:g} {hit.value:.2f} {hit.unit} {hit.source} {hit.status}"
            ).lower()
            if not all(
                any(variant in haystack for variant in _expand_token_variants(tok))
                for tok in raw_tokens
            ):
                continue
        matches.append(hit)
    return matches


def build_planned_external_search(
    param_name: str | None,
    settings: ModelSettings | None = None,
    query: str = "",
) -> PlannedExternalSearch:
    """Build the planned Step 2 external search box without making any network call."""
    cfg = settings if settings is not None else ModelSettings()
    clean_param = None if param_name in (None, "", "__all__") else param_name
    country = "Germany (G-DRG hospital accounting in EUR)" if cfg.currency == "EUR" else "the United States (USD)"
    care_setting = "non-ICU general medical ward LRTI" if cfg.is_ward_only else "adult ICU suspected sepsis"
    extra_kw = f" matching keyword '{query.strip()}'" if query.strip() else ""

    if clean_param is not None and clean_param in PARAM_BY_NAME:
        spec = PARAM_BY_NAME[clean_param]
        unit = active_param_unit(clean_param, cfg, spec.unit)
        question = (
            f"What is a peer-reviewed or official public hospital figure for '{spec.label}' "
            f"(parameter '{spec.name}', unit: {unit}) in {care_setting} in {country}{extra_kw}, "
            "excluding C. difficile stay overlap where applicable, with exact primary citation, "
            "publication or tariff year, and sample size?"
        )
        p_label = spec.label
    else:
        unit = cfg.currency
        p_label = f"Keyword query: {query.strip() or 'unspecified hospital input'}"
        question = (
            f"What peer-reviewed clinical trial or public hospital tariff source provides '{query.strip()}' "
            f"for procalcitonin antibiotic stewardship in {care_setting} in {country}, "
            "including exact numeric value, unit, price year, and primary citation?"
        )

    return PlannedExternalSearch(
        box_title=EXTERNAL_AI_BOX_TITLE,
        param_name=clean_param,
        param_label=p_label,
        unit=unit,
        exact_question=question,
        confirmation_rule=EXTERNAL_AI_RULE_TEXT,
        status_note=EXTERNAL_AI_STATUS_NOTE,
    )


def apply_validated_hit(
    hit: ValidatedSourceHit,
    inputs: dict[str, float | None],
    settings: ModelSettings,
    meta: dict[str, dict[str, str]],
) -> tuple[dict[str, float | None], ModelSettings, dict[str, dict[str, str]]]:
    """Apply one validated source hit to (inputs, settings, meta) while preserving provenance."""
    if hit.status not in (STATUS_TEAM_FILE, STATUS_SEARCH_ONLY):
        raise ValueError(f"Cannot apply unvalidated status: {hit.status}")
    if hit.currency is not None and hit.currency != settings.currency:
        raise ValueError(
            f"Currency mismatch: cannot apply {hit.currency} source to {settings.currency} scenario."
        )

    next_inputs = dict(inputs)
    next_meta = {k: dict(v) for k, v in meta.items()}
    next_settings = settings

    next_inputs[hit.param_name] = float(hit.value)
    next_meta[hit.param_name] = {
        "source": hit.source,
        "status": hit.status,
        "unit": hit.unit,
    }

    if hit.param_name in ("delta_icu_days_ref", "delta_ward_days_ref"):
        mode_vals = apply_stay_mode(
            next_inputs, settings.stay_mode, is_ward_only=settings.is_ward_only
        )
        if abs(float(hit.value) - float(mode_vals.get(hit.param_name) or 0.0)) > 1e-9:
            next_settings = dataclasses.replace(next_settings, stay_mode="custom")

    if (
        hit.param_name == "adherence_ref" and float(hit.value) > 0.0
    ) or (
        hit.param_name == "adherence_hospital" and (next_inputs.get("adherence_ref") or 0.0) > 0.0
    ):
        next_settings = dataclasses.replace(next_settings, adherence_locked=False)

    return next_inputs, next_settings, next_meta


__all__ = [
    "EXTERNAL_AI_BOX_TITLE",
    "EXTERNAL_AI_RULE_TEXT",
    "EXTERNAL_AI_STATUS_NOTE",
    "InputProvenanceRow",
    "PlannedExternalSearch",
    "VALIDATED_CATALOG",
    "ValidatedSourceHit",
    "apply_validated_hit",
    "build_planned_external_search",
    "has_validated_source",
    "list_active_input_provenance",
    "search_validated_sources",
    "validated_source_catalog",
]
