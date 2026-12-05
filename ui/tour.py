"""Interactive 4-step guided tour panel for the 2-minute live presentation."""

from __future__ import annotations

import streamlit as st

from ui.i18n import tr

_TOUR_STEPS: dict[str, list[tuple[str, str, str]]] = {
    "en": [
        (
            "1. Base Case & Silo Split (0:00-0:25)",
            "Keep US ICU Cost Table A, SAPS 2016, and Stay Switch Off. Click 'Load demo hospital (500 patients per year)' beside Annual eligible patients.",
            "Show how Lab pays -$248.30 upfront while Pharmacy (+$114.26) and avoided C. difficile (+$180.60) give +$46.56 direct cash net per patient.",
        ),
        (
            "2. Break-Even & Probabilistic Run (0:25-0:55)",
            "Scroll to What Must Be True, the Break-Even Adherence curve, the Tornado chart, and open Seeded Probabilistic Run.",
            "Point out the 44.6% adherence threshold (SAPS sits at 53%) and show the P5 to P95 Monte Carlo range across sourced bounds.",
        ),
        (
            "3. Stay Switch & Compare Scenarios (0:55-1:25)",
            "Switch Length-of-stay reduction to Conservative (Balk 2017) or Published (Mewes 2019), then open Compare Scenarios.",
            "Show that C. difficile savings pause automatically so extra days are not counted twice, and contrast Cost Table A (+$46.56) vs Table B (-$68.46).",
        ),
        (
            "4. Validation, Sources & Exports (1:25-2:00)",
            "Open Published Validation and Sources & Assumptions, then return to Export Deliverables.",
            "Show the $7,704.75 Mewes stay match, honest gap list, all 22 sourced rows, and one-click CSV, PDF, PPTX, and DOCX downloads.",
        ),
    ],
    "de": [
        (
            "1. Basisfall & Budget-Aufteilung (0:00-0:25)",
            "Waehlen Sie US ICU Kostentabelle A, SAPS 2016 und Verweildauer Aus. Klicken Sie auf 'Demo-Klinik laden (500 Patienten pro Jahr)'.",
            "Zeigen Sie: Das Labor zahlt -248,30 USD vorab, waehrend Apotheke (+114,26 USD) und vermiedene CDI (+180,60 USD) +46,56 USD direkten Netto-Cash ergeben.",
        ),
        (
            "2. Break-Even & Monte-Carlo-Lauf (0:25-0:55)",
            "Scrollen Sie zu Was fuer Break-Even gelten muss, zur Break-Even-Kurve, zum Tornado-Diagramm und zur probabilistischen Analyse.",
            "Betonen Sie die 44,6%-Adhaerenzschwelle (SAPS liegt bei 53%) und zeigen Sie den P5- bis P95-Bereich aus belegten Quellen.",
        ),
        (
            "3. Verweildauer-Schalter & Szenariovergleich (0:55-1:25)",
            "Wechseln Sie auf Konservativ (Balk 2017) oder Publiziertes Modell (Mewes 2019) und oeffnen Sie Szenarien vergleichen.",
            "Zeigen Sie, dass CDI-Einsparungen automatisch pausieren (kein Doppelzaehlen von Tagen) und vergleichen Sie Tabelle A vs. Tabelle B.",
        ),
        (
            "4. Validierung, Quellen & Exporte (1:25-2:00)",
            "Oeffnen Sie Studien-Validierung sowie Quellen & Annahmen und nutzen Sie die Export-Buttons.",
            "Zeigen Sie den Mewes-Abgleich (7.704,75 USD), die offene Lueckenliste, alle 22 belegten Parameter und CSV/PDF/PPTX/DOCX-Exporte.",
        ),
    ],
}


def render_guided_tour(lang: str = "en") -> None:
    """Render a compact, collapsible 4-step presenter walkthrough."""
    steps = _TOUR_STEPS.get(lang, _TOUR_STEPS["en"])
    with st.expander(tr(lang, "tour_expander"), expanded=False):
        step_idx = st.radio(
            tr(lang, "tour_step_label"),
            options=list(range(len(steps))),
            format_func=lambda idx: steps[idx][0],
            horizontal=True,
            key="ui_tour_step",
        )
        title, action_txt, say_txt = steps[step_idx]
        c1, c2 = st.columns(2)
        with c1:
            st.markdown(f"**{'Click path' if lang == 'en' else 'Klickpfad'} ({title}):** {action_txt}")
        with c2:
            st.markdown(f"**{'Key point' if lang == 'en' else 'Kernaussage'}:** {say_txt}")
