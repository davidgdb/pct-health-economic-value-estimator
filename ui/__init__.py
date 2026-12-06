"""Modular Streamlit UI views, widgets, and Plotly chart builders.

Draft for a student project, not medical or financial advice.
"""

from ui.views_analysis import render_analysis_page
from ui.views_audit import (
    render_assumptions_page,
    render_sources_page,
    render_validation_page,
)
from ui.views_calc import render_calculator_page
from ui.views_compare import render_compare_page
from ui.views_source_finder import render_source_finder_page

__all__ = [
    "render_analysis_page",
    "render_assumptions_page",
    "render_calculator_page",
    "render_compare_page",
    "render_source_finder_page",
    "render_sources_page",
    "render_validation_page",
]
