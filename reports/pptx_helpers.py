"""Reusable python-pptx formatting helpers and engine snapshot runner."""

from __future__ import annotations

from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

from engine.model import ModelConfig, ModelResult, run_model
from engine.params import DISCLAIMER_TEXT
from engine.presets import CLINICAL_STUDIES, PRESETS, build_preset_inputs
from engine.sensitivity import BreakEvenAdherenceResult, break_even_adherence, break_even_test_price

NAVY = RGBColor(15, 23, 42)
TEAL = RGBColor(15, 118, 110)
SLATE = RGBColor(71, 85, 105)
RED = RGBColor(185, 28, 28)
LIGHT_BG = RGBColor(241, 245, 249)
WHITE = RGBColor(255, 255, 255)


def fmt_money(val: float | None, currency: str, lang: str = "en") -> str:
    """Format a currency amount or missing-cost placeholder."""
    if val is None:
        return "Stueckkosten fehlen" if lang == "de" else "Missing unit costs"
    clean = 0.0 if abs(val) < 0.005 else val
    sign = "+" if clean > 0 else ""
    return f"{sign}{clean:,.2f} {currency}"


def neg_cost(val: float | None) -> float | None:
    """Negate a positive cost as an outflow while normalizing sub-cent zeros."""
    if val is None:
        return None
    return 0.0 if abs(val) < 0.005 else -val


def fmt_test_price(val: float | None, currency: str, cost_ready: bool, lang: str = "en") -> str:
    """Format break-even PCT test price, distinguishing 0-test runs from missing costs."""
    if val is None and cost_ready:
        return "Entfaellt (0 Tests)" if lang == "de" else "N/A (0 tests)"
    if val is None:
        return fmt_money(None, currency, lang=lang)
    clean = 0.0 if abs(val) < 0.005 else val
    return f"{clean:,.2f} {currency}"


def fmt_break_even(be_adh: BreakEvenAdherenceResult, lang: str = "en") -> str:
    """Format a BreakEvenAdherenceResult cleanly across all status codes."""
    de = lang == "de"
    if be_adh.status == "missing_costs":
        return "Kosten fehlen" if de else "Missing costs"
    if be_adh.status == "locked_no_a_ref":
        return "Gesperrt (ohne A_ref)" if de else "Locked (no A_ref)"
    if be_adh.status == "always_breaks_even":
        return "0.0% (Testkosten 0)" if de else "0.0% (zero test cost)"
    if be_adh.status == "impossible":
        return "Nicht erreichbar" if de else "Not achievable"
    if be_adh.status == "above_100pct" and be_adh.adherence is not None:
        return f">{100:.0f}% ({be_adh.adherence * 100:.1f}%)"
    if be_adh.adherence is not None:
        return f"{be_adh.adherence * 100:.1f}%"
    return be_adh.status


def fmt_break_even_note(be_adh: BreakEvenAdherenceResult, lang: str = "en") -> str:
    """Return a localized explanation string for a BreakEvenAdherenceResult."""
    if lang != "de":
        return be_adh.note
    if be_adh.status == "missing_costs":
        return "Fehlende Stueckkosten eingeben, um die Break-Even-Adhaerenz zu berechnen."
    if be_adh.status == "locked_no_a_ref":
        return "Studie nennt kein einzelnes A_ref; Adhaerenz-Skalierung bleibt bei 1,0x."
    if be_adh.status == "always_breaks_even":
        return "PCT-Testkosten sind 0, daher entsteht kein Nettoverlust."
    if be_adh.status == "impossible":
        return "Maximal moegliche Einsparung liegt unter den PCT-Testkosten."
    if be_adh.status == "above_100pct" and be_adh.adherence is not None:
        return f"Theoretischer Break-Even ({be_adh.adherence * 100:.1f}%) uebersteigt 100% Adhaerenz."
    if be_adh.status == "ok" and be_adh.adherence is not None:
        return f"Break-Even bei {be_adh.adherence * 100:.1f}% Adhaerenz."
    return be_adh.note


def add_header_footer(slide: object, title: str, subtitle: str, page_num: int) -> None:
    """Add consistent header, subtitle, and disclaimer footer to a slide."""
    title_box = slide.shapes.add_textbox(Inches(0.6), Inches(0.35), Inches(12.1), Inches(0.65))
    tf = title_box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = title
    p.font.size = Pt(24)
    p.font.bold = True
    p.font.color.rgb = NAVY

    if subtitle:
        sub_box = slide.shapes.add_textbox(Inches(0.6), Inches(0.95), Inches(12.1), Inches(0.4))
        stf = sub_box.text_frame
        stf.word_wrap = True
        sp = stf.paragraphs[0]
        sp.text = subtitle
        sp.font.size = Pt(13)
        sp.font.color.rgb = SLATE

    foot_box = slide.shapes.add_textbox(Inches(0.6), Inches(7.05), Inches(12.1), Inches(0.3))
    ftf = foot_box.text_frame
    fp = ftf.paragraphs[0]
    fp.text = f"{DISCLAIMER_TEXT}  |  Group 3 PCT Project  |  Slide {page_num}"
    fp.font.size = Pt(9.5)
    fp.font.color.rgb = SLATE


def add_bullets(
    slide: object,
    left: float,
    top: float,
    width: float,
    height: float,
    heading: str,
    bullets: list[str],
    heading_color: RGBColor = TEAL,
    font_size: int = 13,
) -> None:
    """Add a titled bullet box to a slide."""
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    p0 = tf.paragraphs[0]
    p0.text = heading
    p0.font.size = Pt(font_size + 2)
    p0.font.bold = True
    p0.font.color.rgb = heading_color
    p0.space_after = Pt(6)

    for item in bullets:
        p = tf.add_paragraph()
        p.text = f"- {item}"
        p.font.size = Pt(font_size)
        p.font.color.rgb = NAVY
        p.space_after = Pt(4)


def add_table(
    slide: object,
    left: float,
    top: float,
    width: float,
    height: float,
    headers: list[str],
    rows: list[list[str]],
    font_size: int = 10,
) -> None:
    """Add a formatted data table to a slide."""
    shape = slide.shapes.add_table(
        len(rows) + 1, len(headers), Inches(left), Inches(top), Inches(width), Inches(height)
    )
    table = shape.table
    for col_idx, head in enumerate(headers):
        cell = table.cell(0, col_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY
        p = cell.text_frame.paragraphs[0]
        p.text = head
        p.font.size = Pt(font_size)
        p.font.bold = True
        p.font.color.rgb = WHITE

    for row_idx, row_vals in enumerate(rows, start=1):
        bg = LIGHT_BG if row_idx % 2 == 1 else WHITE
        for col_idx, val in enumerate(row_vals):
            cell = table.cell(row_idx, col_idx)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            p = cell.text_frame.paragraphs[0]
            p.text = val
            p.font.size = Pt(font_size)
            p.font.color.rgb = NAVY


def compute_preset_snapshot(
    preset_id: str,
) -> tuple[ModelResult, BreakEvenAdherenceResult, float | None]:
    """Run the pure-Python engine for a preset using its default study and stay mode."""
    preset = PRESETS[preset_id]
    inputs, _ = build_preset_inputs(preset_id)
    study = CLINICAL_STUDIES[preset.default_study_id]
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
    return res, be_adh, be_price
