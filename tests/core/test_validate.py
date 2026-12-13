from __future__ import annotations

from pdf_to_epub.core.epub.split import disambiguate_titles
from pdf_to_epub.core.models import Chapter, PdfChapterStart
from pdf_to_epub.core.validate import validate_chapters

_LONG_BODY = "x" * 250


def _chapter(
    title: str,
    body: str = _LONG_BODY,
    *,
    index: int = 0,
    in_toc: bool = True,
    file_name: str | None = None,
) -> Chapter:
    html = f"<h1>{title}</h1>"
    if body:
        html += f"<p>{body}</p>"
    name = file_name if file_name is not None else f"chapter_{index:04d}.xhtml"
    return Chapter(title=title, html=html, file_name=name, in_toc=in_toc)


def _numbered(numbers: list[int]) -> list[Chapter]:
    return [
        _chapter(f"Capítulo {number}", index=index)
        for index, number in enumerate(numbers)
    ]


def _outline(count: int) -> list[PdfChapterStart]:
    return [
        PdfChapterStart(page=index + 1, title=f"Capítulo {index + 1}")
        for index in range(count)
    ]


def test_contiguous_sequence_has_no_issues() -> None:
    report = validate_chapters(_numbered([1, 2, 3, 4, 5]), [], mode="book")

    assert report.issues == []
    assert report.ok
    assert report.checked_chapters == 5


def test_missing_chapter_number_is_an_error() -> None:
    numbers = [1, 2, 4, 5, *range(6, 22)]

    report = validate_chapters(_numbered(list(numbers)), [], mode="book")

    gaps = [issue for issue in report.issues if issue.kind == "number_gap"]
    assert gaps and gaps[0].severity == "error"
    assert report.missing_numbers == [3]
    assert not report.ok


def test_duplicate_chapter_number_is_reported() -> None:
    numbers = [1, 2, 2, *range(3, 20)]

    report = validate_chapters(_numbered(numbers), [], mode="book")

    duplicates = [
        issue for issue in report.issues if issue.kind == "number_duplicate"
    ]
    assert duplicates
    assert duplicates[0].number == 2


def test_out_of_order_chapter_number_is_an_error() -> None:
    numbers = [1, 3, 2, *range(4, 21)]

    report = validate_chapters(_numbered(numbers), [], mode="book")

    order = [issue for issue in report.issues if issue.kind == "number_order"]
    assert order and order[0].severity == "error"
    assert not report.ok


def test_short_body_is_a_stub_warning() -> None:
    chapter = _chapter("Prólogo", "x" * 99)

    report = validate_chapters([chapter], [], mode="book")

    stubs = [issue for issue in report.issues if issue.kind == "stub"]
    assert len(stubs) == 1
    assert stubs[0].severity == "warning"
    assert report.stub_titles == ["Prólogo"]
    assert report.ok


def test_hundred_chars_is_not_a_stub() -> None:
    report = validate_chapters([_chapter("Cortesía", "x" * 100)], [], mode="book")

    assert [issue for issue in report.issues if issue.kind == "stub"] == []
    assert report.ok


def test_123_chars_is_not_a_stub() -> None:
    report = validate_chapters([_chapter("Cortesía", "x" * 123)], [], mode="book")

    assert [issue for issue in report.issues if issue.kind == "stub"] == []
    assert report.stub_titles == []
    assert report.ok


def test_chapter_without_text_is_an_error() -> None:
    chapter = _chapter("Capítulo 1", "")

    report = validate_chapters([chapter], [], mode="book")

    empty = [issue for issue in report.issues if issue.kind == "empty_chapter"]
    assert empty and empty[0].severity == "error"
    assert not report.ok


