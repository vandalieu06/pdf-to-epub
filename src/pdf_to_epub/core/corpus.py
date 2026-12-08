"""Measure a directory of PDFs against a directory of EPUBs (spec 0.3.0/15).

The pairing normalises the file stem because the corpus names do not match byte
for byte (` (1)`, `_1`, spaces vs hyphens). Nothing is converted or written here:
the report is read-only and the CLI dumps it as deterministic JSON.
"""

from __future__ import annotations

import re
from pathlib import Path

from .metrics import (
    BookMetrics,
    CorpusReport,
    measure_epub,
    measure_pdf,
    pdf_image_hashes,
)

_SUFFIX_RE = re.compile(r"(?:\s*\(\d+\)|_\d+)$")
_SEPARATORS_RE = re.compile(r"[\s_\-—–]+")


def normalize_stem(name: str) -> str:
    """Normalise a file name/stem for PDF <-> EPUB pairing."""
    stem = Path(name).stem
    stem = _SUFFIX_RE.sub("", stem)
    stem = _SEPARATORS_RE.sub(" ", stem).strip()
    return stem.casefold()


def _index(directory: Path, suffix: str) -> dict[str, Path]:
    indexed: dict[str, Path] = {}
    for path in sorted(directory.glob(f"*{suffix}")):
        key = normalize_stem(path.name)
        if key in indexed:
            # Keep every file addressable: a duplicate stem becomes `stem #2`.
            index = 2
            while f"{key} #{index}" in indexed:
                index += 1
            indexed[f"{key} #{index}"] = path
        else:
            indexed[key] = path
    return indexed


def measure_corpus(pdf_dir: str | Path, epub_dir: str | Path) -> CorpusReport:
    """Measure every PDF/EPUB pair, returning books, missing and extra names."""
    pdfs = _index(Path(pdf_dir), ".pdf")
    epubs = _index(Path(epub_dir), ".epub")
    books: dict[str, BookMetrics] = {}
    missing: list[str] = []
    extra: list[str] = []
    for key in sorted(set(pdfs) | set(epubs)):
        pdf = pdfs.get(key)
        epub = epubs.get(key)
        if epub is None:
            missing.append(pdf.name if pdf is not None else key)
            continue
        if pdf is None:
            extra.append(epub.name)
            continue
        books[key] = BookMetrics(
            pdf=pdf.name,
            epub=epub.name,
            pdf_metrics=measure_pdf(pdf),
            epub_metrics=measure_epub(epub, present_hashes=pdf_image_hashes(pdf)),
        )
    return CorpusReport(books=books, missing=sorted(missing), extra=sorted(extra))
