"""Offline build runner generating JSON, Markdown, CSV, PNG, PPTX, and DOCX artifacts.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

from engine.model import run_model
from engine.params import DISCLAIMER
from engine.presets import PRESETS, load_preset
from engine.psa import run_seeded_psa
from engine.sensitivity import (
    compute_adherence_curve,
    compute_break_even_summary,
    compute_test_price_curve,
    compute_tornado,
    compute_two_way_table,
)
from engine.thresholds import compare_scenarios, compute_flip_thresholds
from engine.validation import build_mewes_validation
from reporting.charts_mpl import save_break_even_png, save_tornado_png
from reporting.exports import write_sources_csv, write_validation_md
from reporting.slides_deck import write_handover_docx, write_slides_pptx


def build_all(out_dir: Path | str = "out") -> dict[str, object]:
    """Run every preset and validation check, write all artifacts, and verify sizes."""
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    validation_report = build_mewes_validation()
    validation_dict = dataclasses.asdict(validation_report)

    presets_payload: dict[str, object] = {}
    expected_files: list[Path] = [
        out_path / "results.json",
        out_path / "validation.md",
        out_path / "sources.csv",
        out_path / "slides_summary.pptx",
        out_path / "handover_summary.docx",
    ]

    for preset_id, preset in PRESETS.items():
        inputs, settings, meta = load_preset(preset_id)
        result = run_model(inputs, settings)
        be_summary = compute_break_even_summary(inputs, settings)
        tornado_rows = compute_tornado(inputs, settings)
        adh_curve = compute_adherence_curve(inputs, settings)
        price_curve = compute_test_price_curve(inputs, settings)
        two_way = compute_two_way_table(inputs, settings)
        flip_rows = compute_flip_thresholds(inputs, settings)
        psa_res = run_seeded_psa(inputs, settings, n_draws=500, seed=42)
        psa_dict = dataclasses.asdict(psa_res)
        psa_dict.pop("draws_headline", None)

        tornado_png = out_path / f"tornado_{preset_id}.png"
        break_even_png = out_path / f"break_even_{preset_id}.png"
        save_tornado_png(tornado_png, preset.label, result, tornado_rows)
        save_break_even_png(
            break_even_png,
            preset.label,
            result,
            be_summary,
            adh_curve,
            price_curve,
        )
        expected_files.extend([tornado_png, break_even_png])

        presets_payload[preset_id] = {
            "label": preset.label,
            "source_file": preset.source_file,
            "status": preset.status,
            "inputs": dict(inputs),
            "meta": meta,
            "settings": dataclasses.asdict(settings),
            "results": dataclasses.asdict(result),
            "break_even": dataclasses.asdict(be_summary),
            "tornado_rows": [dataclasses.asdict(row) for row in tornado_rows],
            "two_way_table": dataclasses.asdict(two_way),
            "flip_thresholds": [dataclasses.asdict(row) for row in flip_rows],
            "psa_summary": psa_dict,
            "validation": {
                "can_compute": result.can_compute,
                "missing_inputs": list(result.missing_inputs),
                "validation_errors": list(result.validation_errors),
                "capped_resources": list(result.capped_resources),
                "malley_low_adherence_warning": result.malley_low_adherence_warning,
            },
        }

    comparisons_payload = {
        "us_icu_cost_a_vs_cost_b": dataclasses.asdict(
            compare_scenarios("us_icu_cost_a_task2", "off", "us_icu_cost_b_slide3", "off")
        ),
        "us_icu_stay_off_vs_conservative": dataclasses.asdict(
            compare_scenarios("us_icu_cost_a_task2", "off", "us_icu_cost_a_task2", "conservative")
        ),
        "us_icu_vs_ward_lrti_cost_a": dataclasses.asdict(
            compare_scenarios("us_icu_cost_a_task2", "off", "us_ward_lrti_cost_a_task2", "off")
        ),
    }

    payload: dict[str, object] = {
        "disclaimer": DISCLAIMER,
        "presets": presets_payload,
        "scenario_comparisons": comparisons_payload,
        "validation": validation_dict,
    }

    results_json_path = out_path / "results.json"
    results_json_path.write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )

    write_validation_md(out_path / "validation.md", validation_report)
    write_sources_csv(out_path / "sources.csv")
    write_slides_pptx(out_path / "slides_summary.pptx", validation_report)
    write_handover_docx(out_path / "handover_summary.docx", validation_report)

    bad_files = [
        str(p) for p in expected_files if (not p.exists()) or p.stat().st_size <= 0
    ]
    if bad_files:
        raise RuntimeError(f"Expected non-empty output artifacts failed verification: {bad_files}")

    return payload


def main() -> int:
    """Build all offline artifacts into out/ and exit 0."""
    default_out = Path(__file__).resolve().parent / "out"
    build_all(default_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
