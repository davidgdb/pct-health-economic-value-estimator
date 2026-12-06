"""Headless Streamlit AppTest smoke and interaction tests for app.py.

Exercises Basic and Advanced modes, preset switching (including the empty EUR
German G-DRG preset), the stay-reduction switch, accounting views, and every
navigation page while checking headline numbers and the project disclaimer.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import DISCLAIMER

APP_PATH = Path(__file__).resolve().parent.parent / "app.py"

TEXT_COLLECTIONS: tuple[str, ...] = (
    "title",
    "header",
    "subheader",
    "markdown",
    "caption",
    "text",
    "code",
    "info",
    "warning",
    "success",
    "error",
    "metric",
    "dataframe",
    "table",
    "number_input",
    "slider",
    "selectbox",
    "radio",
    "checkbox",
    "toggle",
)


def _screen_text(at: AppTest) -> str:
    """Collect visible text, metric values, dataframe cells, and widget labels."""
    chunks: list[str] = []
    for container in (at, at.sidebar):
        for attr in TEXT_COLLECTIONS:
            try:
                items = list(getattr(container, attr, ()))
            except Exception:
                items = []
            for element in items:
                for field in ("label", "value", "body", "delta"):
                    try:
                        val = getattr(element, field, None)
                    except Exception:
                        val = None
                    if val is None:
                        continue
                    if hasattr(val, "to_string"):
                        chunks.append(val.to_string())
                    else:
                        chunks.append(str(val))
    return "\n".join(chunks)


def _set_choice(at: AppTest, key: str, value: str) -> None:
    """Set a radio, selectbox, or segmented_control widget by key and rerun."""
    accessors: list[Any] = [
        at.sidebar.radio,
        at.sidebar.selectbox,
        at.radio,
        at.selectbox,
    ]
    for container in (at.sidebar, at):
        seg = getattr(container, "segmented_control", None)
        if seg is not None:
            accessors.append(seg)

    for accessor in accessors:
        try:
            widget = accessor(key=key)
        except (KeyError, ValueError):
            continue
        widget.set_value(value)
        at.run(timeout=30)
        return
    raise KeyError(f"Choice widget with key={key!r} not found in AppTest tree")


def _has_negative_amount(screen: str, digits: str) -> bool:
    """Return True if a negative currency or plain negative figure appears on screen."""
    tokens = (
        f"-{digits}",
        f"-${digits}",
        f"\u2212{digits}",
        f"\u2212${digits}",
        f"-USD {digits}",
    )
    return any(tok in screen for tok in tokens)


def test_app_smoke_basic_mode(monkeypatch: Any) -> None:
    """Verify default Basic mode renders +$46.56/patient, 44.6% break-even, and DISCLAIMER with zero network calls.

    Hand-worked base headline check (preset us_icu_cost_a_task2):
    - ABX ($114.26) + CDI ($180.60352) - PCT tests ($248.30) = +$46.56352 (+$46.56).
    - Break-even adherence = 0.53 * 248.30 / 294.86352 = 44.63% (44.6%).
    """
    def _forbid_network(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("App startup and tab rendering must not open network connections.")

    monkeypatch.setattr("urllib.request.urlopen", _forbid_network)
    at = AppTest.from_file(str(APP_PATH), default_timeout=30)
    at.run(timeout=30)
    assert not at.exception

    screen = _screen_text(at)
    assert DISCLAIMER in screen
    assert "46.56" in screen
    assert "44.6%" in screen
    assert not _has_negative_amount(screen, "46.56")

    # Opening Source finder without clicking Run AI Source Finder must also stay 100% offline.
    _set_choice(at, "nav_page", "Source finder")
    assert not at.exception
    sf_screen = _screen_text(at)
    assert DISCLAIMER in sf_screen
    assert "No Step 2 search has run yet" in sf_screen


def test_app_smoke_advanced_mode() -> None:
    """Verify switching input_mode to Advanced exposes CDI/AMR/CPI controls without error."""
    at = AppTest.from_file(str(APP_PATH), default_timeout=30)
    at.run(timeout=30)
    assert not at.exception

    at.sidebar.radio(key="input_mode").set_value("Advanced").run(timeout=30)
    assert not at.exception

    screen = _screen_text(at)
    assert DISCLAIMER in screen
    assert "46.56" in screen
    assert ("C. difficile" in screen) or ("difficile" in screen)
    assert ("AMR" in screen) or ("resistant" in screen.lower())
    assert "CPI" in screen


def test_app_presets_stay_switch_and_all_navigation_pages() -> None:
    """Verify preset switching, conservative stay mode, accounting view, and all nav pages.

    Hand-worked headline checks across interactive switches:
    1. Preset us_icu_cost_b_slide3 (Slide 3 Cost Table B, stay_mode='off'):
       2.0 * $174.02 ($348.04) + 0.016 * $3,909.25 ($62.548) - 5 * $95.81 ($479.05)
       = -$68.462 (-$68.46).
    2. Preset de_icu_drg_tab1 (Germany G-DRG with empty EUR costs):
       Must render cleanly with zero exceptions even when all 6 EUR unit costs are None.
    3. Preset us_icu_cost_a_task2 with stay_mode='conservative' (Balk 0.2 ICU + 0.9 ward d):
       - CDI paused by double-counting guard -> CDI saving = $0.00.
       - Bed-day value = 0.2 * $1,893.15 ($378.63) + 0.9 * $1,270.58 ($1,143.522) = $1,522.152.
       - Direct cash net = $114.26 - $248.30 = -$134.04.
       - Full accounting net = $1,522.152 - $134.04 = +$1,388.112 (+$1,388.11).
    """
    at = AppTest.from_file(str(APP_PATH), default_timeout=30)
    at.run(timeout=30)
    assert not at.exception

    # 1. Switch to Cost Table B preset (-$68.46/patient).
    _set_choice(at, "preset_id", "us_icu_cost_b_slide3")
    assert not at.exception
    screen_b = _screen_text(at)
    assert DISCLAIMER in screen_b
    assert _has_negative_amount(screen_b, "68.46")

    # 2. Switch to Germany G-DRG empty EUR preset (must not crash on None unit costs).
    _set_choice(at, "preset_id", "de_icu_drg_tab1")
    assert not at.exception
    screen_de = _screen_text(at)
    assert DISCLAIMER in screen_de
    assert "EUR" in screen_de

    # 3. Switch back to Cost Table A and enable Balk conservative stay mode (+$1,388.11).
    _set_choice(at, "preset_id", "us_icu_cost_a_task2")
    assert not at.exception
    _set_choice(at, "accounting_view", "full_accounting")
    assert not at.exception
    _set_choice(at, "stay_mode", "conservative")
    assert not at.exception
    screen_cons = _screen_text(at)
    assert DISCLAIMER in screen_cons
    assert ("1,388.11" in screen_cons) or ("1388.11" in screen_cons)
    assert not _has_negative_amount(screen_cons, "1,388.11")

    # Check direct_cash accounting view on conservative stay (-$134.04).
    _set_choice(at, "accounting_view", "direct_cash")
    assert not at.exception
    screen_cash = _screen_text(at)
    assert _has_negative_amount(screen_cash, "134.04")

    # 4. Step through all non-Calculator navigation pages including Compare & Thresholds.
    for page_name in (
        "Source finder",
        "Charts & Sensitivity",
        "Compare & Thresholds",
        "Validation",
        "Sources",
        "Assumptions & Limits",
    ):
        _set_choice(at, "nav_page", page_name)
        assert not at.exception, f"Unhandled exception on page {page_name!r}"
        page_screen = _screen_text(at)
        assert DISCLAIMER in page_screen, f"Missing DISCLAIMER on page {page_name!r}"
        if page_name == "Source finder":
            assert ("Validated" in page_screen) or ("Source Finder" in page_screen)
        elif page_name == "Compare & Thresholds":
            assert ("Scenario A" in page_screen) or ("What Must Be True" in page_screen)
        elif page_name == "Validation":
            assert "Mewes" in page_screen
            assert ("7,704.75" in page_screen) or ("7704.75" in page_screen)
            assert "-31.13" in page_screen
        elif page_name == "Sources":
            assert ("cost_pct_test" in page_screen) or ("seen in team file" in page_screen)
        elif page_name == "Assumptions & Limits":
            assert ("adherence" in page_screen.lower()) or ("drg" in page_screen.lower())


def test_app_custom_stay_sync_eur_guards_bilingual_and_demo_tour() -> None:
    """Verify Advanced custom stay sync, EUR missing-unit labels, German toggle, and tour.

    Hand-worked custom stay check (us_icu_cost_a_task2, delta_icu_days_ref = 1.0 in Advanced):
    - CDI pauses under stay double-count guard -> $0.00 CDI saving.
    - ICU bed value = 1.0 * $1,893.15 = $1,893.15; ABX = $114.26; PCT tests = $248.30.
    - Full accounting net = 1,893.15 + 114.26 - 248.30 = +$1,759.11.
    - Selecting 'off' in sidebar restores +$46.56 immediately without lag.
    """
    at = AppTest.from_file(str(APP_PATH), default_timeout=30)
    at.run(timeout=30)
    assert not at.exception

    _set_choice(at, "input_mode", "Advanced")
    assert not at.exception

    at.number_input(key="input_delta_icu_days_ref").set_value(1.0).run(timeout=30)
    assert not at.exception
    assert at.sidebar.selectbox(key="stay_mode").value == "custom"
    custom_screen = _screen_text(at)
    assert ("1,759.11" in custom_screen) or ("1759.11" in custom_screen)

    # Selecting 'off' in sidebar must immediately restore +$46.56 without being overwritten.
    _set_choice(at, "stay_mode", "off")
    assert not at.exception
    assert at.sidebar.selectbox(key="stay_mode").value == "off"
    assert "46.56" in _screen_text(at)

    # Toggle German UI labels and verify DISCLAIMER still appears cleanly.
    _set_choice(at, "ui_lang", "de")
    assert not at.exception
    de_screen = _screen_text(at)
    assert DISCLAIMER in de_screen
    assert "Wirtschaftlichkeitsrechner" in de_screen
    assert "Vollkostenunterschied" in de_screen

    _set_choice(at, "ui_lang", "en")
    assert not at.exception

    # Enable Guided Demo Tour and apply Beat 4 (Mewes Validation).
    at.sidebar.checkbox(key="show_demo_tour").set_value(True).run(timeout=30)
    assert not at.exception
    _set_choice(at, "tour_step_id", "beat_4")
    assert not at.exception
    at.button(key="apply_tour_step_btn").click().run(timeout=30)
    assert not at.exception
    assert at.sidebar.radio(key="nav_page").value == "Validation"
    tour_screen = _screen_text(at)
    assert DISCLAIMER in tour_screen
    assert ("7,704.75" in tour_screen) or ("7704.75" in tour_screen)

    # Verify Germany G-DRG missing-input warning displays EUR units rather than USD.
    _set_choice(at, "nav_page", "Calculator")
    _set_choice(at, "input_mode", "Basic")
    _set_choice(at, "preset_id", "de_icu_drg_tab1")
    assert not at.exception
    eur_screen = _screen_text(at)
    assert "EUR/day" in eur_screen
    assert "EUR/test" in eur_screen
    assert "USD/day" not in eur_screen
