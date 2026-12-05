"""Provenance, preset, code-hygiene, and make.py deliverable tests."""

from __future__ import annotations

import ast
import json
from pathlib import Path

from docx import Document
from pptx import Presentation

from engine.model import ModelConfig, run_model
from engine.params import (
    ALLOWED_DEFAULT_STATUSES,
    DISCLAIMER_TEXT,
    PARAMETER_SPECS,
)
from engine.presets import PRESETS, build_preset_inputs
from engine.probabilistic import run_probabilistic_sensitivity
from engine.sensitivity import (
    BreakEvenAdherenceResult,
    break_even_adherence,
    break_even_test_price,
    compute_adherence_curve,
    compute_tornado,
)
from make import build_all
from reports.charts import save_break_even_png, save_tornado_png
from reports.pdf_report import build_executive_pdf_bytes
from reports.pptx_helpers import fmt_break_even, fmt_break_even_note, fmt_money, fmt_test_price
from reports.slides_deck import build_presentation_bytes
from ui.charts import make_break_even_chart, make_comparison_chart, make_department_chart, make_probabilistic_chart, make_tornado_chart
from ui.charts_compare import padded_bar_range
from ui.exports import build_export_csv
from ui.i18n import _STRINGS, tr
from ui.results_view import two_way_test_prices

ROOT_DIR = Path(__file__).resolve().parent.parent


