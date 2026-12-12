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
    merge_epub_metrics,
    pdf_image_hashes,
)

_SUFFIX_RE = re.compile(r"(?:\s*\(\d+\)|_\d+)$")
_SEPARATORS_RE = re.compile(r"[\s_\-—–]+")
_PART_RE = re.compile(r"\.part(\d+)$", re.IGNORECASE)
_PART_SUFFIX_RE = re.compile(r"\.part\d+(?=\.|$)", re.IGNORECASE)


def normalize_stem(name: str) -> str:
    """Normalise a file name/stem for PDF <-> EPUB pairing."""
    # Remove `.partNN` before `Path.stem` so a name with dots (Divine_E...)
    # keeps its full stem; a trailing `.partNN` alone is removed too.
    raw = _PART_SUFFIX_RE.sub("", Path(name).name)
    stem = Path(raw).stem
    stem = _SUFFIX_RE.sub("", stem)
    stem = _SEPARATORS_RE.sub(" ", stem).strip()
    return stem.casefold()


def _index(
    directory: Path, suffix: str, *, exclude_parts: bool = False
) -> dict[str, Path]:
    indexed: dict[str, Path] = {}
    for path in sorted(directory.glob(f"*{suffix}")):
        if exclude_parts and _PART_RE.search(path.stem):
            continue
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


def _part_number(name: str) -> int:
    match = _PART_RE.search(Path(name).stem)
    return int(match.group(1)) if match is not None else 0


def _part_index(directory: Path) -> dict[str, list[Path]]:
    """Group `<stem>.partNN.epub` files by the stem they belong to."""
    parts: dict[str, list[Path]] = {}
    for path in sorted(directory.glob("*.epub")):
        match = _PART_RE.search(path.stem)
        if match is None:
            continue
        base = path.stem[: match.start()]
        parts.setdefault(normalize_stem(base + ".epub"), []).append(path)
    for files in parts.values():
        files.sort(key=lambda path: (_part_number(path.name), path.name))
    return parts


def measure_corpus(pdf_dir: str | Path, epub_dir: str | Path) -> CorpusReport:
    """Measure every PDF/EPUB pair, returning books, missing and extra names.

    A book can be a single `<stem>.epub` or a set of `<stem>.partNN.epub` parts
    (spec 17): the parts are measured separately and their metrics are merged. A
    plain `<stem>.epub` always wins over the parts.
    """
    pdfs = _index(Path(pdf_dir), ".pdf")
    epubs = _index(Path(epub_dir), ".epub", exclude_parts=True)
    parts = _part_index(Path(epub_dir))
    books: dict[str, BookMetrics] = {}
    missing: list[str] = []
    extra: list[str] = []
    for key in sorted(set(pdfs) | set(epubs) | set(parts)):
        pdf = pdfs.get(key)
        epub = epubs.get(key)
        grouped = parts.get(key, [])
        if pdf is None:
            if epub is not None:
                extra.append(epub.name)
            extra.extend(part.name for part in grouped)
            continue
        if grouped:
            present = pdf_image_hashes(pdf)
            metrics = merge_epub_metrics(
                [
                    measure_epub(part, present_hashes=present)
                    for part in grouped
                ]
            )
            books[key] = BookMetrics(
                pdf=pdf.name,
                epub=grouped[0].name,
                pdf_metrics=measure_pdf(pdf),
                epub_metrics=metrics,
            )
            continue
        if epub is not None:
            books[key] = BookMetrics(
                pdf=pdf.name,
                epub=epub.name,
                pdf_metrics=measure_pdf(pdf),
                epub_metrics=measure_epub(
                    epub, present_hashes=pdf_image_hashes(pdf)
                ),
            )
            continue
        missing.append(pdf.name)
    return CorpusReport(books=books, missing=sorted(missing), extra=sorted(extra))
