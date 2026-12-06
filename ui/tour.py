"""Interactive 4-step Guided Demo Tour matching Monday's two-minute presentation script.

Stages preset, stay-mode, accounting-view, and page switches cleanly via session_state
before sidebar widgets instantiate.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import streamlit as st

TOUR_STEPS: tuple[dict[str, str], ...] = (
    {
        "step_id": "1",
        "title_en": "Beat 1 (0:00-0:30): US ICU Base Case on Cost Table A (Stay Off)",
        "title_de": "Schritt 1 (0:00-0:30): US-ITS Basisszenario Kostentabelle A (Liegedauer Aus)",
        "preset_id": "us_icu_cost_a_task2",
        "stay_mode": "off",
        "accounting_view": "full_accounting",
        "nav_page": "Calculator",
        "facts_en": (
            "On screen: +$46.56/patient net saving (2.0d ABX * $57.13 + 1.6pp CDI * $11,287.72 - 5 * $49.66 PCT tests), "
            "44.6% break-even adherence, $58.97/test max price, and empty annual patient volume (status: no source found)."
        ),
        "facts_de": (
            "Auf dem Bildschirm: +$46,56/Patient Nettoersparnis (2,0d ABX + 1,6pp CDI abzueglich 5 PCT-Tests), "
            "44,6% Break-Even-Adhaerenz, $58,97 max. Testpreis; Jahresfallzahl bleibt leer (status: no source found)."
        ),
        "script_en": (
            "We start on our conservative RCT baseline for US ICU sepsis with zero stay reduction: "
            "saving 2 antibiotic days and lowering C. difficile risk yields +$46.56 per patient above 44.6% adherence."
        ),
        "script_de": (
            "Wir starten mit dem konservativen RCT-Basisszenario fuer US-ITS-Sepsis ohne Liegedauerkuerzung: "
            "2 eingesparte Antibiotikatage und geringeres C.-difficile-Risiko ergeben +$46,56 pro Patient ab 44,6% Adhaerenz."
        ),
    },
    {
        "step_id": "2",
        "title_en": "Beat 2 (0:30-1:05): Cost Table B Flip & DRG Cash vs Freed Bed Capacity",
        "title_de": "Schritt 2 (0:30-1:05): Kostentabelle B & DRG-Cash vs. freie Bettenkapazitaet",
        "preset_id": "us_icu_cost_a_task2",
        "stay_mode": "conservative",
        "accounting_view": "full_accounting",
        "nav_page": "Compare & Thresholds",
        "facts_en": (
            "Compare view shows Cost Table A (+$46.56/pt) vs Slide 3 Cost Table B (-$68.46/pt at $95.81/test). "
            "Active scenario with Balk conservative stay (0.2 ICU + 0.9 ward days) gives +$1,388.11/pt Full Accounting "
            "vs -$134.04/pt Direct Cash after pausing stay-inclusive CDI cost."
        ),
        "facts_de": (
            "Vergleich zeigt Kostentabelle A (+$46,56/Pt) gegen Folie-3-Tabelle B (-$68,46/Pt bei $95,81/Test). "
            "Mit konservativer Balk-Liegedauer (1,1 Tage) steigt Vollkosten-Netto auf +$1.388,11/Pt gegenueber -$134,04/Pt Direkt-Cash."
        ),
        "script_en": (
            "Slide 3's $95.81 test price flips zero-stay savings to -$68.46, while Balk's 1.1-day stay drop raises "
            "Full Accounting to +$1,388.11/patient and keeps Direct Cash separate at -$134.04 with no CDI double-counting."
        ),
        "script_de": (
            "Der Testpreis von $95,81 aus Folie 3 dreht das Ergebnis ohne Liegedauereffekt auf -$68,46, waehrend 1,1 freie Bettentage "
            "+$1.388,11 Vollkostenwert liefern und Direkt-Cash ohne Doppelzaehlung separat ausweisen."
        ),
    },
    {
        "step_id": "3",
        "title_en": "Beat 3 (1:05-1:35): Germany ICU under G-DRG Empty EUR Template",
        "title_de": "Schritt 3 (1:05-1:35): Deutschland ITS unter G-DRG (leere EUR-Vorlage)",
        "preset_id": "de_icu_drg_tab1",
        "stay_mode": "off",
        "accounting_view": "direct_cash",
        "nav_page": "Calculator",
        "facts_en": (
            "On screen: Currency switches to EUR, accounting switches to Direct Cash, and all 6 EUR unit tariffs "
            "start empty (status: no source found in Tab_1.txt) for local hospital entry."
        ),
        "facts_de": (
            "Auf dem Bildschirm: Waehrung wechselt auf EUR, Ansicht auf Direkt-Cash, und alle 6 EUR-Tarife "
            "starten leer (status: no source found in Tab_1.txt) statt mit erfundenen Zahlen."
        ),
        "script_en": (
            "For German hospitals under fixed G-DRG case payments, zero German Euro costs existed in team files, "
            "so all six Euro tariffs start empty and prompt the hospital for its real local figures."
        ),
        "script_de": (
            "Fuer deutsche Krankenhaeuser im G-DRG-System lagen in den Teamdateien keine EUR-Kostensaetze vor; "
            "daher starten alle sechs EUR-Felder leer fuer echte lokale Hausdaten."
        ),
    },
    {
        "step_id": "4",
        "title_en": "Beat 4 (1:35-2:00): Mewes 2019 Validation (0.00% Stay Gap vs -31.13% Total Gap)",
        "title_de": "Schritt 4 (1:35-2:00): Mewes-2019-Validierung (0,00% Liegedauer vs. -31,13% Gesamt)",
        "preset_id": "us_icu_cost_a_task2",
        "stay_mode": "off",
        "accounting_view": "full_accounting",
        "nav_page": "Validation",
        "facts_en": (
            "On screen: Sepsis stay saving rebuilds $7,704.75 vs $7,704.75 published (0.00% gap). "
            "Partial total rebuilds $7,789.51 vs $11,310.57 (-31.13% gap) with 5 unrecorded sub-table lines listed."
        ),
        "facts_de": (
            "Auf dem Bildschirm: Liegedauer-Ersparnis trifft $7.704,75 exakt (0,00% Abweichung). "
            "Teilrekonstruktion ergibt $7.789,51 statt $11.310,57 (-31,13% Luecke) mit 5 transparent gelisteten Zusatzposten."
        ),
        "script_en": (
            "Our engine matches Mewes 2019's $7,704.75 stay saving with a 0.00% gap and openly reports the -31.13% "
            "gap on the $11,310.57 total rather than inventing five unrecorded sub-table inputs."
        ),
        "script_de": (
            "Die Engine reproduziert die $7.704,75 Liegedauer-Ersparnis aus Mewes 2019 mit 0,00% Abweichung und weist "
            "die -31,13%-Luecke beim Gesamtwert ehrlich aus, statt fehlende Untertabellen zu erfinden."
        ),
    },
)


TOUR_STEPS_BY_ID: dict[str, dict[str, str]] = {
    f"beat_{s['step_id']}": s for s in TOUR_STEPS
}


def render_demo_tour(lang: str = "en") -> None:
    """Render compact 4-step interactive presentation tour banner when enabled."""
    hdr = (
        "Gefuehrte 2-Minuten-Praesentations-Tour (DEMO.md)"
        if lang == "de"
        else "Guided 2-Minute Presentation Tour (DEMO.md)"
    )
    with st.container(border=True):
        st.markdown(f"**{hdr}**")
        step_keys = list(TOUR_STEPS_BY_ID.keys())
        step_key: str = st.radio(
            "Tour step" if lang != "de" else "Tour-Schritt",
            options=step_keys,
            format_func=lambda k: (
                TOUR_STEPS_BY_ID[k]["title_de"]
                if lang == "de"
                else TOUR_STEPS_BY_ID[k]["title_en"]
            ),
            horizontal=True,
            key="tour_step_id",
        )
        step = TOUR_STEPS_BY_ID[step_key]
        facts = step["facts_de"] if lang == "de" else step["facts_en"]
        script = step["script_de"] if lang == "de" else step["script_en"]
        st.caption(facts)
        spoke_lbl = "Sprechtext" if lang == "de" else "Spoken cue"
        st.markdown(f"*{spoke_lbl}:* \"{script}\"")

        btn_lbl = (
            "Diesen Tour-Schritt jetzt laden"
            if lang == "de"
            else "Apply this tour step settings"
        )
        if st.button(btn_lbl, key="apply_tour_step_btn"):
            st.session_state["_pending_tour_config"] = {
                "preset_id": step["preset_id"],
                "stay_mode": step["stay_mode"],
                "accounting_view": step["accounting_view"],
                "nav_page": step["nav_page"],
            }
            st.rerun()


__all__ = ["TOUR_STEPS", "TOUR_STEPS_BY_ID", "render_demo_tour"]
