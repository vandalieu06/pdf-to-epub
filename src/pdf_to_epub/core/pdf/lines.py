"""Read the PDF text as lines of words (geometry only, no pdf2docx).

`geometry` needs to know where each PDF line ends and how wide its first word is.
`page.get_text("words")` already gives every word box per (block, line); here we
group them into `PdfLine` objects, drop margin bands and keep the order.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pymupdf

DEFAULT_MARGIN = 0.08


@dataclass(frozen=True, slots=True)
class PdfWord:
    text: str
    x0: float
    x1: float


@dataclass(frozen=True, slots=True)
class PdfLine:
    page: int
    text: str
    x0: float
    x1: float
    y0: float
    y1: float
    words: tuple[PdfWord, ...]


def _in_margin(center_y: float, height: float, margin: float) -> bool:
    return center_y <= height * margin or center_y >= height * (1.0 - margin)


def extract_lines(
    pdf_path: str | Path,
    *,
    header_margin: float = DEFAULT_MARGIN,
    footer_margin: float = DEFAULT_MARGIN,
) -> dict[int, list[PdfLine]]:
    """Return body lines per page; pages without text lines are omitted."""
    pages: dict[int, list[PdfLine]] = {}
    with pymupdf.open(pdf_path) as document:
        for index, page in enumerate(document):
            number = index + 1
            height = page.rect.height
            grouped: dict[tuple[int, int], list[tuple[float, float, float, float, str]]] = {}
            for word in page.get_text("words"):
                x0, y0, x1, y1, text, block_no, line_no, _word_no = word
                if not str(text).strip():
                    continue
                center_y = (float(y0) + float(y1)) / 2.0
                if _in_margin(center_y, height, header_margin) or _in_margin(
                    center_y, height, footer_margin
                ):
                    continue
                grouped.setdefault((int(block_no), int(line_no)), []).append(
                    (float(x0), float(y0), float(x1), float(y1), str(text))
                )
            lines: list[PdfLine] = []
            for words in grouped.values():
                words.sort(key=lambda item: item[0])
                line_words = tuple(
                    PdfWord(text=text, x0=x0, x1=x1)
                    for x0, _y0, x1, _y1, text in words
                )
                lines.append(
                    PdfLine(
                        page=number,
                        text=" ".join(word.text for word in line_words),
                        x0=min(word.x0 for word in line_words),
                        x1=max(word.x1 for word in line_words),
                        y0=min(item[1] for item in words),
                        y1=max(item[3] for item in words),
                        words=line_words,
                    )
                )
            if lines:
                lines.sort(key=lambda line: (line.y0, line.x0))
                pages[number] = lines
    return pages
