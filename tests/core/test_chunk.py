from __future__ import annotations

from pathlib import Path

import pymupdf

from pdf_to_epub.core.chunk import ChunkRange, plan_chunks, slice_pdf
from pdf_to_epub.core.models import PdfChapterStart


def _pdf(
    path: Path,
    pages: int,
    starts: list[int] | None = None,
    titles: list[str] | None = None,
) -> Path:
    document = pymupdf.open()
    for _ in range(pages):
        document.new_page()
    if starts:
        document.set_toc(
            [
                [1, titles[index] if titles else f"Capítulo {index + 1}", page]
                for index, page in enumerate(starts)
            ]
        )
    document.set_metadata({"title": "Libro de prueba"})
    document.save(str(path))
    document.close()
    return path


def _numbered_pdf(
    path: Path, count: int, *, front_matter: str | None = None
) -> Path:
    titles = ([front_matter] if front_matter else []) + [
        f"Capítulo {number}" for number in range(1, count + 1)
    ]
    pages = len(titles) + 1
    starts = list(range(1, len(titles) + 1))
    return _pdf(path, pages, starts, titles=titles)


def test_max_chapters_splits_into_ranges(tmp_path: Path) -> None:
    pdf = _numbered_pdf(tmp_path / "book.pdf", 36)

    chunks = plan_chunks(pdf, max_chapters=2)

    assert len(chunks) == 18
    assert [chunk.index for chunk in chunks] == list(range(1, 19))
    assert all(chunk.chapter_count <= 2 for chunk in chunks)
    assert chunks[0].first_chapter == 1
    assert chunks[-1].last_chapter == 36


def test_chapters_sharing_a_page_stay_together(tmp_path: Path) -> None:
    starts: list[int] = []
    for group in range(16):
        starts.extend([2 * group + 2, 2 * group + 2])
    pdf = _pdf(tmp_path / "shared.pdf", 40, starts)

    chunks = plan_chunks(pdf, max_chapters=1)

    assert len(chunks) == 16
    assert all(chunk.chapter_count == 2 for chunk in chunks)
    assert (chunks[1].first_page, chunks[1].last_page) == (4, 5)


def test_split_margin_keeps_101_and_130_chapters_together(tmp_path: Path) -> None:
    for count in (101, 130):
        pdf = _numbered_pdf(tmp_path / f"book-{count}.pdf", count)

        chunks = plan_chunks(pdf, max_chapters=100)

        assert len(chunks) == 1
        assert chunks[0].chapter_count == count


def test_131_chapters_split_into_100_and_31(tmp_path: Path) -> None:
    pdf = _numbered_pdf(tmp_path / "book-131.pdf", 131)

    chunks = plan_chunks(pdf, max_chapters=100)

    assert [chunk.chapter_count for chunk in chunks] == [100, 31]
    assert [chunk.index for chunk in chunks] == [1, 2]


def test_divine_with_front_matter_keeps_four_parts_of_100(tmp_path: Path) -> None:
    pdf = _numbered_pdf(tmp_path / "divine.pdf", 400, front_matter="Sinopsis")

    chunks = plan_chunks(pdf, max_chapters=100)

    assert [chunk.chapter_count for chunk in chunks] == [101, 100, 100, 100]


def test_leading_front_matter_does_not_consume_the_chapter_budget(
    tmp_path: Path,
) -> None:
    titles = ["Sinopsis"] + [f"Capítulo {number}" for number in range(1, 201)]
    pdf = _pdf(
        tmp_path / "front.pdf",
        201,
        list(range(1, 202)),
        titles=titles,
    )

    chunks = plan_chunks(pdf, max_chapters=100)

    assert [chunk.chapter_count for chunk in chunks] == [101, 100]


def test_pdf_without_chapters_is_one_range(tmp_path: Path) -> None:
    pdf = _pdf(tmp_path / "no-chapters.pdf", 10)

    chunks = plan_chunks(pdf, max_chapters=2)

    assert chunks == [
        ChunkRange(
            index=1,
            first_page=1,
            last_page=10,
            first_chapter=0,
            last_chapter=0,
            chapter_count=0,
        )
    ]


def test_zero_max_chapters_disables_splitting(tmp_path: Path) -> None:
    pdf = _pdf(tmp_path / "book.pdf", 60, [5, 15, 25, 35, 45, 55])

    chunks = plan_chunks(pdf, max_chapters=0)

    assert len(chunks) == 1
    assert chunks[0].chapter_count == 6


def test_max_pages_can_split_below_the_chapter_limit(tmp_path: Path) -> None:
    pdf = _pdf(tmp_path / "pages.pdf", 60, [5, 15, 25, 35, 45, 55])

    chunks = plan_chunks(pdf, max_chapters=100, max_pages=20)

    assert len(chunks) > 1
    assert all(
        chunk.last_page - chunk.first_page + 1 <= 20 for chunk in chunks
    )


def test_plan_chunks_uses_provided_chapters_without_reading_pdf(
    tmp_path: Path, monkeypatch
) -> None:
    pdf = _numbered_pdf(tmp_path / "book.pdf", 36)
    chapters = [
        PdfChapterStart(page=index, title=f"Capítulo {index}")
        for index in range(1, 37)
    ]
    expected = plan_chunks(pdf, max_chapters=2)

    def fail_read(*args, **kwargs):
        raise AssertionError("read_pdf_chapters should not be called")

    monkeypatch.setattr("pdf_to_epub.core.chunk.read_pdf_chapters", fail_read)
    chunks = plan_chunks(pdf, max_chapters=2, chapters=chapters)

    assert chunks == expected


def test_slice_pdf_keeps_metadata_and_page_count(tmp_path: Path) -> None:
    pdf = _pdf(tmp_path / "book.pdf", 60, [5, 15])
    chunk = ChunkRange(
        index=2,
        first_page=10,
        last_page=20,
        first_chapter=2,
        last_chapter=2,
        chapter_count=1,
    )

    sliced = slice_pdf(pdf, chunk, tmp_path / "work")

    assert sliced.name == "book.part02.pdf"
    with pymupdf.open(str(sliced)) as document:
        assert document.page_count == 11
        assert document.metadata["title"] == "Libro de prueba"