def test_codebase_has_no_ui_in_engine_or_network_imports() -> None:
    ui_forbidden = {"streamlit", "pandas", "plotly", "matplotlib", "pptx", "docx"}
    net_forbidden = {"requests", "urllib", "http", "socket"}
    for folder in ("engine", "reports", "ui"):
        forbidden = (ui_forbidden | net_forbidden) if folder == "engine" else net_forbidden
        for py_file in (ROOT_DIR / folder).glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        assert alias.name.split(".")[0] not in forbidden, f"{py_file.name} imports {alias.name}"
                elif isinstance(node, ast.ImportFrom) and node.module:
                    assert node.module.split(".")[0] not in forbidden, f"{py_file.name} imports {node.module}"
    for top_py in (ROOT_DIR / "app.py", ROOT_DIR / "make.py"):
        tree = ast.parse(top_py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in net_forbidden
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in net_forbidden


def test_line_limits_no_tilde_and_no_em_dash() -> None:
    for folder in ("engine", "reports", "ui", "tests"):
        for py_file in (ROOT_DIR / folder).glob("*.py"):
            lines = py_file.read_text(encoding="utf-8").splitlines()
            assert len(lines) <= 400, f"{py_file} exceeds 400 lines ({len(lines)})"
            text = "\n".join(lines)
            assert "\u2014" not in text, f"Em dash found in {py_file}"
            if folder != "tests":
                assert "~/" not in text, f"Home tilde path found in {py_file}"
    for top_py in (ROOT_DIR / "make.py", ROOT_DIR / "app.py"):
        lines = top_py.read_text(encoding="utf-8").splitlines()
        assert len(lines) <= 400, f"{top_py} exceeds 400 lines ({len(lines)})"
        text = "\n".join(lines)
        assert "\u2014" not in text
        assert "~/" not in text


def test_parameter_provenance_and_presets() -> None:
    assert len(PARAMETER_SPECS) == 22
    for spec in PARAMETER_SPECS:
        assert spec.source.strip() != ""
        if spec.value is not None:
            assert spec.status in ALLOWED_DEFAULT_STATUSES

    assert set(PRESETS.keys()) == {
        "us_icu_cost_a",
        "us_icu_cost_b",
        "us_ward_lrti_cost_a",
        "us_ward_lrti_cost_b",
        "de_icu_gdrg",
    }
    slide3_vals, _ = build_preset_inputs("us_icu_cost_b")
    assert slide3_vals["cost_pct_test"] == 95.81
    assert slide3_vals["cost_abx_day"] == 174.02

    de_vals, _ = build_preset_inputs("de_icu_gdrg")
    de_res = run_model(de_vals, ModelConfig(currency="EUR"))
    assert de_res.cost_ready is False
    assert de_res.delta_abx_days == 2.0


def test_make_build_all_writes_non_empty_deliverables(tmp_path: Path) -> None:
    files = build_all(out_dir=tmp_path)
    expected_names = {
        "results.json",
        "validation.md",
        "sources.csv",
        "executive_summary.pdf",
        "pct_presentation.pptx",
        "executive_brief.docx",
        *(f"tornado_{pid}.png" for pid in PRESETS),
        *(f"break_even_{pid}.png" for pid in PRESETS),
    }
    written_names = {p.name for p in files}
    assert expected_names.issubset(written_names)
    for path in files:
        assert path.exists() and path.stat().st_size > 0

    prs = Presentation(str(tmp_path / "pct_presentation.pptx"))
    assert len(prs.slides) == 8
    for slide in prs.slides:
        slide_text = "\n".join(s.text for s in slide.shapes if s.has_text_frame)
        assert DISCLAIMER_TEXT in slide_text
    assert sum(1 for s in prs.slides[5].shapes if s.shape_type == 13) == 2
    slide5_tables = [
        cell.text
        for shape in prs.slides[4].shapes
        if shape.has_table
        for row in shape.table.rows
        for cell in row.cells
    ]
    assert any("58.97 USD" in txt and "+58.97 USD" not in txt for txt in slide5_tables)

    doc = Document(str(tmp_path / "executive_brief.docx"))
    assert len(doc.tables) == 2
    assert any(DISCLAIMER_TEXT in p.text for p in doc.paragraphs)
    docx_table_text = "\n".join(cell.text for tbl in doc.tables for row in tbl.rows for cell in row.cells)
    for pid in PRESETS:
        assert pid in docx_table_text
    assert "Mewes" in docx_table_text

    payload = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
    assert payload["disclaimer"] == DISCLAIMER_TEXT
    assert set(payload["presets"].keys()) == set(PRESETS.keys())
    assert DISCLAIMER_TEXT in (tmp_path / "sources.csv").read_text(encoding="utf-8")
    assert DISCLAIMER_TEXT in (tmp_path / "validation.md").read_text(encoding="utf-8")


def test_reports_exports_and_i18n_edge_cases(tmp_path: Path) -> None:
    assert fmt_money(-0.0, "USD") == "0.00 USD"
    assert fmt_money(-0.001, "USD") == "0.00 USD"
    assert fmt_break_even(BreakEvenAdherenceResult(None, "locked_no_a_ref", 10.0, 20.0, "locked")) == "Locked (no A_ref)"
    assert fmt_break_even(BreakEvenAdherenceResult(None, "locked_no_a_ref", 10.0, 20.0, "locked"), lang="de") == "Gesperrt (ohne A_ref)"
    assert fmt_break_even(BreakEvenAdherenceResult(None, "impossible", 10.0, 5.0, "imp")) == "Not achievable"
    assert fmt_break_even(BreakEvenAdherenceResult(0.45, "ok", 10.0, 20.0, "ok")) == "45.0%"
    assert fmt_break_even(BreakEvenAdherenceResult(0.0, "always_breaks_even", 0.0, 20.0, "zero"), lang="de") == "0.0% (Testkosten 0)"
    assert fmt_break_even(BreakEvenAdherenceResult(1.15, "above_100pct", 10.0, 20.0, "above"), lang="de") == ">100% (115.0%)"
    assert fmt_test_price(58.9727, "USD", True) == "58.97 USD"
    assert fmt_test_price(None, "USD", False, lang="de") == "Stueckkosten fehlen"
    assert fmt_test_price(None, "USD", True, lang="en") == "N/A (0 tests)"
    assert fmt_test_price(None, "USD", True, lang="de") == "Entfaellt (0 Tests)"
    assert "45.0%" in fmt_break_even_note(BreakEvenAdherenceResult(0.45, "ok", 10.0, 20.0, "ok"), lang="de")
    for st_code, expected_sub in [
        ("missing_costs", "Stueckkosten"),
        ("locked_no_a_ref", "1,0x"),
        ("always_breaks_even", "Testkosten sind 0"),
        ("impossible", "unter den PCT-Testkosten"),
        ("above_100pct", "115.0%"),
    ]:
        note_de = fmt_break_even_note(BreakEvenAdherenceResult(1.15 if st_code == "above_100pct" else None, st_code, 10.0, 20.0, "x"), lang="de")
        assert expected_sub in note_de

    # PDF with missing German costs and PDF with active AMR + annual cohort + zero PCT tests (EN & DE)
    de_inputs, de_sources = build_preset_inputs("de_icu_gdrg")
    de_res = run_model(de_inputs, ModelConfig(currency="EUR"))
    de_be = break_even_adherence(de_inputs, ModelConfig(currency="EUR"))
    de_pdf = build_executive_pdf_bytes(PRESETS["de_icu_gdrg"], "SAPS", "Off", de_res, de_be, None, lang="de")
    assert de_pdf.startswith(b"%PDF")
    de_pdf_en = build_executive_pdf_bytes(PRESETS["de_icu_gdrg"], "SAPS", "Off", de_res, de_be, None, lang="en")
    assert de_pdf_en.startswith(b"%PDF")

    us_inputs, us_sources = build_preset_inputs("us_icu_cost_a")
    us_inputs["annual_eligible_patients"] = 250.0
    us_inputs["pct_tests_per_patient"] = 0.0
    us_inputs["p_amr_usual"] = 0.04
    us_inputs["delta_p_amr_ref"] = 0.01
    us_cfg = ModelConfig(apply_cpi_2025=True)
    us_res = run_model(us_inputs, us_cfg)
    us_be = break_even_adherence(us_inputs, us_cfg)
    us_pdf = build_executive_pdf_bytes(PRESETS["us_icu_cost_a"], "SAPS 2016", "Off", us_res, us_be, None)
    assert us_pdf.startswith(b"%PDF")
    us_pdf_de = build_executive_pdf_bytes(PRESETS["us_icu_cost_a"], "SAPS 2016", "Off", us_res, us_be, None, lang="de")
    assert us_pdf_de.startswith(b"%PDF")

    csv_text = build_export_csv(us_inputs, us_sources, us_res, us_be, None, allow_cpi_2025=False).decode("utf-8")
    assert "cpi_multiplier" in csv_text
    assert "break_even_adherence_status" in csv_text
    assert "2019 base" in csv_text
    assert "USD (2025 CPI-adj.)" in csv_text
    assert "annual_direct_cash_net_saving" in csv_text
    assert "annual_total_net_cost_difference" in csv_text
    assert DISCLAIMER_TEXT in csv_text

    # Empty PNG chart fallbacks, max_bars tornado PNG, and interactive chart helpers
    empty_t = save_tornado_png([], None, "EUR", "Empty Tornado", tmp_path / "empty_t.png")
    empty_b = save_break_even_png([], de_be, None, "EUR", "Empty BE", tmp_path / "empty_b.png")
    assert empty_t.exists() and empty_t.stat().st_size > 0
    assert empty_b.exists() and empty_b.stat().st_size > 0
    assert padded_bar_range([0.0, 0.0]) == [-1.0, 1.0]
    be_fig = make_break_even_chart([], de_be, 0.5, "EUR")
    assert len(be_fig.data) == 2
    assert be_fig.data[0].hovertemplate is not None
    curve_inputs, _ = build_preset_inputs("us_icu_cost_a")
    curve_res_be = break_even_adherence(curve_inputs, ModelConfig())
    us_be_fig = make_break_even_chart(
        compute_adherence_curve(curve_inputs, ModelConfig()),
        curve_res_be,
        0.53,
        "USD",
    )
    assert all(tr_obj.hovertemplate is not None for tr_obj in us_be_fig.data)
    cmp_fig = make_comparison_chart("A: US", us_res, "B: DE", de_res, lang="de")
    assert len(cmp_fig.data) == 2
    assert "USD" in (cmp_fig.data[0].hovertemplate or "")
    assert "EUR" in (cmp_fig.data[1].hovertemplate or "")
    base_cmp_inputs, _ = build_preset_inputs("us_icu_cost_a")
    base_cmp_res = run_model(base_cmp_inputs, ModelConfig())
    cmp_no_amr = make_comparison_chart("A: Base", base_cmp_res, "B: Base", base_cmp_res, lang="en")
    assert len(cmp_no_amr.data[0].x) == 6
    cmp_amr = make_comparison_chart("A: Base", base_cmp_res, "B: AMR", us_res, lang="en")
    assert len(cmp_amr.data[0].x) == 7
    assert "+0" not in list(cmp_amr.data[0].text)
    assert "0" in list(cmp_amr.data[0].text)
    tor_fig = make_tornado_chart([], 0.0, "USD", lang="en")
    assert len(tor_fig.data) == 2
    assert "customdata[2]" in (tor_fig.data[0].hovertemplate or "")
    assert ":+,.2f" in (tor_fig.data[0].hovertemplate or "")

    # Department chart omits inactive AMR bar and includes it when active
    base_inputs, _ = build_preset_inputs("us_icu_cost_a")
    base_res = run_model(base_inputs, ModelConfig())
    fig_no_amr = make_department_chart(base_res, lang="en")
    assert len(fig_no_amr.data[0].x) == 5
    assert fig_no_amr.data[0].cliponaxis is False
    assert fig_no_amr.data[0].hovertemplate is not None
    assert "+0.00" not in list(fig_no_amr.data[0].text)
    assert "0.00" in list(fig_no_amr.data[0].text)
    fig_amr = make_department_chart(us_res, lang="de")
    assert len(fig_amr.data[0].x) == 6
    assert "2025 CPI-adj." in (fig_amr.layout.yaxis.title.text or "")

    # Tornado PNG max_bars truncation and two_way_test_prices dynamic custom price / tiny EUR deduplication
    assert two_way_test_prices(base_inputs, ModelConfig(), "USD", 1.0, 75.0) == [27.22, 49.66, 75.0, 95.81]
    assert two_way_test_prices(base_inputs, ModelConfig(), "USD", 1.0, 49.66) is None
    tor_bars = compute_tornado(base_inputs, ModelConfig(), sources=us_sources)
    tor_3 = save_tornado_png(tor_bars, base_res.department.total_net_cost_difference, "USD", "Top 3", tmp_path / "tor_3.png", max_bars=3)
    assert tor_3.exists() and tor_3.stat().st_size > 0
    de_filled_inputs = dict(de_inputs)
    de_filled_inputs.update({"cost_icu_day": 1200.0, "cost_ward_day": 700.0, "cost_abx_day": 50.0, "cost_pct_test": 0.01, "cost_cdi_case": 5000.0})
    assert two_way_test_prices(de_filled_inputs, ModelConfig(currency="EUR", allow_cpi_2025=False), "EUR", 1.0, 0.01) == [0.01]

    prob = run_probabilistic_sensitivity(base_inputs, ModelConfig(), n_runs=50, seed=42)
    fig_prob = make_probabilistic_chart(prob, "USD", lang="de")
    assert len(fig_prob.data) == 1
    assert fig_prob.data[0].hovertemplate is not None
    assert len(fig_prob.layout.annotations) == 4

    # PPTX Slide 6 subtitle reflects passed chart_preset_label
    pptx_bytes = build_presentation_bytes(chart_preset_label="Custom Test Preset")
    from io import BytesIO
    prs_custom = Presentation(BytesIO(pptx_bytes))
    slide6_texts = [shape.text for shape in prs_custom.slides[5].shapes if shape.has_text_frame]
    assert any("Custom Test Preset" in txt for txt in slide6_texts)

    assert set(_STRINGS["en"].keys()) == set(_STRINGS["de"].keys())
    for lang in ("en", "de"):
        for key in _STRINGS[lang]:
            val = tr(lang, key)
            assert val.strip() != ""
            assert "\u2014" not in val


def test_make_main_returns_zero(tmp_path: Path, monkeypatch: object) -> None:
    import make

    monkeypatch.setattr(make, "OUT_DIR", tmp_path)  # type: ignore[attr-defined]
    assert make.main() == 0
    assert (tmp_path / "results.json").exists()
