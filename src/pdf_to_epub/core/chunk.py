"""Plan independent PDF slices at chapter starts (spec 0.3.0/17).

Long books are split into separate EPUBs of at most `max_chapters` chapters (100 by
default). A book whose chapter budget fits in `max_chapters + SPLIT_MARGIN` stays in
one EPUB (spec 26). A chunk always starts at a chapter start and ends on the page
before the next chunk, so no chapter crosses two parts. Chapters sharing a page are
kept in the same chunk.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from .epub.split import chapter_number
from .models import PdfChapterStart
from .pdf.chapters import read_pdf_chapters

# Extra chapters tolerated before splitting (spec 26): up to 130 chapters stay in a
# single EPUB, while every part still holds at most `max_chapters` chapters.
SPLIT_MARGIN = 30


@dataclass(frozen=True, slots=True)
class ChunkRange:
    """One output part: a contiguous page range and its chapter ordinals."""

    index: int
    first_page: int
    last_page: int
    first_chapter: int
    last_chapter: int
    chapter_count: int


def _page_count(pdf_path: str | Path) -> int:
    with pymupdf.open(str(pdf_path)) as document:
        return document.page_count


def _single(page_count: int) -> ChunkRange:
    return ChunkRange(
        index=1,
        first_page=1 if page_count > 0 else 0,
        last_page=page_count,
        first_chapter=0,
        last_chapter=0,
        chapter_count=0,
    )


def _groups(pages: list[int]) -> list[list[int]]:
    """Group consecutive chapter indexes that share a start page."""
    groups: list[list[int]] = []
    for index, page in enumerate(pages):
        if groups and pages[groups[-1][0]] == page:
            groups[-1].append(index)
        else:
            groups.append([index])
    return groups


def plan_chunks(
    pdf_path: str | Path,
    *,
    max_chapters: int = 100,
    max_pages: int = 0,
    chapters: Sequence[PdfChapterStart] | None = None,
) -> list[ChunkRange]:
    """Return the output parts for `pdf_path`, cutting only at chapter starts.

    `max_chapters <= 0` disables splitting. A book whose chapter budget is within
    `max_chapters + SPLIT_MARGIN` yields a single range covering the whole PDF
    (front matter included). Chapters that start on the same page are never
    separated. When `chapters` is provided, it is used instead of reading the PDF
    outline again.
    """
    page_count = _page_count(pdf_path)
    source_chapters = (
        chapters if chapters is not None else read_pdf_chapters(pdf_path)
    )
    chapters = sorted(source_chapters, key=lambda chapter: chapter.page)
    if not chapters:
        return [_single(page_count)]
    if max_chapters <= 0:
        return [
            ChunkRange(
                index=1,
                first_page=1,
                last_page=page_count,
                first_chapter=1,
                last_chapter=len(chapters),
                chapter_count=len(chapters),
            )
        ]

    numbered = [chapter_number(chapter.title) is not None for chapter in chapters]
    # Divine mixes one front-matter start (Sinopsis) with 400 numbered chapters:
    # only numbered entries count towards the 100-chapter budget. Myst-like books
    # with many unnumbered titles budget every entry.
    numbered_weight = (
        sum(numbered) / len(chapters) >= 0.9
    )
    budget = [
        1 if (not numbered_weight or is_numbered) else 0
        for is_numbered in numbered
    ]
    if sum(budget) <= max_chapters + SPLIT_MARGIN and (
        max_pages <= 0 or page_count <= max_pages
    ):
        return [
            ChunkRange(
                index=1,
                first_page=1,
                last_page=page_count,
                first_chapter=1,
                last_chapter=len(chapters),
                chapter_count=len(chapters),
            )
        ]

    pages = [chapter.page for chapter in chapters]
    groups = _groups(pages)
    chunks: list[ChunkRange] = []
    start_group = 0
    while start_group < len(groups):
        count = 0
        end_group = start_group
        while end_group < len(groups):
            group = groups[end_group]
            group_budget = sum(budget[index] for index in group)
            if (
                end_group > start_group
                and count + group_budget > max_chapters
            ):
                break
            first_page = 1 if not chunks else pages[groups[start_group][0]]
            next_group = end_group + 1
            last_page = (
                pages[groups[next_group][0]] - 1
                if next_group < len(groups)
                else page_count
            )
            if (
                end_group > start_group
                and max_pages > 0
                and last_page - first_page + 1 > max_pages
            ):
                break
            count += group_budget
            end_group += 1
        first_entry = groups[start_group][0]
        last_entry = groups[end_group - 1][-1]
        first_page = 1 if not chunks else pages[first_entry]
        next_group = end_group
        last_page = (
            pages[groups[next_group][0]] - 1
            if next_group < len(groups)
            else page_count
        )
        chunks.append(
            ChunkRange(
                index=len(chunks) + 1,
                first_page=first_page,
                last_page=last_page,
                first_chapter=first_entry + 1,
                last_chapter=last_entry + 1,
                chapter_count=last_entry - first_entry + 1,
            )
        )
        start_group = end_group
    return chunks or [_single(page_count)]


def slice_pdf(
    pdf_path: str | Path, chunk: ChunkRange, workdir: str | Path
) -> Path:
    """Write the pages of `chunk` to `workdir/<name>.partNN.pdf` (metadata kept)."""
    directory = Path(workdir)
    directory.mkdir(parents=True, exist_ok=True)
    source = Path(pdf_path)
    target = directory / f"{source.stem}.part{chunk.index:02d}.pdf"
    with pymupdf.open(str(source)) as document:
        pages = list(range(chunk.first_page - 1, chunk.last_page))
        document.select(pages)
        document.save(str(target))
    return target
