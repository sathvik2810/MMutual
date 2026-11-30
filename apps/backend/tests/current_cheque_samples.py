"""Helpers for the user-supplied filled cheque scans currently in data/."""
from __future__ import annotations

from pathlib import Path

import pymupdf


DATASET_PATH = Path(__file__).resolve().parents[3] / "data" / "filled_cheques.pdf"


def current_filled_cheque_image() -> bytes:
    """Render the middle page of the current source dataset as a PNG.

    The selection is positional and derived from the PDF page count. No
    cheque identifier, value, filename, or pixel coordinate is assumed.
    """
    if not DATASET_PATH.exists():
        raise FileNotFoundError(f"Current filled-cheque dataset is unavailable: {DATASET_PATH}")
    with pymupdf.open(DATASET_PATH) as document:
        if len(document) == 0:
            raise ValueError("Current filled-cheque dataset has no pages")
        page = document.load_page(len(document) // 2)
        return page.get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), alpha=False).tobytes("png")
