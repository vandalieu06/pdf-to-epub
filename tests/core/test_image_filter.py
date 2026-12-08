"""Tests for the image furniture filter (spec 0.3.0/11)."""

from __future__ import annotations

from pathlib import Path

import pymupdf

from pdf_to_epub.core.image_filter import (
    FurnitureReason,
    ImageStats,
    classify_furniture,
    filter_assets,
    measure_image_stats,
)
from pdf_to_epub.core.models import ImageAsset
from pdf_to_epub.core.pdf.images import PdfImage
from tests.conftest import make_framed_png, make_textured_png


def _solid_png(size: tuple[int, int], color: tuple[int, int, int]) -> bytes:
    width, height = size
    doc = pymupdf.open()
    page = doc.new_page(width=width, height=height)
    rgb = tuple(component / 255 for component in color)
    page.draw_rect(page.rect, color=rgb, fill=rgb)
    data = page.get_pixmap(dpi=72).tobytes("png")
    doc.close()
    return data


def _asset(data: bytes, *, name: str = "images/img_0000.png") -> ImageAsset:
    return ImageAsset(
        uid="img_0000",
        file_name=name,
        media_type="image/png",
        data=data,
        rel_id="rId1",
    )


def _pdf_image(tmp_path: Path, *, data: bytes | None = None) -> PdfImage:
    if data is None:
        data = make_textured_png(tmp_path / "pdf.png").read_bytes()
    return PdfImage(
        xref=1,
        media_type="image/png",
        data=data,
        width=420,
        height=640,
        digest="pdf-digest",
        first_page=1,
        first_bbox=(0.0, 0.0, 400.0, 600.0),
        first_page_size=(612.0, 792.0),
        gray_std=60.0,
    )


def test_stats_measure_white_and_chroma() -> None:
    white = measure_image_stats(_solid_png((120, 90), (255, 255, 255)))
    assert white.white_frac == 1.0
    assert white.light_frac == 1.0
    assert white.mean_gray == 255.0
    assert white.gray_std == 0.0
    assert white.pixel_size == (120, 90)

    purple = measure_image_stats(_solid_png((120, 90), (126, 77, 185)))
    assert purple.white_frac == 0.0
    assert purple.light_frac == 0.0
    assert purple.chroma > 0.5

    gray = measure_image_stats(_solid_png((120, 90), (236, 236, 236)))
    assert gray.white_frac == 0.0
    assert gray.light_frac == 1.0
    assert round(gray.mean_gray) == 236


def test_empty_frame_detected_only_when_absent_from_pdf(tmp_path: Path) -> None:
    frame = make_framed_png(tmp_path / "frame.png", size=(1848, 3668))
    stats = measure_image_stats(frame.read_bytes())

    assert stats.white_frac >= 0.90
    assert stats.gray_std >= 8.0
    reason = classify_furniture(
        stats, pixel_size=(1848, 3668), present_in_pdf=False
    )
    assert reason is FurnitureReason.EMPTY_FRAME
    assert (
        classify_furniture(stats, pixel_size=(1848, 3668), present_in_pdf=True)
        is None
    )


def test_gray_236_frame_is_an_empty_frame() -> None:
    stats = ImageStats(
        gray_std=30.0, white_frac=0.12, light_frac=0.93, mean_gray=233.0
    )

    reason = classify_furniture(
        stats, pixel_size=(1848, 3668), present_in_pdf=False
    )

    assert reason is FurnitureReason.EMPTY_FRAME


def test_measured_gray_frame_is_an_empty_frame(tmp_path: Path) -> None:
    gray = 236 / 255
    frame = make_framed_png(
        tmp_path / "gray-frame.png", size=(1848, 3668), fill=(gray, gray, gray)
    )
    stats = measure_image_stats(frame.read_bytes())

    assert stats.white_frac < 0.90
    assert stats.light_frac >= 0.85
    assert stats.mean_gray >= 220
    assert (
        classify_furniture(stats, pixel_size=(1848, 3668), present_in_pdf=False)
        is FurnitureReason.EMPTY_FRAME
    )