def test_outline_missing_chapters_above_threshold_are_errors() -> None:
    report = validate_chapters(
        _numbered([1, 2, 3, 4, 5, 6, 7, 8]),
        _outline(10),
        mode="book",
    )

    missing = [
        issue for issue in report.issues if issue.kind == "missing_chapter"
    ]
    assert len(missing) == 2
    assert all(issue.severity == "error" for issue in missing)
    assert report.expected == 10
    assert report.checked_chapters == 8
    assert report.missing_numbers == [9, 10]
    assert not report.ok


def test_front_matter_outside_the_outline_is_ignored() -> None:
    chapters = _numbered([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    chapters.append(_chapter("Portadilla", index=10, in_toc=False))

    report = validate_chapters(chapters, _outline(10), mode="book")

    assert report.issues == []
    assert report.ok


def test_outline_is_not_checked_in_webnovel_mode() -> None:
    chapter = _chapter("Capítulo 1")

    report = validate_chapters([chapter], _outline(10), mode="webnovel")

    assert not any(issue.kind == "missing_chapter" for issue in report.issues)


def test_ignored_pages_are_an_error_by_default_and_a_warning_with_the_flag() -> None:
    chapters = _numbered([1, 2, 3])

    strict = validate_chapters(chapters, [], mode="book", ignored_pages=[4, 7])
    relaxed = validate_chapters(
        chapters,
        [],
        mode="book",
        ignored_pages=[4, 7],
        allow_ignored_pages=True,
    )

    assert strict.ignored_pages == [4, 7]
    assert [
        issue.severity for issue in strict.issues if issue.kind == "ignored_pages"
    ] == ["error"]
    assert not strict.ok
    assert [
        issue.severity for issue in relaxed.issues if issue.kind == "ignored_pages"
    ] == ["warning"]
    assert relaxed.ok


def test_toc_entry_without_chapter_file_is_an_error() -> None:
    chapter = _chapter("Capítulo 1", file_name="")

    report = validate_chapters([chapter], [], mode="book")

    missing = [
        issue for issue in report.issues if issue.kind == "nav_missing_file"
    ]
    assert missing and missing[0].severity == "error"
    assert not report.ok


def test_single_chapter_in_a_long_book_warns_about_detection() -> None:
    report = validate_chapters(
        [_chapter("Harem Bandit")], [], mode="book", page_count=185
    )

    warnings = [
        issue for issue in report.issues if issue.kind == "outline_mismatch"
    ]
    assert warnings and warnings[0].severity == "warning"
    assert report.ok


def test_disambiguated_suffix_matches_the_outline() -> None:
    report = validate_chapters(
        [_chapter("Parte 1"), _chapter("Parte 1 (2)")],
        [PdfChapterStart(page=10, title="Parte 1")],
        mode="book",
    )

    assert not any(
        issue.kind in {"missing_chapter", "outline_mismatch"}
        for issue in report.issues
    )


def test_an_outline_title_ending_in_an_ordinal_matches_exactly() -> None:
    report = validate_chapters(
        [_chapter("Capítulo 12 (2)")],
        [PdfChapterStart(page=12, title="Capítulo 12 (2)")],
        mode="book",
    )

    assert not any(
        issue.kind in {"missing_chapter", "outline_mismatch"}
        for issue in report.issues
    )


def test_non_numeric_parentheses_are_not_stripped() -> None:
    report = validate_chapters(
        [_chapter("Parte 1 (especial)")],
        [PdfChapterStart(page=10, title="Parte 1")],
        mode="book",
    )

    assert any(issue.kind == "outline_mismatch" for issue in report.issues)


def test_disambiguated_titles_have_no_duplicate_title() -> None:
    chapters = [
        _chapter("Parte 1", index=0),
        _chapter("Parte 1", index=1),
        _chapter("Parte 1", index=2),
        _chapter("Reporte Provisional", index=3),
        _chapter("Reporte Provisional", index=4),
    ]

    renamed = disambiguate_titles(chapters)
    report = validate_chapters(chapters, [], mode="book")

    assert renamed == 3
    assert not any(issue.kind == "duplicate_title" for issue in report.issues)
