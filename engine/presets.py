"""Labelled presets for open student choices, clinical studies, and stay modes.

Open choices (country/setting, cost table A vs B, default clinical study,
stay-length assumption) belong to the student team. Every option is exposed
as a labelled preset named by its source file, with no silent override.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.params import (
    PARAMS,
    STATUS_MISSING,
    STATUS_SEARCH_SUMMARY,
    STATUS_TEAM_FILE,
    get_default_values,
)


@dataclass(frozen=True)
class StayModeSpec:
    """Length-of-stay reduction switch option."""

    stay_mode_id: str
    label: str
    delta_icu_days_ref: float
    delta_ward_days_ref: float
    source: str
    status: str
    note: str


@dataclass(frozen=True)
class ClinicalStudySpec:
    """Published clinical evidence anchor for antibiotic days and adherence."""

    study_id: str
    label: str
    setting: str
    abx_days_usual: float
    delta_abx_days_ref: float
    adherence_ref: float | None
    source: str
    status: str
    note: str


@dataclass(frozen=True)
class PresetSpec:
    """A labelled open-choice preset combining setting, payment, and cost table."""

    preset_id: str
    label: str
    source_file: str
    country: str
    setting: str
    payment_system: str
    currency: str
    price_year: str
    default_study_id: str
    default_stay_mode: str
    allow_cpi_2025: bool
    overrides: dict[str, float | None] = field(default_factory=dict)
    source_overrides: dict[str, tuple[str, str]] = field(default_factory=dict)
    description: str = ""
    recommendation_note: str = ""


STAY_MODES: dict[str, StayModeSpec] = {
    "off": StayModeSpec(
        stay_mode_id="off",
        label="Off (RCT consensus: 0.0 ICU / 0.0 ward days)",
        delta_icu_days_ref=0.0,
        delta_ward_days_ref=0.0,
        source="input/MEWES_paper.txt#L19,L34,L51,L60,L71 and input/slides.txt#L50",
        status=STATUS_TEAM_FILE,
        note="Randomized trials find no significant ICU or hospital stay reduction.",
    ),
    "conservative": StayModeSpec(
        stay_mode_id="conservative",
        label="Conservative / Observational (Balk 2017: 0.2 ICU / 0.9 ward days)",
        delta_icu_days_ref=0.2,
        delta_ward_days_ref=0.9,
        source="input/us_cost_task_2_midterm.txt#L30-32 (Balk 2017: 5.3-5.1=0.2 ICU; 1.1 total - 0.2 ICU = 0.9 derived ward)",
        status=STATUS_TEAM_FILE,
        note="Observational US Premier database cohort; ward drop is derived (1.1 minus 0.2).",
    ),
    "published_model": StayModeSpec(
        stay_mode_id="published_model",
        label="As in published model (Mewes 2019: 3.6 ICU / 0.7 ward days)",
        delta_icu_days_ref=3.6,
        delta_ward_days_ref=0.7,
        source="input/us_cost_task_2_midterm.txt#L34-36,L43 and input/MEWES_paper.txt#L79-85",
        status=STATUS_TEAM_FILE,
        note="Model assumption driving 68% of Mewes 2019 sepsis savings; not confirmed by RCTs.",
    ),
}


CLINICAL_STUDIES: dict[str, ClinicalStudySpec] = {
    "saps_2016": ClinicalStudySpec(
        study_id="saps_2016",
        label="SAPS 2016 (Dutch ICU RCT, 1,546 pts)",
        setting="ICU sepsis / critically ill",
        abx_days_usual=7.0,
        delta_abx_days_ref=2.0,
        adherence_ref=0.53,
        source="input/us_cost_task_2_midterm.txt#L19-20 (7 vs 5 days) and PARAMS.csv (SAPS 48h adherence 53%)",
        status=STATUS_TEAM_FILE,
        note="Large ICU RCT inside 2016-2026 window; adherence 53% is seen in search summary only.",
    ),
    "adapt_sepsis_2025": ClinicalStudySpec(
        study_id="adapt_sepsis_2025",
        label="ADAPT-Sepsis 2025 (41 UK ICUs RCT, 2,760 pts)",
        setting="ICU sepsis",
        abx_days_usual=10.7,
        delta_abx_days_ref=0.88,
        adherence_ref=None,
        source="input/us_cost_task_2_midterm.txt#L25-28 (10.7 vs 9.8 days, -0.88d)",
        status=STATUS_TEAM_FILE,
        note="Newest large ICU RCT; no single adherence % reported, so adherence scaling locks at 1.0x.",
    ),
    "schuetz_2018": ClinicalStudySpec(
        study_id="schuetz_2018",
        label="Schuetz 2018 Meta-Analysis (26 RCTs, 6,708 pts)",
        setting="Respiratory infections (ED, ward, ICU)",
        abx_days_usual=8.1,
        delta_abx_days_ref=2.4,
        adherence_ref=None,
        source="input/MEWES_paper.txt#L30-38 and input/us_cost_task_2_midterm.txt#L14-16 (8.1 vs 5.7 days)",
        status=STATUS_TEAM_FILE,
        note="Adherence ranged 44% to 100% across 26 trials; no single pooled A_ref, so scaling locks at 1.0x.",
    ),
    "prohosp_2009": ClinicalStudySpec(
        study_id="prohosp_2009",
        label="ProHOSP 2009 (ED & Ward LRTI RCT, 1,359 pts)",
        setting="ED and general ward LRTI",
        abx_days_usual=8.7,
        delta_abx_days_ref=3.0,
        adherence_ref=0.908,
        source="input/MEWES_paper.txt#L15-28 (8.7 to 5.7 days, 90.8% adherence)",
        status=STATUS_TEAM_FILE,
        note="High-adherence European LRTI trial; published before Task 2's 2016-2026 cutoff.",
    ),
    "proact_2018": ClinicalStudySpec(
        study_id="proact_2018",
        label="ProACT 2018 (14 US EDs LRTI RCT, 1,656 pts)",
        setting="US ED and ward LRTI",
        abx_days_usual=4.3,
        delta_abx_days_ref=0.05,
        adherence_ref=0.648,
        source="input/MEWES_paper.txt#L68-76 and input/us_cost_task_2_midterm.txt#L22-23",
        status=STATUS_TEAM_FILE,
        note="Pragmatic US trial showing no significant antibiotic drop (p=0.87) at 64.8% adherence.",
    ),
    "mewes_2019_sepsis": ClinicalStudySpec(
        study_id="mewes_2019_sepsis",
        label="Mewes 2019 US Sepsis Model (published assumptions)",
        setting="US hospitalized sepsis",
        abx_days_usual=13.37,
        delta_abx_days_ref=5.83,
        adherence_ref=None,
        source="input/MEWES_paper.txt#L80-86 and input/us_cost_task_2_midterm.txt#L34-35 (13.37 to 7.54 days)",
        status=STATUS_TEAM_FILE,
        note="Published US decision-model assumption, not a single RCT; no exact A_ref reported.",
    ),
}


_SLIDE3_COST_OVERRIDES: dict[str, float | None] = {
    "cost_icu_day": 1944.06,
    "cost_ward_day": 1304.75,
    "cost_abx_day": 174.02,
    "cost_pct_test": 95.81,
    "cost_cdi_case": 3909.25,
    "cost_amr_case": None,
}

_SLIDE3_SOURCES: dict[str, tuple[str, str]] = {
    "cost_icu_day": ("input/slides.txt#L65 (Slide 3, Five Rivers / Voermans 2019: $1,944.06)", STATUS_TEAM_FILE),
    "cost_ward_day": ("input/slides.txt#L69 (Slide 3, Five Rivers / Voermans 2019: $1,304.75)", STATUS_TEAM_FILE),
    "cost_abx_day": ("input/slides.txt#L77 (Slide 3, Five Rivers / Voermans 2019: $174.02)", STATUS_TEAM_FILE),
    "cost_pct_test": ("input/slides.txt#L73 (Slide 3, Five Rivers / Voermans 2019: $95.81)", STATUS_TEAM_FILE),
    "cost_cdi_case": ("input/slides.txt#L81 (Slide 3, Five Rivers / Voermans 2019: $3,909.25)", STATUS_TEAM_FILE),
    "cost_amr_case": ("Not listed on Slide 3 (input/slides.txt)", STATUS_MISSING),
}

_GERMANY_MISSING_COST_OVERRIDES: dict[str, float | None] = {
    "cost_icu_day": None,
    "cost_ward_day": None,
    "cost_abx_day": None,
    "cost_pct_test": None,
    "cost_cdi_case": None,
    "cost_amr_case": None,
}

_GERMANY_COST_SOURCES: dict[str, tuple[str, str]] = {
    key: (
        "No German EUR unit cost in PARAMS.csv or input/Tab_1.txt; enter local hospital EUR cost",
        STATUS_MISSING,
    )
    for key in _GERMANY_MISSING_COST_OVERRIDES
}


PRESETS: dict[str, PresetSpec] = {
    "us_icu_cost_a": PresetSpec(
        preset_id="us_icu_cost_a",
        label="US ICU Sepsis - Cost Table A (us_cost_task_2_midterm.txt, 2017 USD)",
        source_file="input/us_cost_task_2_midterm.txt",
        country="United States",
        setting="Adult ICU (suspected sepsis)",
        payment_system="US MS-DRG (fixed per-case)",
        currency="USD",
        price_year="2017 USD (Mewes 2019 Task 2)",
        default_study_id="saps_2016",
        default_stay_mode="off",
        allow_cpi_2025=True,
        description="Recommended prototype baseline: single 2017 USD price year from Task 2, SAPS ICU RCT clinical anchor, stay reduction off by default.",
        recommendation_note="Recommended base preset: matches Task 2 and reproduces Mewes 2019 stay savings to the penny.",
    ),
    "us_icu_cost_b": PresetSpec(
        preset_id="us_icu_cost_b",
        label="US ICU Sepsis - Cost Table B (slides.txt Slide 3, 2019 USD)",
        source_file="input/slides.txt (Slide 3)",
        country="United States",
        setting="Adult ICU (suspected sepsis)",
        payment_system="US MS-DRG (fixed per-case)",
        currency="USD",
        price_year="2019 USD (Slide 3 / Five Rivers)",
        default_study_id="saps_2016",
        default_stay_mode="off",
        allow_cpi_2025=False,
        overrides=dict(_SLIDE3_COST_OVERRIDES),
        source_overrides=dict(_SLIDE3_SOURCES),
        description="Uses the Slide 3 unit-cost table (Five Rivers / Voermans 2019) with SAPS ICU clinical inputs.",
        recommendation_note="Alternative US cost table from Slide 3; antibiotic cost is 3x higher and PCT test cost is nearly 2x higher than Cost Table A.",
    ),
    "us_ward_lrti_cost_a": PresetSpec(
        preset_id="us_ward_lrti_cost_a",
        label="US Ward & ED LRTI - Cost Table A (us_cost_task_2_midterm.txt, 2017 USD)",
        source_file="input/us_cost_task_2_midterm.txt + input/MEWES_paper.txt",
        country="United States",
        setting="General Ward & ED (LRTI)",
        payment_system="US MS-DRG (fixed per-case)",
        currency="USD",
        price_year="2017 USD (Mewes 2019 LRTI)",
        default_study_id="prohosp_2009",
        default_stay_mode="off",
        allow_cpi_2025=True,
        overrides={
            "icu_days_usual": 0.0,
            "ward_days_usual": 9.4,
            "cost_abx_day": 56.16,
        },
        source_overrides={
            "icu_days_usual": ("General ward LRTI preset (0.0 ICU days)", STATUS_TEAM_FILE),
            "ward_days_usual": ("input/MEWES_paper.txt#L19 (ProHOSP control hospital LOS 9.4 days)", STATUS_TEAM_FILE),
            "cost_abx_day": ("input/us_cost_task_2_midterm.txt#L62 (Mewes 2019 LRTI antibiotic day: $56.16, 2017 USD)", STATUS_TEAM_FILE),
        },
        description="US non-ICU ward LRTI pathway using Mewes 2019 LRTI antibiotic cost ($56.16/day) and ProHOSP clinical anchor.",
        recommendation_note="Use when discussing non-ICU respiratory wards alongside ICU sepsis.",
    ),
    "us_ward_lrti_cost_b": PresetSpec(
        preset_id="us_ward_lrti_cost_b",
        label="US Ward & ED LRTI - Cost Table B (slides.txt Slide 3, 2019 USD)",
        source_file="input/slides.txt (Slide 3) + input/MEWES_paper.txt",
        country="United States",
        setting="General Ward & ED (LRTI)",
        payment_system="US MS-DRG (fixed per-case)",
        currency="USD",
        price_year="2019 USD (Slide 3 / Five Rivers)",
        default_study_id="prohosp_2009",
        default_stay_mode="off",
        allow_cpi_2025=False,
        overrides={
            "icu_days_usual": 0.0,
            "ward_days_usual": 9.4,
            **_SLIDE3_COST_OVERRIDES,
        },
        source_overrides={
            "icu_days_usual": ("General ward LRTI preset (0.0 ICU days)", STATUS_TEAM_FILE),
            "ward_days_usual": ("input/MEWES_paper.txt#L19 (ProHOSP control hospital LOS 9.4 days)", STATUS_TEAM_FILE),
            **_SLIDE3_SOURCES,
        },
        description="US non-ICU ward LRTI pathway using Slide 3 unit costs and ProHOSP clinical anchor.",
        recommendation_note="Pairs the non-ICU ward LRTI setting with Slide 3 unit costs for side-by-side comparison.",
    ),
    "de_icu_gdrg": PresetSpec(
        preset_id="de_icu_gdrg",
        label="Germany ICU under G-DRG (Tab_1.txt, EUR - local unit costs needed)",
        source_file="input/Tab_1.txt",
        country="Germany",
        setting="Adult ICU (suspected sepsis / LRTI)",
        payment_system="German G-DRG (fixed per-case)",
        currency="EUR",
        price_year="Local hospital EUR (not in team files)",
        default_study_id="saps_2016",
        default_stay_mode="off",
        allow_cpi_2025=False,
        overrides=dict(_GERMANY_MISSING_COST_OVERRIDES),
        source_overrides=dict(_GERMANY_COST_SOURCES),
        description="Original project brief scope (Tab_1.txt): German ICUs under fixed G-DRG payment. Team files have no EUR unit costs, so EUR prices stay blank until entered.",
        recommendation_note="Keep available for the team decision on Germany vs US; do not invent EUR unit costs.",
    ),
}


def build_preset_inputs(
    preset_id: str,
    study_id: str | None = None,
    stay_mode_id: str | None = None,
) -> tuple[dict[str, float | None], dict[str, tuple[str, str]]]:
    """Build parameter values and per-parameter (source, status) for a preset."""
    if preset_id not in PRESETS:
        raise KeyError(f"Unknown preset_id: {preset_id}")
    preset = PRESETS[preset_id]
    chosen_study_id = study_id or preset.default_study_id
    chosen_stay_id = stay_mode_id or preset.default_stay_mode

    if chosen_study_id not in CLINICAL_STUDIES:
        raise KeyError(f"Unknown study_id: {chosen_study_id}")
    if chosen_stay_id not in STAY_MODES:
        raise KeyError(f"Unknown stay_mode_id: {chosen_stay_id}")

    study = CLINICAL_STUDIES[chosen_study_id]
    stay = STAY_MODES[chosen_stay_id]

    values = get_default_values()
    sources: dict[str, tuple[str, str]] = {
        name: (spec.source, spec.status) for name, spec in PARAMS.items()
    }

    # Apply preset overrides first
    for key, val in preset.overrides.items():
        values[key] = val
    for key, src_tuple in preset.source_overrides.items():
        sources[key] = src_tuple

    # Apply clinical study anchor
    values["abx_days_usual"] = study.abx_days_usual
    values["delta_abx_days_ref"] = study.delta_abx_days_ref
    values["adherence_ref"] = study.adherence_ref
    if study.adherence_ref is not None:
        values["adherence_hospital"] = study.adherence_ref
    sources["abx_days_usual"] = (study.source, study.status)
    sources["delta_abx_days_ref"] = (study.source, study.status)
    if study.adherence_ref is not None:
        adh_status = STATUS_SEARCH_SUMMARY if chosen_study_id == "saps_2016" else study.status
        sources["adherence_ref"] = (study.source, adh_status)
        sources["adherence_hospital"] = (f"Matches {study.label} A_ref", adh_status)
    else:
        sources["adherence_ref"] = (
            f"{study.label}: no single A_ref reported (scaling locked at 1.0x)",
            STATUS_MISSING,
        )
        sources["adherence_hospital"] = (
            f"{study.label}: no single A_ref reported (hospital adherence scaling locked at 1.0x)",
            STATUS_MISSING,
        )

    # Apply stay-reduction switch
    values["delta_icu_days_ref"] = stay.delta_icu_days_ref
    values["delta_ward_days_ref"] = stay.delta_ward_days_ref
    sources["delta_icu_days_ref"] = (stay.source, stay.status)
    sources["delta_ward_days_ref"] = (stay.source, stay.status)

    return values, sources
