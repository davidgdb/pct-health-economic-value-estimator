"""Streamlit entry point for the PCT Health Economic Value Estimator."""

from __future__ import annotations

import streamlit as st

from ui.compare import render_compare_page
from ui.i18n import tr
from ui.pages import render_sources_page, render_validation_page
from ui.tour import render_guided_tour
from ui.views import render_estimator_tab


def main() -> None:
    st.set_page_config(
        page_title="PCT Health Economic Value Estimator",
        layout="wide",
    )
    col_title, col_lang = st.columns([5, 1])
    with col_lang:
        lang = st.selectbox(
            "Language / Sprache",
            options=["en", "de"],
            index=0,
            format_func=lambda code: "English" if code == "en" else "Deutsch",
            key="ui_lang",
        )
    with col_title:
        st.title(tr(lang, "page_title"))

    st.info(tr(lang, "disclaimer"))
    render_guided_tour(lang=lang)

    tab_est, tab_cmp, tab_val, tab_src = st.tabs(
        [
            tr(lang, "tab_estimator"),
            tr(lang, "tab_compare"),
            tr(lang, "tab_validation"),
            tr(lang, "tab_sources"),
        ]
    )
    with tab_est:
        active_preset_id, active_sources, active_values = render_estimator_tab(lang=lang)
    with tab_cmp:
        render_compare_page(lang=lang)
    with tab_val:
        render_validation_page(lang=lang)
    with tab_src:
        render_sources_page(active_preset_id, active_sources, active_values=active_values, lang=lang)


if __name__ == "__main__":
    main()
