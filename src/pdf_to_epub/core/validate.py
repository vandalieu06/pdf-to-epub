"""Validate chapter detection before writing the EPUB (spec 0.3.0/13).

The validator never fixes anything: it compares the chapters produced by
``split_chapters`` with the PDF outline, checks numbering/titles/bodies and turns
silent corruption (missing chapters, gaps, stubs, ignored pages) into issues.
"""

from __future__ import annotations

import html as html_lib
import math
import re
from dataclasses import dataclass, field
from typing import Literal

from .epub.split import chapter_number
from .text import normalize_text, squash_text

STUB_MAX_CHARS = 100
MIN_NUMBERED_CHAPTERS = 20
MIN_NUMBERED_RATIO = 0.8
CONTIGUOUS_GAP_ERROR = 5
COVERAGE_ERROR_RATIO = 0.03
NO_OUTLINE_PAGE_WARNING = 50

Severity = Literal["warning", "error"]

_H1_RE = re.compile(r"^\s*<h1\b.*?</h1>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")
_CHAPTER_FILE_RE = re.compile(r"^chapter_\d{4}\.xhtml$")
_ORDINAL_SUFFIX_RE = re.compile(r"\s*\(\d+\)$")
_TITLE_BOUNDARIES = ":-–—"


@dataclass(slots=True)
class ChapterIssue:
    """One validation finding for the chapter layer."""

    severity: Severity
    kind: str
    detail: str
    title: str | None = None
    number: int | None = None


