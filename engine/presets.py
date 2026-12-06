"""Labelled scenario presets and loader helpers for open team choices.

Each preset is named by its source file so open choices remain transparent.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field

from engine.model import ModelSettings, apply_stay_mode
from engine.params import (
    STATUS_NO_SOURCE,
    STATUS_SEARCH_ONLY,
    STATUS_TEAM_FILE,
    default_input_values,
    default_meta,
)
from engine.preset_catalog import (
    COST_TABLES,
    OPEN_CHOICES_SUMMARY,
    SLIDE3_META_OVERRIDES,
    STAY_MODES,
    STUDY_ANCHORS,
    WARD_LRTI_META_OVERRIDES,
)


@dataclass(frozen=True)
class ScenarioPreset:
    """One complete hospital scenario preset named by its source file(s)."""

    preset_id: str
    label: str
    source_file: str
    status: str
    setting_group: str
    description: str
    settings: ModelSettings
    overrides: dict[str, float | None] = field(default_factory=dict)
    meta_overrides: dict[str, dict[str, str]] = field(default_factory=dict)


PRESETS: dict[str, ScenarioPreset] = {
    "us_icu_cost_a_task2": ScenarioPreset(
        preset_id="us_icu_cost_a_task2",
        label="US ICU Sepsis - Cost Table A (input/us_cost_task_2_midterm.txt, 2017 USD)",
        source_file="input/us_cost_task_2_midterm.txt & PARAMS.csv",
        status=STATUS_SEARCH_ONLY,
        setting_group="United States ICU",
        description=(
            "Adult ICU suspected sepsis in 2017 USD (Cost Table A from us_cost_task_2_midterm.txt), "
            "anchored on SAPS 2016 (-2.0d ABX at 53% adherence) with stay reduction off (0.0d) and Broyles CDI."
        ),
        settings=ModelSettings(
            preset_id="us_icu_cost_a_task2",
            currency="USD",
            stay_mode="off",
            include_cdi=True,
            prevent_cdi_stay_double_count=True,
            adherence_locked=False,
            apply_cpi_2025=False,
            accounting_view="full_accounting",
            is_ward_only=False,
        ),
    ),
    "us_icu_cost_b_slide3": ScenarioPreset(
        preset_id="us_icu_cost_b_slide3",
        label="US ICU Sepsis - Cost Table B (input/slides.txt Slide 3, 2019 USD)",
        source_file="input/slides.txt (Slide 3) & PARAMS.csv",
        status=STATUS_SEARCH_ONLY,
        setting_group="United States ICU",
        description=(
            "Adult ICU suspected sepsis using Cost Table B from team Slide 3 "
            "(2019 USD cohort: $174.02 ABX, $95.81 PCT, $3,909.25 CDI)."
        ),
        settings=ModelSettings(
            preset_id="us_icu_cost_b_slide3",
            currency="USD",
            stay_mode="off",
            include_cdi=True,
            prevent_cdi_stay_double_count=True,
            adherence_locked=False,
            apply_cpi_2025=False,
            accounting_view="full_accounting",
            is_ward_only=False,
        ),
        overrides={
            "cost_icu_day": 1944.06,
            "cost_ward_day": 1304.75,
            "cost_abx_day": 174.02,
            "cost_pct_test": 95.81,
            "cost_cdi_case": 3909.25,
        },
        meta_overrides=SLIDE3_META_OVERRIDES,
    ),
    "us_ward_lrti_cost_a_task2": ScenarioPreset(
        preset_id="us_ward_lrti_cost_a_task2",
        label="US Non-ICU Ward LRTI - Cost Table A (input/MEWES_paper.txt + us_cost_task_2_midterm.txt)",
        source_file="input/MEWES_paper.txt, input/us_cost_task_2_midterm.txt & PARAMS.csv",
        status=STATUS_SEARCH_ONLY,
        setting_group="United States Ward",
        description=(
            "US general ward lower respiratory tract infection (0.0 ICU days, 4.7d ward stay from ProACT, "
            "Schuetz 2018 -2.4d ABX locked at 1.0x, $56.16/d LRTI ABX from Cost Table A)."
        ),
        settings=ModelSettings(
            preset_id="us_ward_lrti_cost_a_task2",
            currency="USD",
            stay_mode="off",
            include_cdi=True,
            prevent_cdi_stay_double_count=True,
            adherence_locked=True,
            apply_cpi_2025=False,
            accounting_view="full_accounting",
            is_ward_only=True,
        ),
        overrides={
            "icu_days_usual": 0.0,
            "ward_days_usual": 4.7,
            "abx_days_usual": 8.1,
            "delta_abx_days_ref": 2.4,
            "adherence_ref": None,
            "adherence_hospital": None,
            "cost_abx_day": 56.16,
        },
        meta_overrides={
            **WARD_LRTI_META_OVERRIDES,
            "cost_abx_day": {
                "source": "input/us_cost_task_2_midterm.txt#L62 (Mewes 2019 LRTI $56.16)",
                "status": STATUS_TEAM_FILE,
                "unit": "USD/day (2017)",
            },
        },
    ),
    "us_ward_lrti_cost_b_slide3": ScenarioPreset(
        preset_id="us_ward_lrti_cost_b_slide3",
        label="US Non-ICU Ward LRTI - Cost Table B (input/MEWES_paper.txt + slides.txt Slide 3)",
        source_file="input/MEWES_paper.txt, input/slides.txt (Slide 3) & PARAMS.csv",
        status=STATUS_SEARCH_ONLY,
        setting_group="United States Ward",
        description=(
            "US general ward LRTI paired with Cost Table B from team Slide 3 "
            "($1,304.75 ward day, $174.02 ABX day, $95.81 PCT test, $3,909.25 CDI)."
        ),
        settings=ModelSettings(
            preset_id="us_ward_lrti_cost_b_slide3",
            currency="USD",
            stay_mode="off",
            include_cdi=True,
            prevent_cdi_stay_double_count=True,
            adherence_locked=True,
            apply_cpi_2025=False,
            accounting_view="full_accounting",
            is_ward_only=True,
        ),
        overrides={
            "icu_days_usual": 0.0,
            "ward_days_usual": 4.7,
            "abx_days_usual": 8.1,
            "delta_abx_days_ref": 2.4,
            "adherence_ref": None,
            "adherence_hospital": None,
            "cost_icu_day": 1944.06,
            "cost_ward_day": 1304.75,
            "cost_abx_day": 174.02,
            "cost_pct_test": 95.81,
            "cost_cdi_case": 3909.25,
        },
        meta_overrides={**WARD_LRTI_META_OVERRIDES, **SLIDE3_META_OVERRIDES},
    ),
    "de_icu_drg_tab1": ScenarioPreset(
        preset_id="de_icu_drg_tab1",
        label="Germany ICU under G-DRG Payment (input/Tab_1.txt - local EUR unit costs required)",
        source_file="input/Tab_1.txt",
        status=STATUS_NO_SOURCE,
        setting_group="Germany ICU (G-DRG)",
        description=(
            "German adult ICU under fixed G-DRG case payment from Tab_1.txt. "
            "Zero German EUR unit costs exist in team files, so all 6 EUR unit costs start empty "
            "for local hospital entry and Direct Cash view separates variable spend from freed beds."
        ),
        settings=ModelSettings(
            preset_id="de_icu_drg_tab1",
            currency="EUR",
            stay_mode="off",
            include_cdi=True,
            prevent_cdi_stay_double_count=True,
            adherence_locked=False,
            apply_cpi_2025=False,
            accounting_view="direct_cash",
            is_ward_only=False,
        ),
        overrides={
            "cost_icu_day": None,
            "cost_ward_day": None,
            "cost_abx_day": None,
            "cost_pct_test": None,
            "cost_cdi_case": None,
            "cost_amr_case": None,
        },
        meta_overrides={
            k: {
                "source": "input/Tab_1.txt (no German EUR unit cost in team files; enter local hospital EUR tariff)",
                "status": STATUS_NO_SOURCE,
                "unit": unit_str,
            }
            for k, unit_str in (
                ("cost_icu_day", "EUR/day"),
                ("cost_ward_day", "EUR/day"),
                ("cost_abx_day", "EUR/day"),
                ("cost_pct_test", "EUR/test"),
                ("cost_cdi_case", "EUR/case"),
                ("cost_amr_case", "EUR/case"),
            )
        },
    ),
}


def load_preset(
    preset_id: str, stay_mode_override: str | None = None
) -> tuple[dict[str, float | None], ModelSettings, dict[str, dict[str, str]]]:
    """Return (inputs, settings, meta) for a named preset and optional stay switch."""
    if preset_id not in PRESETS:
        raise KeyError(f"Unknown preset_id: {preset_id}")
    preset = PRESETS[preset_id]
    inputs = default_input_values()
    inputs.update(preset.overrides)
    meta = default_meta()
    for key, val in preset.meta_overrides.items():
        meta[key] = dict(val)

    stay_mode = stay_mode_override if stay_mode_override is not None else preset.settings.stay_mode
    settings = dataclasses.replace(preset.settings, stay_mode=stay_mode)
    inputs = apply_stay_mode(inputs, stay_mode, is_ward_only=settings.is_ward_only)
    return inputs, settings, meta


def apply_cost_table(
    inputs: dict[str, float | None], settings: ModelSettings, cost_table_id: str
) -> tuple[dict[str, float | None], ModelSettings]:
    """Apply one of COST_TABLES to an existing inputs and settings pair."""
    spec = COST_TABLES[cost_table_id]
    next_inputs = dict(inputs)
    costs = spec["costs"]
    if not isinstance(costs, dict):
        raise TypeError(f"Expected dict for COST_TABLES[{cost_table_id!r}]['costs']")
    next_inputs.update(costs)
    if cost_table_id in ("cost_table_a_task2", "cost_table_a_cpi2025") and settings.is_ward_only:
        next_inputs["cost_abx_day"] = 56.16
    currency = str(spec["currency"])
    next_pid = settings.preset_id
    if cost_table_id == "cost_table_b_slide3":
        next_pid = "us_ward_lrti_cost_b_slide3" if settings.is_ward_only else "us_icu_cost_b_slide3"
    elif cost_table_id in ("cost_table_a_task2", "cost_table_a_cpi2025"):
        next_pid = "us_ward_lrti_cost_a_task2" if settings.is_ward_only else "us_icu_cost_a_task2"
    elif cost_table_id == "germany_drg_eur_empty":
        next_pid = "de_icu_drg_tab1"
        if settings.is_ward_only:
            defs = default_input_values()
            for k in ("icu_days_usual", "ward_days_usual", "abx_days_usual", "delta_abx_days_ref", "adherence_ref", "adherence_hospital"):
                next_inputs[k] = defs[k]
    next_settings = dataclasses.replace(
        settings,
        preset_id=next_pid,
        currency=currency,
        apply_cpi_2025=bool(spec["apply_cpi_2025"]) if cost_table_id != "cost_table_b_slide3" else False,
        accounting_view="direct_cash" if currency == "EUR" else settings.accounting_view,
        is_ward_only=False if cost_table_id == "germany_drg_eur_empty" else settings.is_ward_only,
        adherence_locked=False if (cost_table_id == "germany_drg_eur_empty" and settings.is_ward_only) else settings.adherence_locked,
    )
    return next_inputs, next_settings


def apply_study_anchor(
    inputs: dict[str, float | None], settings: ModelSettings, study_id: str
) -> tuple[dict[str, float | None], ModelSettings]:
    """Apply one clinical study anchor from STUDY_ANCHORS."""
    spec = STUDY_ANCHORS[study_id]
    next_inputs = dict(inputs)
    next_inputs["abx_days_usual"] = float(spec["abx_days_usual"])  # type: ignore[arg-type]
    next_inputs["delta_abx_days_ref"] = float(spec["delta_abx_days_ref"])  # type: ignore[arg-type]
    next_inputs["adherence_ref"] = spec["adherence_ref"]  # type: ignore[assignment]
    adh_hosp = spec["adherence_hospital"]
    next_inputs["adherence_hospital"] = None if adh_hosp is None else float(adh_hosp)  # type: ignore[arg-type]
    next_settings = dataclasses.replace(
        settings,
        adherence_locked=bool(spec["adherence_locked"]),
    )
    return next_inputs, next_settings


__all__ = [
    "COST_TABLES",
    "OPEN_CHOICES_SUMMARY",
    "PRESETS",
    "STAY_MODES",
    "STUDY_ANCHORS",
    "ScenarioPreset",
    "apply_cost_table",
    "apply_study_anchor",
    "load_preset",
]
