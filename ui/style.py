"""Shared page style: one small CSS block for spacing, cards and small print.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import streamlit as st

_CSS = """
<style>
.block-container { padding-top: 2.2rem; max-width: 1180px; }
h1, h2, h3 { letter-spacing: -0.01em; }
h2 { margin-top: 1.6rem; }
[data-testid="stMetric"] {
  background: #f6faf9; border: 1px solid #dbe7e5; border-radius: 12px;
  padding: 0.8rem 1rem;
}
[data-testid="stMetricLabel"] p { font-size: 0.82rem; color: #43605c; }
[data-testid="stMetricLabel"], [data-testid="stMetricLabel"] *,
[data-testid="stMetricDelta"], [data-testid="stMetricDelta"] * {
  white-space: normal !important; overflow: visible !important; text-overflow: clip !important;
}
[data-testid="stMetricValue"] { font-size: 1.6rem; }
[data-testid="stMetricValue"], [data-testid="stMetricValue"] * {
  white-space: normal !important; overflow: visible !important; text-overflow: clip !important;
}
[data-testid="stCaptionContainer"] { color: #546461; }
.pct-hero {
  border-radius: 14px; padding: 1.1rem 1.4rem; margin: 0.4rem 0 1rem 0;
  border: 1px solid #b8dcd6; background: #e9f6f3;
}
.pct-hero.neg { border-color: #efc4c4; background: #fdf0f0; }
.pct-hero .big { font-size: 2.3rem; font-weight: 700; line-height: 1.15; }
.pct-hero .txt { font-size: 1.02rem; margin-top: 0.25rem; color: #1f3a36; }
.pct-help { font-size: 0.88rem; color: #43605c; margin: 0.2rem 0 0.4rem 0; line-height: 1.45; }
.pct-lede { font-size: 1.05rem; color: #2b3f3c; margin-bottom: 0.6rem; }
</style>
"""


def inject_style() -> None:
    """Add the shared CSS once per run."""
    st.markdown(_CSS, unsafe_allow_html=True)
