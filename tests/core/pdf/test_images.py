from __future__ import annotations

from pathlib import Path

from pdf_to_epub.core.pdf.images import (
    extract_pdf_images,
    image_gray_std,
    page_cover_signals,
    render_page,
)
from tests.conftest import (
    make_cover_pdf,
    make_pdf,
    make_png,
    make_textured_png,
    make_title_page_pdf,
)


def test_extract_pdf_images_flags_margin_repeat(tmp_path: Path) -> None:
    banner = make_png(tmp_path / "banner.png", color=(1.0, 0.0, 0.0))
    art = make_png(tmp_path / "art.png", color=(0.0, 0.0, 1.0))
    pdf = make_pdf(
        tmp_path / "in.pdf",
        pages=3,
        header=None,
        footer=None,
        footer_image=banner,
        image_path=art,
    )

    images = extract_pdf_images(pdf)

    banners = [image for image in images if image.is_margin_repeat]
    arts = [image for image in images if not image.is_margin_repeat]
    assert len(banners) == 1
    assert banners[0].media_type == "image/png"
    assert (banners[0].width, banners[0].height) == (200, 300)
    assert banners[0].placements == 3
    assert any((image.width, image.height) == (200, 300) for image in arts)


def test_extract_pdf_images_preserves_order_and_data(tmp_path: Path) -> None:
    banner = make_png(tmp_path / "banner.png", color=(1.0, 0.0, 0.0))
    pdf = make_pdf(
        tmp_path / "in.pdf",
        pages=3,
        header=None,
        footer=None,
        footer_image=banner,
    )

    images = extract_pdf_images(pdf)

    assert len(images) == 1
    assert images[0].data.startswith(b"\x89PNG")
    assert images[0].is_margin_repeat is True


def test_extract_pdf_images_records_first_placement_signals(tmp_path: Path) -> None:
    art = make_png(tmp_path / "art.png", color=(0.0, 0.0, 1.0))
    pdf = make_pdf(
        tmp_path / "in.pdf",
        pages=3,
        header=None,
        footer=None,
        image_path=art,
    )

    images = extract_pdf_images(pdf)

    assert len(images) == 1
    image = images[0]
    assert image.first_page == 1
    assert image.first_bbox is not None
    assert image.first_page_size == (595.0, 842.0)
    assert image.first_page_text_chars > 0
    assert image.first_page_title_size == 12.0
    assert image.gray_std == 0.0  # solid colour


def test_extract_pdf_images_measures_colour_spread(tmp_path: Path) -> None:
    texture = make_textured_png(tmp_path / "texture.png")
    pdf = make_cover_pdf(tmp_path / "cover.pdf", texture)

    image = extract_pdf_images(pdf)[0]

    assert image.first_page == 1
    assert image.gray_std >= 8.0


def test_image_gray_std_compares_uniform_and_textured(tmp_path: Path) -> None:
    uniform = make_png(tmp_path / "uniform.png")
    texture = make_textured_png(tmp_path / "texture.png")

    assert image_gray_std(uniform.read_bytes()) < 1.0
    assert image_gray_std(texture.read_bytes()) >= 8.0
    assert image_gray_std(b"not an image") == 0.0


def test_page_cover_signals_reads_text_and_typography(tmp_path: Path) -> None:
    pdf = make_title_page_pdf(tmp_path / "title.pdf", font_size=72)

    signals = page_cover_signals(pdf)

    assert len(signals) == 1
    assert signals[0].page == 1
    assert signals[0].title_size >= 36.0
    assert 0 < signals[0].text_chars <= 700
    assert signals[0].vector_coverage == 0.0
    assert signals[0].images == []


def test_page_cover_signals_reports_placements(tmp_path: Path) -> None:
    texture = make_textured_png(tmp_path / "texture.png")
    pdf = make_cover_pdf(tmp_path / "cover.pdf", texture)

    signals = page_cover_signals(pdf, pages=(1, 2, 3))

    assert [signal.page for signal in signals] == [1]
    assert len(signals[0].images) == 1
    assert signals[0].images[0].area_ratio >= 0.9


def test_render_page_returns_png(tmp_path: Path) -> None:
    pdf = make_title_page_pdf(tmp_path / "title.pdf", font_size=36)

    data = render_page(pdf, page=1, dpi=100)

    assert data.startswith(b"\x89PNG")
    assert len(data) > 1000
