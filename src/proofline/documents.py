"""PDF text, with an honest answer about reading order.

A wrong reading order turns two true columns into false sentences, so an unresolved page is shown to the person and
never used as evidence until they confirm it.

A PDF from a stranger is closer to a program than to a text: 1 KB can unpack to gigabytes, and one page of scattered
words can keep the layout step busy for minutes. So each file is read in a process of its own, which is stopped when it
takes too long and refuses to unpack too much.
"""
from __future__ import annotations

import json
import subprocess
import sys
import zlib
from dataclasses import asdict, dataclass, field
from io import BytesIO
from types import SimpleNamespace
from typing import Any

SECONDS, PAGES, UNPACKED, MEMORY = 20, 40, 20 * 2**20, 2**30


class Unreadable(ValueError):
    """The file cannot be used. The message says why, for the person who sent it."""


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
    try:
        done = subprocess.run([sys.executable, "-P", "-m", "proofline.documents"], input=data, capture_output=True, timeout=SECONDS)
    except subprocess.TimeoutExpired as late:
        raise Unreadable(f"Reading this PDF took longer than {SECONDS} seconds. Paste its text instead.") from late
    try:
        found = json.loads(done.stdout)
    except ValueError as broken:     # the process ended without an answer
        raise Unreadable("This PDF could not be read. Paste its text instead.") from broken
    if "refused" in found:
        raise Unreadable(found["refused"])
    return Extraction([PageText(**p) for p in found["pages"]], found["needs_confirmation"], found["text"])


# --- inside the separate process ------------------------------------------------------------------------------------

def _extract(data: bytes) -> Extraction:
    from pdfminer.high_level import extract_pages
    from pdfminer.layout import LAParams, LTTextContainer
    pages = []
    for number, page in enumerate(extract_pages(BytesIO(data), maxpages=PAGES + 1, laparams=LAParams(boxes_flow=None)), 1):
        if number > PAGES:
            raise Unreadable(f"This PDF has more than {PAGES} pages. Send only the pages that matter.")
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
    """Two blocks share a band of the page without overlapping sideways. The boxes come sorted from top to bottom."""
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if b[3] <= a[1]:
                break           # everything from here on starts below this block
            shared = min(a[3], b[3]) - max(a[1], b[1])
            apart = a[2] <= b[0] or b[2] <= a[0]
            if apart and shared > 0.5 * min(a[3] - a[1], b[3] - b[1]):
                return (a[4], b[4]) if a[0] < b[0] else (b[4], a[4])
    return None


def _unpack(data: bytes) -> bytes:
    """What `zlib.decompress` does, up to a limit. What can be read of a damaged stream is kept."""
    stream, out = zlib.decompressobj(), b""
    for at in range(0, len(data), 4096):
        try:
            out += stream.decompress(data[at:at + 4096], UNPACKED + 1 - len(out))
        except zlib.error:
            break
        if len(out) > UNPACKED:
            raise Unreadable("This PDF unpacks to far more than a document holds. Paste its text instead.")
    return out


def _old_filter(data: bytes) -> bytes:
    raise Unreadable("This PDF uses a compression from the 1990s that is not supported. Paste its text instead.")


def _limit_this_process() -> None:
    from pdfminer import pdftypes
    pdftypes.zlib = SimpleNamespace(decompress=_unpack, error=zlib.error)
    pdftypes.lzwdecode = pdftypes.rldecode = _old_filter       # both can blow up as well, and no word processor writes them
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    except (ImportError, ValueError, OSError):                 # Windows and macOS have no such limit
        pass


def main() -> None:
    _limit_this_process()
    try:
        answer = _extract(sys.stdin.buffer.read()).to_dict()
    except Unreadable as reason:
        answer = {"refused": str(reason)}
    except Exception:           # malformed files raise many different parser errors
        answer = {"refused": "This PDF could not be read. Paste its text instead."}
    print(json.dumps(answer))


if __name__ == "__main__":
    main()
