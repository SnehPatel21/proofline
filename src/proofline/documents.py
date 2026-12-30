"""PDF text, with an honest answer about reading order.

A wrong reading order turns two true columns into false sentences, so an unresolved page is shown to the person and
never used as evidence until they confirm it.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from io import BytesIO
from typing import Any


@dataclass
class PageText:
    number: int
    text: str
    order: str                 # "single-column", "unresolved" or "no-text"
    why: str = ""


@dataclass
class Extraction:
    pages: list[PageText]
    needs_confirmation: bool
    text: str = field(default="")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def read_pdf(data: bytes) -> Extraction:
    from pdfminer.high_level import extract_pages
    from pdfminer.layout import LTTextContainer
    pages = []
    for number, page in enumerate(extract_pages(BytesIO(data)), 1):
        boxes = [(b.x0, b.y0, b.x1, b.y1, " ".join(b.get_text().split())) for b in page if isinstance(b, LTTextContainer) and b.get_text().strip()]
        boxes.sort(key=lambda b: (-b[3], b[0]))
        text = "\n".join(b[4] for b in boxes)
        if not boxes:
            pages.append(PageText(number, "", "no-text", "No text layer. This looks like a scan, so please type or paste the content."))
        elif clash := _side_by_side(boxes):
            pages.append(PageText(number, text, "unresolved", f"Text sits side by side: {clash[0][:40]!r} next to {clash[1][:40]!r}. The reading order is a guess."))
        else:
            pages.append(PageText(number, text, "single-column"))
    return Extraction(pages, any(p.order != "single-column" for p in pages) or not pages, "\n\n".join(p.text for p in pages))


def _side_by_side(boxes: list[tuple[float, float, float, float, str]]) -> tuple[str, str] | None:
    """Two blocks share a band of the page without overlapping sideways."""
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            shared = min(a[3], b[3]) - max(a[1], b[1])
            apart = a[2] <= b[0] or b[2] <= a[0]
            if apart and shared > 0.5 * min(a[3] - a[1], b[3] - b[1]):
                return (a[4], b[4]) if a[0] < b[0] else (b[4], a[4])
    return None