def test_large_light_frame_is_an_empty_frame(tmp_path: Path) -> None:
    frame = make_framed_png(tmp_path / "light-frame.png", size=(2688, 2024))

    stats = measure_image_stats(frame.read_bytes())
    reason = classify_furniture(
        stats, pixel_size=(2688, 2024), present_in_pdf=False
    )

    assert reason is FurnitureReason.EMPTY_FRAME


def test_filter_assets_keeps_frame_without_pdf_pass(tmp_path: Path) -> None:
    frame = make_framed_png(tmp_path / "frame.png", size=(1848, 3668))
    asset = _asset(frame.read_bytes())

    kept, dropped = filter_assets([asset], pdf_pass=True)
    assert kept == []
    assert dropped == [asset]

    kept, dropped = filter_assets([asset], pdf_pass=False)
    assert kept == [asset]
    assert dropped == []


def test_filter_assets_keeps_white_art_that_comes_from_the_pdf(tmp_path: Path) -> None:
    frame = make_framed_png(tmp_path / "frame.png", size=(1068, 1500))
    asset = _asset(frame.read_bytes())
    asset.pdf_image = _pdf_image(tmp_path, data=frame.read_bytes())

    kept, dropped = filter_assets([asset], pdf_pass=True)

    assert kept == [asset]
    assert dropped == []


def test_solid_wide_band_is_a_header_strip() -> None:
    stats = measure_image_stats(_solid_png((912, 81), (126, 77, 185)))

    reason = classify_furniture(stats, pixel_size=(912, 81), present_in_pdf=True)

    assert reason is FurnitureReason.HEADER_STRIP


def test_purple_illustration_with_high_std_is_kept(tmp_path: Path) -> None:
    art = make_textured_png(tmp_path / "art.png", size=(1102, 1600))
    stats = measure_image_stats(art.read_bytes())
    assert stats.gray_std >= 12.0

    reason = classify_furniture(stats, pixel_size=(1102, 1600), present_in_pdf=True)

    assert reason is None


def test_wide_band_is_a_strip() -> None:
    stats = measure_image_stats(_solid_png((1059, 246), (230, 160, 170)))

    reason = classify_furniture(stats, pixel_size=(1059, 246), present_in_pdf=True)

    assert reason is FurnitureReason.STRIP


def test_invented_shallow_band_is_a_strip(tmp_path: Path) -> None:
    band = make_textured_png(tmp_path / "band.png", size=(236, 80))
    stats = measure_image_stats(band.read_bytes())
    assert stats.gray_std >= 12.0

    absent = classify_furniture(
        stats, pixel_size=(236, 80), present_in_pdf=False
    )
    present = classify_furniture(stats, pixel_size=(236, 80), present_in_pdf=True)

    assert absent is FurnitureReason.STRIP
    assert present is None


def test_invented_shallow_band_with_pdf_image_is_kept(tmp_path: Path) -> None:
    band = make_textured_png(tmp_path / "band.png", size=(236, 80))
    asset = _asset(band.read_bytes())

    _kept, dropped = filter_assets([asset], pdf_pass=True)
    assert dropped == [asset]

    asset.pdf_image = _pdf_image(tmp_path, data=band.read_bytes())
    kept, dropped = filter_assets([asset], pdf_pass=True)
    assert kept == [asset]
    assert dropped == []


def test_real_small_art_is_kept(tmp_path: Path) -> None:
    art = make_textured_png(tmp_path / "small-art.png", size=(419, 296))
    stats = measure_image_stats(art.read_bytes())

    reason = classify_furniture(stats, pixel_size=(419, 296), present_in_pdf=True)

    assert reason is None


def test_keep_all_disables_filtering(tmp_path: Path) -> None:
    frame = make_framed_png(tmp_path / "frame.png", size=(1848, 3668))
    asset = _asset(frame.read_bytes())

    kept, dropped = filter_assets([asset], keep_all=True)

    assert kept == [asset]
    assert dropped == []


def test_filter_assets_without_pdf_image_and_flat_art(tmp_path: Path) -> None:
    art = make_textured_png(tmp_path / "flat-art.png", size=(419, 296))
    asset = _asset(art.read_bytes())

    kept, dropped = filter_assets([asset], pdf_pass=True)

    assert kept == [asset]
    assert dropped == []
