"""Download button helpers (CSV, PDF, PPTX, DOCX) for the Streamlit app."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

import pandas as pd
import streamlit as st

from engine.model import ModelConfig, ModelResult, run_model
from engine.params import DISCLAIMER_TEXT, PARAMETER_SPECS
from engine.presets import PRESETS, PresetSpec
from engine.sensitivity import (
    BreakEvenAdherenceResult,
    break_even_adherence,
    break_even_test_price,
)
from reports.docx_report import build_executive_docx_bytes
from reports.pdf_report import build_executive_pdf_bytes
from reports.slides_deck import build_presentation_bytes
from ui.i18n import tr

_OUT_DIR = Path(__file__).resolve().parent.parent / "out"


@st.cache_data(show_spinner=False)
def _cached_pdf_bytes(
    preset_id: str,
    study_label: str,
    stay_label: str,
    input_items: tuple[tuple[str, float | None], ...],
    cfg_items: tuple[tuple[str, object], ...],
    lang: str = "en",
) -> bytes:
    preset = PRESETS[preset_id]
    inputs = dict(input_items)
    cfg = ModelConfig(**dict(cfg_items))  # type: ignore[arg-type]
    res = run_model(inputs, cfg)
    be_adh = break_even_adherence(inputs, cfg)
    be_price = break_even_test_price(inputs, cfg, direct_cash_only=False)
    return build_executive_pdf_bytes(
        preset=preset,
        study_label=study_label,
        stay_label=stay_label,
        result=res,
        be_result=be_adh,
        be_test_price=be_price,
        lang=lang,
    )


@st.cache_data(show_spinner=False)
def _cached_pptx_bytes(
    tornado_path_str: str | None,
    be_path_str: str | None,
    chart_preset_label: str = "US ICU Cost Table A",
    tornado_mtime: float = 0.0,
    be_mtime: float = 0.0,
) -> bytes:
    _ = (tornado_mtime, be_mtime)
    t_path = Path(tornado_path_str) if tornado_path_str else None
    b_path = Path(be_path_str) if be_path_str else None
    return build_presentation_bytes(
        tornado_png=t_path,
        break_even_png=b_path,
        chart_preset_label=chart_preset_label,
    )


@st.cache_data(show_spinner=False)
def _cached_docx_bytes() -> bytes:
    return build_executive_docx_bytes()


def _export_unit(spec_unit: str, spec_group: str, currency: str, allow_cpi_2025: bool) -> str:
    if spec_group != "unit_costs":
        return spec_unit
    unit_str = spec_unit.replace("USD", currency)
    if currency != "USD":
        return unit_str.replace(" (2017 base)", "")
    if not allow_cpi_2025:
        return unit_str.replace("2017 base", "2019 base")
    return unit_str


def build_export_csv(
    inputs: dict[str, float | None],
    sources: dict[str, tuple[str, str]],
    result: ModelResult,
    be_adh: BreakEvenAdherenceResult,
    be_price: float | None,
    allow_cpi_2025: bool = True,
) -> bytes:
    """Serialize all inputs (with sources/status) and model outputs to CSV bytes."""
    rows: list[dict[str, object]] = []
    for spec in PARAMETER_SPECS:
        src, status = sources.get(spec.name, (spec.source, spec.status))
        rows.append(
            {
                "section": "input",
                "name": spec.name,
                "label": spec.label,
                "value": inputs.get(spec.name),
                "unit": _export_unit(spec.unit, spec.group, result.currency, allow_cpi_2025),
                "source": src,
                "status": status,
            }
        )
    dept = result.department
    out_cur = (
        f"{result.currency} (2025 CPI-adj.)"
        if result.cpi_multiplier > 1.0 and result.currency == "USD"
        else result.currency
    )
    outputs = [
        ("disclaimer", "Notice", DISCLAIMER_TEXT, "text"),
        ("cpi_multiplier", "CPI multiplier applied (1.0 = base year)", result.cpi_multiplier, "multiplier"),
        ("direct_cash_net_saving", "Direct cash net saving per patient", dept.direct_cash_net_saving, out_cur),
        ("bed_day_accounting_value", "Bed-day accounting value per patient", dept.bed_day_accounting_value, out_cur),
        ("total_net_cost_difference", "Total net cost difference per patient", dept.total_net_cost_difference, out_cur),
        ("delta_abx_days", "Antibiotic days avoided per patient", result.delta_abx_days, "days/patient"),
        ("break_even_adherence", "Break-even adherence", be_adh.adherence, "proportion"),
        ("break_even_adherence_status", "Break-even adherence status", be_adh.status, "status"),
        ("break_even_test_price", "Break-even PCT test price", be_price, out_cur),
    ]
    if result.annual is not None:
        ann = result.annual
        outputs.extend(
            [
                ("annual_direct_cash_net_saving", "Annual direct cash net saving", ann.direct_cash_net_saving, out_cur),
                ("annual_bed_day_accounting_value", "Annual bed-day accounting value", ann.bed_day_accounting_value, out_cur),
                ("annual_total_net_cost_difference", "Annual total net cost difference", ann.total_net_cost_difference, out_cur),
                ("annual_abx_days_avoided", "Annual antibiotic days avoided", ann.abx_days_avoided, "days/year"),
                ("annual_total_bed_days_freed", "Annual bed-days freed", ann.total_bed_days_freed, "days/year"),
            ]
        )
    for name, label, val, unit in outputs:
        rows.append(
            {
                "section": "output",
                "name": name,
                "label": label,
                "value": val,
                "unit": unit,
                "source": "Computed by pure-Python engine",
                "status": "computed",
            }
        )
    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8")


def render_download_buttons(
    preset: PresetSpec,
    study_label: str,
    stay_label: str,
    inputs: dict[str, float | None],
    sources: dict[str, tuple[str, str]],
    result: ModelResult,
    be_adh: BreakEvenAdherenceResult,
    be_price: float | None,
    cfg: ModelConfig | None = None,
    lang: str = "en",
) -> None:
    """Render CSV, one-page PDF, PowerPoint deck, and Word brief download buttons."""
    st.subheader(tr(lang, "export_header"))
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        csv_bytes = build_export_csv(
            inputs, sources, result, be_adh, be_price, allow_cpi_2025=preset.allow_cpi_2025
        )
        st.download_button(
            tr(lang, "dl_csv"),
            data=csv_bytes,
            file_name=f"pct_estimate_{preset.preset_id}.csv",
            mime="text/csv",
            key="dl_csv",
        )
    with c2:
        if cfg is not None:
            pdf_bytes = _cached_pdf_bytes(
                preset.preset_id,
                study_label,
                stay_label,
                tuple(sorted(inputs.items())),
                tuple(sorted(asdict(cfg).items())),
                lang=lang,
            )
        else:
            pdf_bytes = build_executive_pdf_bytes(
                preset=preset,
                study_label=study_label,
                stay_label=stay_label,
                result=result,
                be_result=be_adh,
                be_test_price=be_price,
                lang=lang,
            )
        st.download_button(
            tr(lang, "dl_pdf"),
            data=pdf_bytes,
            file_name=f"pct_summary_{preset.preset_id}.pdf",
            mime="application/pdf",
            key="dl_pdf",
        )
    with c3:
        tornado_png = _OUT_DIR / f"tornado_{preset.preset_id}.png"
        be_png = _OUT_DIR / f"break_even_{preset.preset_id}.png"
        t_exists = tornado_png.exists()
        b_exists = be_png.exists()
        has_preset_charts = t_exists or b_exists
        pptx_bytes = _cached_pptx_bytes(
            str(tornado_png) if t_exists else None,
            str(be_png) if b_exists else None,
            chart_preset_label=preset.label if has_preset_charts else "US ICU Cost Table A",
            tornado_mtime=tornado_png.stat().st_mtime if t_exists else 0.0,
            be_mtime=be_png.stat().st_mtime if b_exists else 0.0,
        )
        st.download_button(
            tr(lang, "dl_pptx"),
            data=pptx_bytes,
            file_name="pct_presentation.pptx",
            mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            key="dl_pptx",
        )
    with c4:
        docx_bytes = _cached_docx_bytes()
        st.download_button(
            tr(lang, "dl_docx"),
            data=docx_bytes,
            file_name="pct_executive_brief.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            key="dl_docx",
        )
    extra_note = ""
    if not has_preset_charts:
        extra_note = (
            " Hinweis: Fuer Folie-6-Grafiken zuerst python make.py ausfuehren."
            if lang == "de"
            else " Note: Run python make.py first to embed Slide 6 PNG charts in the PPTX."
        )
    st.caption(
        (
            "CSV und PDF spiegeln Ihre aktuellen Eingaben wider; PPTX und DOCX enthalten die Projektuebersicht ueber alle Presets."
            if lang == "de"
            else "CSV and PDF reflect your live inputs; PPTX and DOCX export the full-project preset summary."
        )
        + extra_note
    )
