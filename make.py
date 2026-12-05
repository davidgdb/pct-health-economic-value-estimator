"""Build all static deliverables into out/ and verify every file exists."""

from __future__ import annotations

import csv
from dataclasses import asdict
import json
from pathlib import Path
import sys

from engine.model import ModelConfig, run_model
from engine.params import DISCLAIMER_TEXT, export_sources_rows
from engine.presets import CLINICAL_STUDIES, PRESETS, STAY_MODES, build_preset_inputs
from engine.probabilistic import run_probabilistic_sensitivity
from engine.sensitivity import (
    break_even_adherence,
    break_even_test_price,
    compute_adherence_curve,
    compute_tornado,
)
from engine.validation import run_all_validations
from reports.charts import save_break_even_png, save_tornado_png
from reports.docx_report import write_executive_docx
from reports.pdf_report import write_executive_pdf
from reports.slides_deck import write_presentation_pptx

ROOT_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT_DIR / "out"


def _write_sources_csv(path: Path) -> Path:
    rows = export_sources_rows()
    rows.append(
        {
            "name": "disclaimer",
            "label": "Notice",
            "unit": "text",
            "default": "",
            "low": "",
            "high": "",
            "mode": "all",
            "group": "notice",
            "source": DISCLAIMER_TEXT,
            "status": "required_notice",
        }
    )
    fieldnames = ["name", "label", "unit", "default", "low", "high", "mode", "group", "source", "status"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _write_validation_md(path: Path) -> Path:
    validations = run_all_validations()
    lines = [
        "# Published Study Validation Report",
        "",
        DISCLAIMER_TEXT,
        "",
        "This report compares the pure-Python calculation engine against published benchmark studies using only verified inputs from the team files.",
        "",
    ]
    for item in validations:
        lines.extend(
            [
                f"## {item.study_name}",
                f"- Source: `{item.source}`",
                f"- Engine stay saving per patient: `${item.engine_stay_saving:,.2f}`"
                + (
                    f" vs published `${item.published_stay_saving:,.2f}` "
                    f"(gap `${item.stay_gap_abs:,.2f}`, {item.stay_gap_pct:.2f}%)"
                    if item.published_stay_saving is not None and item.stay_gap_abs is not None and item.stay_gap_pct is not None
                    else ""
                ),
                f"- Engine antibiotic saving per patient: `${item.engine_abx_saving:,.2f}`",
                f"- Engine PCT test cost per patient: `${item.engine_pct_test_cost:,.2f}`",
                f"- Engine total net saving per patient: `${item.engine_total_saving:,.2f}` vs published `${item.published_total_saving:,.2f}` "
                f"(gap `${item.total_gap_abs:,.2f}`, {item.total_gap_pct:.2f}%)",
                f"- Note: {item.notes}",
                "- Exact missing inputs explaining the gap:",
            ]
        )
        for missing in item.missing_inputs:
            lines.append(f"  - {missing}")
        lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def build_all(out_dir: Path | None = None) -> list[Path]:
    """Run every preset, write all deliverables, and verify non-empty outputs."""
    target_dir = out_dir or OUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    expected_files: list[Path] = []
    expected_files.append(_write_sources_csv(target_dir / "sources.csv"))
    expected_files.append(_write_validation_md(target_dir / "validation.md"))

    preset_outputs: dict[str, object] = {}
    for preset_id, preset in PRESETS.items():
        inputs, sources = build_preset_inputs(preset_id)
        study = CLINICAL_STUDIES[preset.default_study_id]
        stay = STAY_MODES[preset.default_stay_mode]
        cfg = ModelConfig(
            currency=preset.currency,
            include_cdi=True,
            prevent_cdi_stay_double_count=True,
            apply_cpi_2025=False,
            allow_cpi_2025=preset.allow_cpi_2025,
            lock_adherence_scaling=(study.adherence_ref is None),
        )
        res = run_model(inputs, cfg)
        be_adh = break_even_adherence(inputs, cfg)
        be_price = break_even_test_price(inputs, cfg, direct_cash_only=False)
        be_price_cash = break_even_test_price(inputs, cfg, direct_cash_only=True)
        tornado = compute_tornado(inputs, cfg, sources=sources)
        curve = compute_adherence_curve(inputs, cfg)
        prob = run_probabilistic_sensitivity(inputs, cfg, n_runs=500, seed=42)

        tornado_path = save_tornado_png(
            bars=tornado,
            base_net=res.department.total_net_cost_difference,
            currency=preset.currency,
            title=f"One-Way Sensitivity: {preset.label}",
            output_path=target_dir / f"tornado_{preset_id}.png",
        )
        be_path = save_break_even_png(
            curve=curve,
            be_result=be_adh,
            current_adherence=inputs.get("adherence_hospital") if res.adherence_scaling_active else None,
            currency=preset.currency,
            title=f"Break-Even Adherence: {preset.label}",
            output_path=target_dir / f"break_even_{preset_id}.png",
        )
        expected_files.extend([tornado_path, be_path])

        if preset_id == "us_icu_cost_a":
            pdf_path = write_executive_pdf(
                preset=preset,
                study_label=study.label,
                stay_label=stay.label,
                result=res,
                be_result=be_adh,
                be_test_price=be_price,
                output_path=target_dir / "executive_summary.pdf",
            )
            expected_files.append(pdf_path)

        preset_outputs[preset_id] = {
            "preset": asdict(preset),
            "study_id": study.study_id,
            "stay_mode_id": stay.stay_mode_id,
            "result": asdict(res),
            "break_even_adherence": asdict(be_adh),
            "break_even_test_price_total": be_price,
            "break_even_test_price_cash": be_price_cash,
            "probabilistic_500_seed42": {
                "cost_ready": prob.cost_ready,
                "net_mean": prob.net_mean,
                "net_p05": prob.net_p05,
                "net_p95": prob.net_p95,
                "prob_cost_saving": prob.prob_cost_saving,
                "prob_cash_saving": prob.prob_cash_saving,
            },
            "top_tornado": [asdict(b) for b in tornado[:8]],
        }

    results_payload = {
        "disclaimer": DISCLAIMER_TEXT,
        "presets": preset_outputs,
        "validations": [asdict(v) for v in run_all_validations()],
    }
    results_path = target_dir / "results.json"
    results_path.write_text(json.dumps(results_payload, indent=2), encoding="utf-8")
    expected_files.append(results_path)

    pptx_path = write_presentation_pptx(
        output_path=target_dir / "pct_presentation.pptx",
        tornado_png=target_dir / "tornado_us_icu_cost_a.png",
        break_even_png=target_dir / "break_even_us_icu_cost_a.png",
    )
    docx_path = write_executive_docx(output_path=target_dir / "executive_brief.docx")
    expected_files.extend([pptx_path, docx_path])

    missing = [p for p in expected_files if not p.exists() or p.stat().st_size == 0]
    if missing:
        raise RuntimeError(f"Missing or empty deliverables: {[str(p) for p in missing]}")
    return expected_files


def main() -> int:
    try:
        files = build_all()
        print(f"Built {len(files)} deliverables in {OUT_DIR}")
        return 0
    except Exception as exc:  # pragma: no cover
        print(f"make.py failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
