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
    "kpi_be_p_full": ("Test Price Limit, Full Cost", "Max. Testpreis (Vollkosten)"),
    "kpi_be_p_cash": ("Test Price Limit, Cash Only", "Max. Testpreis (Direkt-Cash)"),
    "kpi_be_icu": ("ICU Days Needed to Break Even", "Noetige ITS-Tage fuer Break-Even"),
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
    # Calculator: intro, verdict and help lines.
    "calc_lede": (
        "Does procalcitonin (PCT) blood testing pay off in a hospital? "
        "This tool compares usual care with PCT-guided antibiotic use, per patient and per year. "
        "The result is shown first. Change the inputs below to see how it moves.",
        "Lohnt sich der Procalcitonin-Bluttest (PCT) im Krankenhaus? "
        "Das Tool vergleicht die uebliche Versorgung mit PCT-gesteuerter Antibiotikagabe, pro Patient und pro Jahr. "
        "Das Ergebnis steht oben. Aendern Sie die Eingaben unten, um zu sehen, wie es sich bewegt.",
    ),
    "show_sources_toggle": (
        "Show the full source under each input",
        "Vollstaendige Quelle unter jeder Eingabe zeigen",
    ),
    "per_patient": ("per patient", "pro Patient"),
    "no_result_big": ("No result yet", "Noch kein Ergebnis"),
    "no_result_txt": ("Fill in the missing inputs below.", "Bitte die fehlenden Eingaben unten ausfuellen."),
    "verdict_pos": (
        "The PCT pathway saves money for each patient treated, compared with usual care.",
        "Der PCT-Pfad spart pro behandeltem Patient Geld im Vergleich zur ueblichen Versorgung.",
    ),
    "verdict_neg": (
        "The PCT pathway costs more than usual care for each patient treated.",
        "Der PCT-Pfad kostet pro behandeltem Patient mehr als die uebliche Versorgung.",
    ),
    "verdict_even": (
        "The PCT pathway and usual care cost about the same.",
        "PCT-Pfad und uebliche Versorgung kosten etwa gleich viel.",
    ),
    "verdict_adh": (
        " It pays for itself if clinicians follow the PCT advice in at least {pct} of cases.",
        " Er traegt sich selbst, wenn das Team der PCT-Empfehlung in mindestens {pct} der Faelle folgt.",
    ),
    "verdict_no_adh": (
        " Even if every clinician follows the PCT advice, it does not pay.",
        " Selbst wenn alle der PCT-Empfehlung folgen, rechnet es sich nicht.",
    ),
    "verdict_price": (
        " The test price would need to be under {price}.",
        " Der Testpreis muesste unter {price} liegen.",
    ),
    "verdict_basis_full": (
        "Counted as: full cost, including the value of freed hospital beds (that part is not cash).",
        "Gezaehlt als: Vollkosten, inklusive Wert freier Krankenhausbetten (dieser Teil ist kein Bargeld).",
    ),
    "verdict_basis_cash": (
        "Counted as: cash only (pharmacy, lab and infection spend).",
        "Gezaehlt als: nur Ausgaben (Apotheke, Labor, Infektionen).",
    ),
    "kpi_help": (
        "**Full cost** = cash savings plus the value of freed bed-days. "
        "**Cash** = pharmacy, lab and infection spend only. "
        "**Break-even** = the point where savings equal the cost of testing. "
        "**Bed-day value**: a freed bed goes to the next patient; it is not money back.",
        "**Vollkosten** = Ausgabenersparnis plus Wert freier Bettentage. "
        "**Ausgaben** = nur Apotheke, Labor und Infektionen. "
        "**Break-even** = der Punkt, an dem die Ersparnis die Testkosten deckt. "
        "**Bettentage-Wert**: ein freies Bett geht an den naechsten Patienten; es ist kein Geld zurueck.",
    ),
    "adh_not_reachable": ("Not reachable", "Nicht erreichbar"),
    "adh_over_100": ("needs more than 100%", "braucht mehr als 100%"),
    # Source finder guide.
    "sf_guide": (
        "Every number in the calculator needs a source. Use this page to find one.\n\n"
        "1. **Look up** a value the team already checked (works offline). One click puts it in the model.\n"
        "2. **Search** the literature, or paste text and let a local model read it (optional).\n"
        "3. **Check the quote.** For values found in step 2, the app tests that the quote and the number are really in the text.\n"
        "4. **Confirm** a step 2 value yourself. Only then does it enter the model.\n\n"
        "**Undo** at the top of the page takes the last applied value out again.",
        "Jede Zahl im Rechner braucht eine Quelle. Auf dieser Seite finden Sie eine.\n\n"
        "1. **Nachschlagen**: ein Wert, den das Team schon geprueft hat (offline). Ein Klick setzt ihn ins Modell.\n"
        "2. **Suchen** in der Literatur, oder Text einfuegen und von einem lokalen Modell lesen lassen (optional).\n"
        "3. **Zitat pruefen.** Bei Werten aus Schritt 2 prueft die App, dass Zitat und Zahl wirklich im Text stehen.\n"
        "4. **Bestaetigen** Sie einen Wert aus Schritt 2 selbst. Erst dann geht er ins Modell.\n\n"
        "**Rueckgaengig** oben auf der Seite nimmt den zuletzt gesetzten Wert wieder heraus.",
    ),
    "sf_step1": ("Step 1: Look up a validated source (offline)", "Schritt 1: Gepruefte Quelle nachschlagen (offline)"),
    "sf_step2": (
        "Step 2: Search the literature (optional, needs a local model)",
        "Schritt 2: Literatur durchsuchen (optional, braucht ein lokales Modell)",
    ),
    "sf_step34": (
        "Steps 3 and 4: Check the quote and confirm (only for step 2 values)",
        "Schritte 3 und 4: Zitat pruefen und bestaetigen (nur fuer Werte aus Schritt 2)",
    ),
    "sf_step34_empty": (
        "Nothing to check yet. This part is only for values found by the AI search or in pasted text. "
        "Values from Step 1 were already checked by the team, so they need no quote check.",
        "Noch nichts zu pruefen. Dieser Teil gilt nur fuer Werte aus der KI-Suche oder aus eingefuegtem Text. "
        "Werte aus Schritt 1 hat das Team schon geprueft; sie brauchen keine Zitatpruefung.",
    ),
    "sf_apply_btn": ("Apply", "Setzen"),
    "sf_undo_btn": ("Undo last applied source", "Letzte Quelle rueckgaengig"),
    "sf_dl_short": ("Download CSV", "CSV herunterladen"),
    "sf_show_details": (
        "Show technical details (internal names, file lines, settings)",
        "Technische Details zeigen (interne Namen, Dateizeilen, Einstellungen)",
    ),
    "sf_list_first": (
        "Showing the first {n} of {total}. Pick an input or type a keyword above to narrow the list.",
        "Die ersten {n} von {total}. Waehlen Sie eine Eingabe oder ein Stichwort oben, um die Liste zu kuerzen.",
    ),
    "sf_list_more": ("Show the other {n} validated sources", "Die anderen {n} geprueften Quellen zeigen"),
    "sf_list_count": (
        "{n} validated source option(s) for the active currency ({cur}).",
        "{n} gepruefte Quellen fuer die aktive Waehrung ({cur}).",
    ),
    # Charts page captions.
    "an_tornado_what": (
        "What it shows: how far the result moves when one input is changed to its low and high sourced value. "
        "Bars start at the base case (dashed line). Longer bars mean the result depends more on that input. "
        "Source and status of each input are in the table below the chart.",
        "Was es zeigt: wie weit sich das Ergebnis bewegt, wenn eine Eingabe auf ihren niedrigen und hohen Quellwert gesetzt wird. "
        "Die Balken starten beim Basisfall (gestrichelte Linie). Laengere Balken heissen: das Ergebnis haengt staerker von dieser Eingabe ab. "
        "Quelle und Status jeder Eingabe stehen in der Tabelle unter dem Diagramm.",
    ),
    "an_adh_what": (
        "What it shows: the share of cases where doctors must follow the PCT advice so that the test pays for itself. "
        "Where the line crosses zero is the break-even.",
        "Was es zeigt: der Anteil der Faelle, in denen Aerzte der PCT-Empfehlung folgen muessen, damit sich der Test traegt. "
        "Wo die Linie die Null kreuzt, liegt der Break-even.",
    ),
    "an_price_what": (
        "What it shows: the highest price per test at which the pathway still breaks even.",
        "Was es zeigt: der hoechste Preis pro Test, bei dem sich der Pfad noch traegt.",
    ),
    "an_psa_what": (
        "PSA (probabilistic sensitivity analysis) means: the app reruns the model many times, "
        "each time drawing every uncertain input at random from its sourced low-to-high range, "
        "and shows how the results spread.",
        "PSA (probabilistische Sensitivitaetsanalyse) heisst: die App rechnet das Modell viele Male neu, "
        "jedes Mal mit zufaellig gezogenen Werten aus dem belegten Bereich jeder unsicheren Eingabe, "
        "und zeigt, wie die Ergebnisse streuen.",
    ),
    "an_psa_mean_why": (
        "Why the average is not the base case ({base}): the base case uses one point value per input. "
        "For some inputs that point sits near one end of the sourced range, so most random draws fall on the other side of it{names}.",
        "Warum der Mittelwert nicht dem Basisfall ({base}) entspricht: der Basisfall nutzt einen Punktwert pro Eingabe. "
        "Bei einigen Eingaben liegt dieser Punkt nahe an einem Ende des belegten Bereichs, daher liegen die meisten Zufallswerte auf der anderen Seite{names}.",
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
