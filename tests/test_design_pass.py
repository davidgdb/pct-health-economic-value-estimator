"""App checks for the design pass: list counts, German text, tornado axis cut.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.model import run_model
from engine.presets import load_preset
from engine.sensitivity import compute_tornado
from engine.source_finder import search_validated_sources
from ui.charts_plotly import make_tornado_plotly

APP_PATH = ROOT / "app.py"


def _open(page: str) -> AppTest:
    at = AppTest.from_file(str(APP_PATH), default_timeout=30)
    at.run(timeout=30)
    at.sidebar.radio(key="nav_page").set_value(page).run(timeout=30)
    assert not at.exception
    return at


def test_source_finder_every_source_has_a_button_and_counts_match():
    at = _open("Source finder")
    total = len(search_validated_sources(param_name="__all__", query="", currency="USD"))
    apply_buttons = [b for b in at.button if str(b.key).startswith(("sf_val_", "sf_valmore_"))]
    assert len(apply_buttons) == total
    captions = " ".join(c.value for c in at.caption)
    assert f"first 8 of {total}" in captions
    assert "validated source option(s)" not in captions
    labels = [e.label for e in at.expander]
    assert f"Show the other {total - 8} validated sources" in labels


def test_apply_shows_feedback_next_to_the_button():
    at = _open("Source finder")
    btn = next(b for b in at.button if b.key == "sf_val_icu_days_usual__mewes_icu")
    btn.click().run(timeout=30)
    assert not at.exception
    assert any("Applied: Usual care ICU stay = 12" in s.value for s in at.success)
    at.button(key="sf_undo_btn").click().run(timeout=30)
    assert any("Undone: Usual care ICU stay is back to" in i.value for i in at.info)


def test_german_calculator_has_no_english_lede_or_verdict():
    at = AppTest.from_file(str(APP_PATH), default_timeout=30)
    at.run(timeout=30)
    at.sidebar.radio(key="ui_lang").set_value("de").run(timeout=30)
    assert not at.exception
    md = " ".join(m.value for m in at.markdown)
    assert "Lohnt sich" in md
    assert "spart" in md
    assert "saves money" not in md
    assert "Does procalcitonin" not in md
    assert at.toggle(key="show_input_sources").label.startswith("Vollstaendige")


def test_tornado_axis_is_cut_when_one_bar_dominates():
    inputs, settings, _ = load_preset("us_icu_cost_a_task2")
    result = run_model(inputs, settings)
    rows = compute_tornado(inputs, settings)
    fig = make_tornado_plotly(result, rows)
    x_range = fig.layout.xaxis.range
    assert x_range is not None and x_range[1] < 2000
    assert any("bar cut" in a.text for a in fig.layout.annotations)
    assert all("[" not in str(y) for y in fig.data[0].y)
