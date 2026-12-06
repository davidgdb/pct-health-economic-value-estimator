"""English and German (EN/DE) UI label helpers for US and German G-DRG hospital users.

Keeps underlying Streamlit option keys in English so session_state and tests remain
invariant across language switches.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import streamlit as st

SUPPORTED_LANGS: tuple[str, ...] = ("en", "de")

NAV_LABELS_DE: dict[str, str] = {
    "Calculator": "Rechner",
    "Source finder": "Quellensuche",
    "Charts & Sensitivity": "Diagramme & Sensitivitaet",
    "Compare & Thresholds": "Szenariovergleich & Schwellenwerte",
    "Validation": "Validierung",
    "Sources": "Quellen",
    "Assumptions & Limits": "Annahmen & Grenzen",
}

MODE_LABELS_DE: dict[str, str] = {
    "Basic": "Basis",
    "Advanced": "Erweitert",
}

ACCOUNTING_LABELS_DE: dict[str, str] = {
    "direct_cash": "Direkte variable Ausgabenersparnis (nur Pharmazie, Labor, Infektionen)",
    "full_accounting": "Vollkostenunterschied (inkl. Wert freier Bettentage)",
}

UI_STRINGS: dict[str, tuple[str, str]] = {
    "sidebar_title": ("PCT Value Estimator", "PCT-Wertrechner"),
    "sidebar_caption": ("Group 3 Hospital Scenario Tool", "Gruppe 3 Krankenhausszenario-Rechner"),
    "lang_label": ("Language / Sprache", "Language / Sprache"),
    "nav_label": ("Navigation", "Navigation"),
    "mode_label": ("Input mode", "Eingabemodus"),
    "preset_label": ("Scenario preset", "Szenario-Voreinstellung"),
    "stay_label": ("Length-of-stay reduction", "Liegedauer-Reduktion"),
    "custom_stay": ("Custom: edited in Advanced mode", "Benutzerdefiniert: im erweiterten Modus editiert"),
    "accounting_label": ("Headline accounting basis", "Bilanzierungsbasis der Kennzahl"),
    "tour_toggle": ("Guided Demo Tour (2-min script)", "Gefuehrte Demo-Tour (2-Min-Skript)"),
    "reset_btn": ("Reset active preset defaults", "Aktive Voreinstellung zuruecksetzen"),
    "calc_header": (
        "PCT Stewardship Health Economic Calculator",
        "PCT-Stewardship Wirtschaftlichkeitsrechner",
    ),
    "active_preset": ("Active preset:", "Aktive Voreinstellung:"),
    "inputs_expander": ("Hospital and Clinical Inputs", "Krankenhaus- und klinische Eingaben"),
    "headline_sub": ("Headline Result and Accounting Split", "Hauptergebnis und Kostenaufteilung"),
    "kpi_headline": ("Headline Net per Patient", "Nettoergebnis pro Patient"),
    "kpi_full": ("Full Accounting Cost Difference", "Vollkostenunterschied"),
    "kpi_cash": ("Direct Variable Cash Savings", "Direkte variable Ausgabenersparnis"),
    "kpi_beds": ("Freed Bed-Days per Patient", "Freigewordene Bettentage pro Patient"),
    "kpi_be_adh": ("Break-Even Adherence", "Break-Even-Adhaerenz"),
    "kpi_be_p_full": ("Break-Even Test Price (Full)", "Max. Testpreis (Vollkosten)"),
    "kpi_be_p_cash": ("Break-Even Test Price (Cash)", "Max. Testpreis (Direkt-Cash)"),
    "kpi_be_icu": ("ICU Stay Needed for Full Break-Even", "Noetige ITS-Tage fuer Break-Even"),
    "dept_sub": ("Department Cost and Capacity Breakdown", "Abteilungs- und Kapazitaetsaufschluesselung"),
    "dl_csv": ("Download Run Summary (CSV)", "Lauf-Zusammenfassung herunterladen (CSV)"),
    "dl_pdf": ("Download One-Page Summary (PDF)", "Einseitigen Bericht herunterladen (PDF)"),
    "analysis_header": ("Charts and Sensitivity Analysis", "Diagramme und Sensitivitaetsanalyse"),
    "compare_header": (
        "Scenario Comparison and What-Must-Be-True Thresholds",
        "Szenariovergleich und Break-Even-Schwellenwerte",
    ),
    "val_header": (
        "External Model Validation: Mewes et al. (2019)",
        "Externe Modellvalidierung: Mewes et al. (2019)",
    ),
    "sources_header": (
        "Parameter and Preset Source Trace",
        "Parameter- und Szenario-Quellennachweis",
    ),
    "source_finder_header": (
        "Hybrid Source Finder: Validated Catalog and AI Literature Search",
        "Hybride Quellensuche: Validierte Quellen und KI-Literatursuche",
    ),
    "assumptions_header": (
        "Assumptions, Open Team Choices, and Model Limits",
        "Annahmen, offene Team-Entscheidungen und Modellgrenzen",
    ),
    "de_disclaimer_note": (
        "",
        "Entwurf fuer ein Studierendenprojekt, keine medizinische oder finanzielle Beratung.",
    ),
}


def get_lang() -> str:
    """Return active UI language code ('en' or 'de') from Streamlit session_state."""
    val = str(st.session_state.get("ui_lang", "en"))
    return val if val in SUPPORTED_LANGS else "en"


def tr(key: str, lang: str = "en") -> str:
    """Return English or German UI label for a registered key."""
    en_txt, de_txt = UI_STRINGS.get(key, (key, key))
    return de_txt if lang == "de" else en_txt


def nav_label(page: str, lang: str = "en") -> str:
    """Format a navigation page option in English or German."""
    if lang == "de":
        return NAV_LABELS_DE.get(page, page)
    return page


def mode_label(mode: str, lang: str = "en") -> str:
    """Format Basic or Advanced mode option in English or German."""
    if lang == "de":
        return MODE_LABELS_DE.get(mode, mode)
    return mode


def accounting_label_i18n(view: str, lang: str = "en", en_fallback: str = "") -> str:
    """Format accounting basis radio label in English or German."""
    if lang == "de":
        return ACCOUNTING_LABELS_DE.get(view, en_fallback or view)
    return en_fallback or view


__all__ = [
    "SUPPORTED_LANGS",
    "accounting_label_i18n",
    "get_lang",
    "mode_label",
    "nav_label",
    "tr",
]