@dataclass(slots=True)
class ValidationReport:
    """Outcome of the chapter validation pass."""

    issues: list[ChapterIssue] = field(default_factory=list)
    checked_chapters: int = 0
    expected: int = 0
    missing_numbers: list[int] = field(default_factory=list)
    stub_titles: list[str] = field(default_factory=list)
    ignored_pages: list[int] = field(default_factory=list)

    @property
    def errors(self) -> list[ChapterIssue]:
        return [issue for issue in self.issues if issue.severity == "error"]

    @property
    def warnings(self) -> list[ChapterIssue]:
        return [issue for issue in self.issues if issue.severity == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors


def _title(chapter: object) -> str:
    return str(getattr(chapter, "title", "") or "")


def _chapter_text(chapter: object) -> str:
    html = str(getattr(chapter, "html", "") or "")
    body = _H1_RE.sub("", html, count=1)
    return normalize_text(html_lib.unescape(_TAG_RE.sub(" ", body)))


def _has_media(chapter: object) -> bool:
    html = str(getattr(chapter, "html", "") or "").lower()
    return "<img" in html or "<table" in html


def _titles_equal(outline_title: str, chapter_title: str) -> bool:
    """Compare full titles, allowing a composed subtitle after a boundary."""
    outline_key = squash_text(outline_title)
    chapter_key = squash_text(chapter_title)
    if not outline_key or not chapter_key:
        return False
    if outline_key == chapter_key:
        return True
    outline = normalize_text(outline_title).casefold()
    chapter = normalize_text(chapter_title).casefold()
    if not chapter.startswith(outline):
        return False
    rest = chapter[len(outline) :]
    return bool(rest) and rest[0] in _TITLE_BOUNDARIES


def _title_matches(outline_title: str, chapter_title: str) -> bool:
    """Match an outline title against a chapter, allowing a composed subtitle.

    The exact title wins first (an outline entry may legitimately end in
    `(2)`); only if it fails is the disambiguation ordinal (`Parte 1 (2)`)
    removed from the chapter title before comparing.
    """
    if _titles_equal(outline_title, chapter_title):
        return True
    base_title = _ORDINAL_SUFFIX_RE.sub("", chapter_title)
    if base_title == chapter_title:
        return False
    return _titles_equal(outline_title, base_title)


def _check_outline(
    chapters: list[object], pdf_chapters: list[object], report: ValidationReport
) -> None:
    expected = len(pdf_chapters)
    report.expected = expected
    missing = [
        entry
        for entry in pdf_chapters
        if not any(_title_matches(str(entry.title), _title(c)) for c in chapters)
    ]
    threshold = max(1, math.ceil(COVERAGE_ERROR_RATIO * expected))
    severity: Severity = "error" if len(missing) >= threshold else "warning"
    for entry in missing:
        title = str(entry.title)
        number = chapter_number(title)
        report.issues.append(
            ChapterIssue(
                severity,
                "missing_chapter",
                f"outline entry not found: {title}",
                title=title,
                number=number,
            )
        )
        if number is not None:
            report.missing_numbers.append(number)
    for chapter in chapters:
        if not bool(getattr(chapter, "in_toc", True)):
            continue
        title = _title(chapter)
        if not any(_title_matches(str(entry.title), title) for entry in pdf_chapters):
            report.issues.append(
                ChapterIssue(
                    "warning",
                    "outline_mismatch",
                    f"chapter not in the PDF outline: {title}",
                    title=title,
                )
            )


def _runs(numbers: list[int]) -> list[list[int]]:
    runs: list[list[int]] = []
    for number in numbers:
        if runs and number == runs[-1][-1] + 1:
            runs[-1].append(number)
        else:
            runs.append([number])
    return runs


def _format_run(run: list[int]) -> str:
    if len(run) == 1:
        return str(run[0])
    return f"{run[0]}–{run[-1]}"


def _check_numbering(chapters: list[object], report: ValidationReport) -> None:
    if len(chapters) < MIN_NUMBERED_CHAPTERS:
        return
    numbered = [
        (chapter, chapter_number(_title(chapter))) for chapter in chapters
    ]
    values = [number for _chapter, number in numbered if number is not None]
    if not values or len(values) / len(chapters) < MIN_NUMBERED_RATIO:
        return
    seen: set[int] = set()
    previous: int | None = None
    for chapter, number in numbered:
        if number is None:
            continue
        title = _title(chapter)
        if number in seen:
            report.issues.append(
                ChapterIssue(
                    "warning",
                    "number_duplicate",
                    f"duplicate chapter number {number}",
                    title=title,
                    number=number,
                )
            )
        else:
            seen.add(number)
        if previous is not None and number < previous:
            report.issues.append(
                ChapterIssue(
                    "error",
                    "number_order",
                    f"chapter {number} appears after {previous}",
                    title=title,
                    number=number,
                )
            )
        previous = number
    low, high = min(seen), max(seen)
    missing = [number for number in range(low, high + 1) if number not in seen]
    report.missing_numbers.extend(missing)
    for run in _runs(missing):
        severity: Severity = (
            "error" if len(run) <= CONTIGUOUS_GAP_ERROR else "warning"
        )
        report.issues.append(
            ChapterIssue(
                severity,
                "number_gap",
                f"missing chapter numbers: {_format_run(run)}",
            )
        )


def _check_titles(chapters: list[object], report: ValidationReport) -> None:
    seen: set[str] = set()
    for chapter in chapters:
        title = _title(chapter)
        key = squash_text(title)
        if not key:
            continue
        if key in seen:
            report.issues.append(
                ChapterIssue(
                    "warning",
                    "duplicate_title",
                    f"duplicate chapter title: {title}",
                    title=title,
                )
            )
        else:
            seen.add(key)


def _check_bodies(chapters: list[object], report: ValidationReport) -> None:
    for chapter in chapters:
        title = _title(chapter)
        text = _chapter_text(chapter)
        if _has_media(chapter):
            continue
        if not text:
            report.issues.append(
                ChapterIssue(
                    "error",
                    "empty_chapter",
                    f"chapter has no text: {title}",
                    title=title,
                )
            )
        elif len(text) < STUB_MAX_CHARS:
            report.issues.append(
                ChapterIssue(
                    "warning",
                    "stub",
                    f"stub with {len(text)} chars",
                    title=title,
                )
            )
            report.stub_titles.append(title)


def _check_structure(chapters: list[object], report: ValidationReport) -> None:
    for chapter in chapters:
        if not bool(getattr(chapter, "in_toc", True)):
            continue
        file_name = str(getattr(chapter, "file_name", "") or "")
        if not _CHAPTER_FILE_RE.match(file_name):
            title = _title(chapter)
            report.issues.append(
                ChapterIssue(
                    "error",
                    "nav_missing_file",
                    f"TOC entry without chapter file: {title}",
                    title=title,
                )
            )


def _check_ignored_pages(
    ignored_pages: list[int], allow: bool, report: ValidationReport
) -> None:
    pages = sorted({int(page) for page in ignored_pages})
    if not pages:
        return
    report.ignored_pages = pages
    shown = ", ".join(str(page) for page in pages[:10])
    suffix = "…" if len(pages) > 10 else ""
    report.issues.append(
        ChapterIssue(
            "warning" if allow else "error",
            "ignored_pages",
            f"pdf2docx ignored pages {shown}{suffix}",
        )
    )


def _check_detection(
    chapters: list[object],
    pdf_chapters: list[object],
    page_count: int,
    report: ValidationReport,
) -> None:
    if pdf_chapters or page_count < NO_OUTLINE_PAGE_WARNING or len(chapters) > 1:
        return
    title = _title(chapters[0]) if chapters else None
    detail = (
        f"only {len(chapters)} chapter for {page_count} pages and no PDF outline"
    )
    report.issues.append(
        ChapterIssue("warning", "outline_mismatch", detail, title=title)
    )


def validate_chapters(
    chapters: list[object],
    pdf_chapters: list[object],
    *,
    page_count: int = 0,
    ignored_pages: list[int] | None = None,
    mode: str = "book",
    allow_ignored_pages: bool = False,
) -> ValidationReport:
    """Return the chapter validation issues for a conversion.

    `chapters` are the final `Chapter` objects (after `normalize_chapters`);
    `pdf_chapters` are the `PdfChapterStart` entries from the PDF, when any.
    Coverage is only checked in `book` mode with a usable outline; numbering
    requires at least 20 chapters and 80 % numbered titles.
    """
    report = ValidationReport(checked_chapters=len(chapters))
    if mode == "book" and pdf_chapters:
        _check_outline(chapters, pdf_chapters, report)
    _check_numbering(chapters, report)
    _check_titles(chapters, report)
    _check_bodies(chapters, report)
    _check_structure(chapters, report)
    _check_ignored_pages(list(ignored_pages or []), allow_ignored_pages, report)
    _check_detection(chapters, pdf_chapters, page_count, report)
    report.missing_numbers = sorted(set(report.missing_numbers))
    return report
