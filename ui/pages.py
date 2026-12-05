"""Validation and Sources & Assumptions pages for the Streamlit app."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from engine.params import PARAMETER_SPECS, ParameterSpec
from engine.presets import PRESETS, PresetSpec
from engine.validation import StudyValidationResult, run_all_validations
from ui.i18n import tr


@st.cache_data(show_spinner=False)
def _cached_validations() -> list[StudyValidationResult]:
    return run_all_validations()


def render_validation_page(lang: str = "en") -> None:
    """Render the Published Validation page with honest gaps and missing inputs."""
    de = lang == "de"
    st.subheader(tr(lang, "val_header"))
    st.write(
        "Die Berechnung reproduziert publizierte Verweildauer-Einsparungen mit Team-Kosten und nennt exakte Luecken."
        if de
        else "The engine reproduces published stay savings using team-file unit costs, and reports exact gaps where published models include inputs not present in our verified table."
    )

    for item in _cached_validations():
        st.markdown(f"### {item.study_name}")
        st.caption(f"{'Quelle' if de else 'Source'}: {item.source}")
        c1, c2, c3 = st.columns(3)
        with c1:
            if item.published_stay_saving is not None:
                st.metric(
                    "Verweildauer-Einsparung (Modell vs. Studie)" if de else "Stay Saving (Engine vs Published)",
                    f"${item.engine_stay_saving:,.2f}",
                    delta=f"{'Luecke' if de else 'Gap'} ${item.stay_gap_abs:,.2f} ({item.stay_gap_pct:.2f}%)",
                    delta_color="off",
                )
            else:
                st.metric("Modell-Verweildauer" if de else "Engine Stay Saving", f"${item.engine_stay_saving:,.2f}")
        with c2:
            st.metric("Modell Gesamt-Netto" if de else "Engine Total Net Saving", f"${item.engine_total_saving:,.2f}")
        with c3:
            st.metric(
                "Publizierte Gesamteinsparung" if de else "Published Total Saving",
                f"${item.published_total_saving:,.2f}",
                delta=f"{'Luecke' if de else 'Gap'} ${item.total_gap_abs:,.2f} ({item.total_gap_pct:.2f}%)",
                delta_color="off",
            )
        st.write(item.notes)
        st.markdown(f"**{'Exakte fehlende Eingaben zur Erklaerung der Luecke:' if de else 'Exact missing inputs explaining the gap:'}**")
        for missing in item.missing_inputs:
            st.markdown(f"- {missing}")


def _sources_unit(spec: ParameterSpec, preset: PresetSpec, lang: str) -> str:
    if spec.group != "unit_costs":
        return spec.unit
    if preset.currency != "USD":
        base_unit = spec.unit.replace("USD", preset.currency).replace(" (2017 base)", "")
        return f"{base_unit} ({'Global: 2017 USD' if lang == 'de' else 'global: 2017 USD'})"
    if not preset.allow_cpi_2025:
        return spec.unit.replace("2017 base", "2019 base; global: 2017")
    return spec.unit


def render_sources_page(
    active_preset_id: str,
    active_sources: dict[str, tuple[str, str]],
    active_values: dict[str, float | None] | None = None,
    lang: str = "en",
) -> None:
    """Render every parameter's source, status, open choices, and model limits."""
    de = lang == "de"
    st.subheader(tr(lang, "src_header"))
    st.info(tr(lang, "disclaimer"))

    active_preset = PRESETS[active_preset_id]
    rows = []
    for spec in PARAMETER_SPECS:
        src, status = active_sources.get(spec.name, (spec.source, spec.status))
        rows.append(
            {
                "Parameter": spec.label,
                "Name": spec.name,
                "Einheit" if de else "Unit": _sources_unit(spec, active_preset, lang),
                "Aktiver Wert" if de else "Active Value": active_values.get(spec.name) if active_values is not None else spec.value,
                "Global-Standard" if de else "Global Default": spec.value,
                "Untergrenze" if de else "Low": spec.low,
                "Obergrenze" if de else "High": spec.high,
                "Status": status,
                "Quelle" if de else "Source": src,
            }
        )
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    st.markdown(f"### {tr(lang, 'src_choices')}")
    preset_rows = [
        {
            "Preset-ID" if de else "Preset ID": p.preset_id,
            "Bezeichnung" if de else "Label": p.label,
            "Land & Station" if de else "Country & Setting": f"{p.country} / {p.setting}",
            "Waehrung & Preisjahr" if de else "Currency & Price Year": f"{p.currency} ({p.price_year})",
            "Empfehlung" if de else "Recommendation Note": p.recommendation_note,
        }
        for p in PRESETS.values()
    ]
    st.dataframe(pd.DataFrame(preset_rows), width="stretch", hide_index=True)
    st.caption(f"{'Aktuell gewaehltes Preset' if de else 'Currently selected preset'}: {PRESETS[active_preset_id].label}")

    st.markdown(f"### {tr(lang, 'src_limits')}")
    st.markdown(
        "- Lineare Adhaerenz-Skalierung k = A / A_ref kann Einsparungen unter 84% Adhaerenz ueberschaetzen (Malley et al., 2023).\n"
        "- Randomisierte Studien zeigen meist 0,0 Tage Verweildauer-Reduktion; Bettentage sind unter DRG zunaechst Kapazitaet.\n"
        "- AMR-Basisrisiko und -Reduktion bleiben leer, bis lokale Klinikdaten oder eine separate Quelle vorliegen.\n"
        "- Deutsche EUR-Stueckkosten bleiben leer, da in den Team-Dateien keine EUR-Kostentabelle enthalten ist."
        if de
        else "- Adherence scaling uses linear ratio k = A / A_ref; Malley et al. (2023) noted non-linear failure below 84% in ProACT.\n"
        "- Randomized trials generally show 0.0 days reduction in ICU or hospital stay; stay-day savings are accounting capacity unless beds are re-allocated.\n"
        "- Resistant infection (AMR) baseline and reduction remain empty until a verified standalone source or local hospital input is entered.\n"
        "- German EUR unit costs are blank because no EUR tariff table is in the team files."
    )
