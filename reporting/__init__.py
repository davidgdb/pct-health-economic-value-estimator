"""Offline Matplotlib charts, PDF one-pager, CSV/Markdown exports, and handover decks.

Draft for a student project, not medical or financial advice.
"""

from reporting.charts_mpl import (
    build_one_page_pdf_bytes,
    save_break_even_png,
    save_tornado_png,
)
from reporting.exports import (
    build_run_csv_string,
    write_sources_csv,
    write_validation_md,
)
from reporting.slides_deck import (
    write_handover_docx,
    write_slides_pptx,
)

__all__ = [
    "build_one_page_pdf_bytes",
    "build_run_csv_string",
    "save_break_even_png",
    "save_tornado_png",
    "write_handover_docx",
    "write_slides_pptx",
    "write_sources_csv",
    "write_validation_md",
]
