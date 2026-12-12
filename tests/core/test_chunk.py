from __future__ import annotations

from pathlib import Path

import pymupdf

from pdf_to_epub.core.chunk import ChunkRange, plan_chunks, slice_pdf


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


def test_max_chapters_splits_into_three_ranges(tmp_path: Path) -> None:
    pdf = _pdf(tmp_path / "book.pdf", 60, [5, 15, 25, 35, 45, 55])

    chunks = plan_chunks(pdf, max_chapters=2)

    assert len(chunks) == 3
    assert [chunk.index for chunk in chunks] == [1, 2, 3]
    assert [(chunk.first_chapter, chunk.last_chapter) for chunk in chunks] == [
        (1, 2),
        (3, 4),
        (5, 6),
    ]
    assert [(chunk.first_page, chunk.last_page) for chunk in chunks] == [
        (1, 24),
        (25, 44),
        (45, 60),
    ]
    assert all(chunk.chapter_count <= 2 for chunk in chunks)


def test_chapters_sharing_a_page_stay_together(tmp_path: Path) -> None:
    pdf = _pdf(tmp_path / "shared.pdf", 60, [5, 15, 15, 30, 45, 45])

    chunks = plan_chunks(pdf, max_chapters=1)

    assert len(chunks) == 4
    assert chunks[1].chapter_count == 2
    assert (chunks[1].first_page, chunks[1].last_page) == (15, 29)
    assert chunks[3].chapter_count == 2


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
