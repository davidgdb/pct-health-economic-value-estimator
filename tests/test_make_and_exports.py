"""Integration tests for offline artifact generation (make.py) and reporting exports.

Verifies JSON, Markdown validation report, CSV source trace, PNG charts across all
5 presets, .pptx slide deck, .docx handover document, one-page PDF, and run CSV export.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import csv
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import (
    DISCLAIMER,
    PARAMS,
    PRESETS,
    compute_break_even_summary,
    compute_tornado,
    load_preset,
    run_model,
)
import make
from reporting.charts_mpl import build_one_page_pdf_bytes
from reporting.exports import build_run_csv_string
from reporting.pdf_report import missing_summary_lines

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


@pytest.fixture(scope="module")
def built_out(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, object]]:
    """Run make.build_all once into a clean temporary directory for this module."""
    out_dir = tmp_path_factory.mktemp("pct_build_out")
    manifest = make.build_all(out_dir)
    return out_dir, manifest


def test_build_all_results_json(built_out: tuple[Path, dict[str, object]]) -> None:
    """Verify results.json is valid JSON containing disclaimer, all 5 presets, sensitivity, and validation.

    Hand-worked check for base preset inside results.json:
    - us_icu_cost_a_task2 net per patient = 114.26 + 180.60352 - 248.30 = +$46.56352.
    - Validation stay saving = 3.6 * 1,893.15 + 0.7 * 1,270.58 = $7,704.746 vs $7,704.75.
    """
    out_dir, manifest = built_out
    assert isinstance(manifest, dict)

    results_path = out_dir / "results.json"
    assert results_path.is_file()
    raw_text = results_path.read_text(encoding="utf-8")
    data = json.loads(raw_text)
    assert isinstance(data, dict)

    assert "disclaimer" in data
    assert DISCLAIMER in str(data["disclaimer"])

    assert "validation" in data
    val_dump = json.dumps(data["validation"])
    assert "7704.75" in val_dump
    assert "11310.57" in val_dump

    presets_container = data.get("presets", data)
    assert isinstance(presets_container, dict)
    for preset_id in PRESETS:
        assert preset_id in presets_container, f"Missing preset {preset_id} in results.json"

    assert "tornado_rows" in raw_text
    assert "break_even" in raw_text
    assert "flip_thresholds" in raw_text
    assert "psa_summary" in raw_text
    assert "scenario_comparisons" in data

    base_entry = presets_container["us_icu_cost_a_task2"]
    assert isinstance(base_entry, dict)
    tornado_rows = base_entry.get("tornado_rows", data.get("tornado_rows"))
    break_even = base_entry.get("break_even", data.get("break_even"))
    flip_rows = base_entry.get("flip_thresholds")
    psa_summary = base_entry.get("psa_summary")
    assert isinstance(tornado_rows, list) and len(tornado_rows) >= 6
    assert isinstance(break_even, dict) and len(break_even) >= 2
    assert isinstance(flip_rows, list) and len(flip_rows) >= 5
    assert isinstance(psa_summary, dict) and psa_summary.get("can_compute") is True
    assert "46.56" in json.dumps(base_entry)


def test_build_all_validation_markdown(built_out: tuple[Path, dict[str, object]]) -> None:
    """Verify validation.md contains the disclaimer and exact Mewes 2019 figures and gap.

    Hand-worked validation figures required in validation.md:
    - Published stay saving: $7,704.75 (rebuilt $7,704.746)
    - Published total saving: $11,310.57 (partial rebuild $7,789.51, gap -31.13%)
    """
    out_dir, _ = built_out
    val_md_path = out_dir / "validation.md"
    assert val_md_path.is_file()
    text = val_md_path.read_text(encoding="utf-8")

    assert DISCLAIMER in text
    assert ("7,704.75" in text) or ("7704.75" in text)
    assert ("11,310.57" in text) or ("11310.57" in text)
    assert "-31.13%" in text


def test_build_all_sources_csv(built_out: tuple[Path, dict[str, object]]) -> None:
    """Verify sources.csv is readable by csv.DictReader and covers all 22 PARAMS with provenance."""
    out_dir, _ = built_out
    sources_path = out_dir / "sources.csv"
    assert sources_path.is_file()

    with sources_path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        assert reader.fieldnames is not None and len(reader.fieldnames) >= 3
        rows = list(reader)

    assert len(rows) >= len(PARAMS)
    normalized_rows: list[dict[str, str]] = [
        {k.strip().lower(): (v or "").strip() for k, v in row.items() if k is not None}
        for row in rows
    ]

    name_keys = ("name", "param_name", "parameter")
    first_col = reader.fieldnames[0].strip().lower()
    name_col = next((k for k in name_keys if k in normalized_rows[0]), first_col)
    by_name = {r[name_col]: r for r in normalized_rows if r.get(name_col)}

    for spec in PARAMS:
        assert spec.name in by_name, f"Parameter {spec.name} missing from sources.csv"
        entry = by_name[spec.name]
        assert entry.get("source", "") != "", f"Empty source for {spec.name}"
        assert entry.get("status", "") != "", f"Empty status for {spec.name}"


def test_build_all_png_charts_for_every_preset(built_out: tuple[Path, dict[str, object]]) -> None:
    """Verify tornado_<PRESET>.png and break_even_<PRESET>.png exist with valid PNG headers."""
    out_dir, _ = built_out
    assert len(PRESETS) == 5

    for preset_id in PRESETS:
        for prefix in ("tornado", "break_even"):
            png_path = out_dir / f"{prefix}_{preset_id}.png"
            assert png_path.is_file(), f"Missing chart {png_path.name}"
            raw = png_path.read_bytes()
            assert len(raw) > 1024, f"Chart {png_path.name} is unexpectedly small"
            assert raw[:8] == PNG_MAGIC, f"Invalid PNG signature in {png_path.name}"


def test_build_all_pptx_and_docx_packages(built_out: tuple[Path, dict[str, object]]) -> None:
    """Verify slides_summary.pptx and handover_summary.docx are valid OpenXML archives."""
    out_dir, _ = built_out

    pptx_path = out_dir / "slides_summary.pptx"
    assert pptx_path.is_file()
    assert pptx_path.stat().st_size > 2048
    assert zipfile.is_zipfile(pptx_path)
    with zipfile.ZipFile(pptx_path, "r") as zf:
        slide_files = [n for n in zf.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
        assert len(slide_files) >= 1
        slides_xml = "\n".join(zf.read(n).decode("utf-8", errors="ignore") for n in slide_files)
        assert "student project" in slides_xml.lower()

    docx_path = out_dir / "handover_summary.docx"
    assert docx_path.is_file()
    assert docx_path.stat().st_size > 2048
    assert zipfile.is_zipfile(docx_path)
    with zipfile.ZipFile(docx_path, "r") as zf:
        assert "word/document.xml" in zf.namelist()
        doc_xml = zf.read("word/document.xml").decode("utf-8", errors="ignore")
        assert "student project" in doc_xml.lower()


def test_one_page_pdf_and_run_csv_exports() -> None:
    """Verify build_one_page_pdf_bytes and build_run_csv_string against base and negative runs.

    Hand-worked base numbers checked in CSV export:
    - Preset us_icu_cost_a_task2 net per patient = +$46.56 (exact +$46.56352).
    - Break-even test price = $294.86352 / 5 = $58.97 (exact $58.972704).
    """
    inputs, settings, meta = load_preset("us_icu_cost_a_task2")
    preset_label = PRESETS["us_icu_cost_a_task2"].label
    result = run_model(inputs, settings)
    be_summary = compute_break_even_summary(inputs, settings)
    tornado_rows = compute_tornado(inputs, settings)

    pdf_bytes = build_one_page_pdf_bytes(
        preset_label,
        inputs,
        settings,
        result,
        be_summary,
        tornado_rows,
    )
    assert isinstance(pdf_bytes, bytes)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1024
    assert b"%%EOF" in pdf_bytes[-256:]

    # Also verify PDF export succeeds on a net-cost scenario (Cost Table B: -$68.46).
    in_b, cfg_b, _ = load_preset("us_icu_cost_b_slide3")
    res_b = run_model(in_b, cfg_b)
    pdf_b = build_one_page_pdf_bytes(
        PRESETS["us_icu_cost_b_slide3"].label,
        in_b,
        cfg_b,
        res_b,
        compute_break_even_summary(in_b, cfg_b),
        compute_tornado(in_b, cfg_b),
    )
    assert pdf_b.startswith(b"%PDF-")

    csv_text = build_run_csv_string(
        preset_label,
        inputs,
        settings,
        meta,
        result,
        be_summary,
    )
    assert isinstance(csv_text, str)
    assert DISCLAIMER in csv_text
    assert "46.56" in csv_text
    assert "cost_pct_test" in csv_text

    parsed_rows = [row for row in csv.reader(io.StringIO(csv_text)) if any(cell.strip() for cell in row)]
    assert len(parsed_rows) >= 20

    # Verify Germany G-DRG missing-input summary formats EUR units cleanly without USD labels.
    de_in, de_cfg, de_meta = load_preset("de_icu_drg_tab1")
    de_empty_res = run_model(de_in, de_cfg)
    miss_txt = "\n".join(missing_summary_lines(de_empty_res))
    assert "EUR/day" in miss_txt
    assert "EUR/test" in miss_txt
    assert "USD/" not in miss_txt

    # Verify annual CSV export blanks full_cost_diff_net when EUR bed tariffs are missing.
    de_var_in = {**de_in, "annual_eligible_patients": 200.0, "cost_abx_day": 50.0, "cost_pct_test": 25.0, "cost_cdi_case": 8000.0}
    de_var_res = run_model(de_var_in, de_cfg)
    de_csv = build_run_csv_string(
        PRESETS["de_icu_drg_tab1"].label,
        de_var_in,
        de_cfg,
        de_meta,
        de_var_res,
        compute_break_even_summary(de_var_in, de_cfg),
    )
    de_by_key = {row[1]: row[3] for row in csv.reader(io.StringIO(de_csv)) if len(row) >= 4}
    assert de_by_key["annual_full_cost_diff_net"] == ""
    assert float(de_by_key["annual_direct_cash_net_saving"]) == pytest.approx(20600.0, abs=1e-2)
