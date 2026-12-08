"""Tell real illustrations apart from the rasters pdf2docx invents.

`pdf2docx` sometimes emits empty cell frames (1848x3668 near-white PNGs), solid
header strips and wide bands that are page furniture, not artwork. The rules here
are measured against `reports/spec-11/image-baseline.md` and are deliberately
conservative: when in doubt the image is kept.

Everything is read with `pymupdf.Pixmap` on a ~20 k pixel subsample (the same
technique as `pdf/images.image_gray_std`); Pillow is not a dependency.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

import pymupdf

from .models import ImageAsset

_SAMPLE_TARGET = 20_000
_WHITE_LEVEL = 245
_LIGHT_LEVEL = 235
_MIN_EMPTY_FRAME_AREA = 1_000_000
_MIN_EMPTY_FRAME_LIGHT_FRAC = 0.85
_MIN_EMPTY_FRAME_MEAN_GRAY = 220.0
_MIN_NEAR_UNIFORM_AREA = 100_000
_MAX_HEADER_STRIP_HEIGHT = 150
_MAX_HEADER_STRIP_STD = 12.0
_MIN_HEADER_STRIP_ASPECT = 2.0
_MIN_NEAR_UNIFORM_STD = 8.0
_MAX_HEADER_STRIP_PAGE_RATIO = 0.12

_MIN_STRIP_ASPECT = 3.0
_MIN_STRIP_LONG_SIDE = 900
_MIN_STRIP_WHITE_FRAC = 0.85
_MIN_TALL_STRIP_ASPECT = 6.0
_MAX_TALL_STRIP_SHORT_SIDE = 150
_MIN_INVENTED_STRIP_ASPECT = 2.5
_MAX_INVENTED_STRIP_HEIGHT = 100


class FurnitureReason(StrEnum):
    """Why an image is considered page furniture instead of an illustration."""

    EMPTY_FRAME = "empty_frame"
    NEAR_UNIFORM = "near_uniform"
    HEADER_STRIP = "header_strip"
    STRIP = "strip"


@dataclass(slots=True)
class ImageStats:
    """Colour and size signals of one image."""

    gray_std: float = 0.0
    white_frac: float = 0.0
    light_frac: float = 0.0
    mean_gray: float = 0.0
    chroma: float = 0.0
    pixel_size: tuple[int, int] = (0, 0)


def _pixmap_stats(pixmap: pymupdf.Pixmap) -> ImageStats:
    try:
        rgb = pymupdf.Pixmap(pymupdf.csRGB, pixmap)
    except Exception:  # noqa: BLE001 - unsupported colour space
        return ImageStats()
    width, height = rgb.width, rgb.height
    if width <= 0 or height <= 0:
        return ImageStats()

    components = max(3, rgb.n)
    samples = rgb.samples
    stride = rgb.stride
    step = max(1, int(math.sqrt(width * height / _SAMPLE_TARGET)))

    count = 0
    white = 0
    light = 0
    total_chroma = 0.0
    total_luma = 0.0
    total_luma_squared = 0.0
    for y in range(0, height, step):
        row = y * stride
        for x in range(0, width, step):
            base = row + x * components
            red = samples[base]
            green = samples[base + 1]
            blue = samples[base + 2]
            if red >= _WHITE_LEVEL and green >= _WHITE_LEVEL and blue >= _WHITE_LEVEL:
                white += 1
            if min(red, green, blue) >= _LIGHT_LEVEL:
                light += 1
            high = max(red, green, blue)
            low = min(red, green, blue)
            if high:
                total_chroma += (high - low) / high
            luma = 0.299 * red + 0.587 * green + 0.114 * blue
            total_luma += luma
            total_luma_squared += luma * luma
            count += 1

    if count == 0:
        return ImageStats(pixel_size=(width, height))
    mean = total_luma / count
    variance = max(0.0, total_luma_squared / count - mean * mean)
    return ImageStats(
        gray_std=math.sqrt(variance),
        white_frac=white / count,
        light_frac=light / count,
        mean_gray=mean,
        chroma=total_chroma / count,
        pixel_size=(width, height),
    )


def measure_image_stats(data: bytes) -> ImageStats:
    """Measure the statistics of one encoded image (PNG/JPEG/...)."""
    try:
        pixmap = pymupdf.Pixmap(data)
    except Exception:  # noqa: BLE001 - unsupported/undecodable image
        return ImageStats()
    return _pixmap_stats(pixmap)


def _aspect_wide(width: float, height: float) -> float:
    """Width over height, for wide header strips."""
    return width / height if height > 0 else 0.0


def _aspect_long(width: float, height: float) -> float:
    """Long side over short side, either orientation."""
    if width <= 0 or height <= 0:
        return 0.0
    long_side, short_side = max(width, height), min(width, height)
    return long_side / short_side


def classify_furniture(
    stats: ImageStats,
    *,
    pixel_size: tuple[int, int] | None = None,
    display_size: tuple[float, float] | None = None,
    page_size: tuple[float, float] | None = None,
    present_in_pdf: bool = True,
) -> FurnitureReason | None:
    """Classify an image as page furniture, or return None for real artwork.

    `pixel_size` is the intrinsic size in pixels; `display_size` and `page_size`
    are in the same unit (points) when known. `present_in_pdf` tells whether an
    original of the image exists in the source PDF: only invented rasters can be
    `empty_frame`.
    """
    size = pixel_size or stats.pixel_size
    width, height = max(0, int(size[0])), max(0, int(size[1]))
    area = width * height

    # 1. Empty cell frames invented by pdf2docx: near-white or light gray, huge,
    #    absent from PDF. Isekai 525-630 frames are white; 414-473 frames are RGB(236)
    #    gray, caught by light_frac + mean_gray (white_frac only sees 2 of 36).
    if not present_in_pdf and area >= _MIN_EMPTY_FRAME_AREA:
        clearly_white = stats.white_frac >= 0.90
        light_gray = (
            stats.light_frac >= _MIN_EMPTY_FRAME_LIGHT_FRAC
            and stats.mean_gray >= _MIN_EMPTY_FRAME_MEAN_GRAY
        )
        if clearly_white or light_gray:
            return FurnitureReason.EMPTY_FRAME

    # 2. Solid header strips (the purple bands of No Game No Life): short, low
    #    deviation and much wider than tall. Real purple art has a high std.
    display_ratio = 0.0
    has_display_ratio = (
        display_size is not None
        and page_size is not None
        and page_size[1] > 0
    )
    if has_display_ratio:
        display_ratio = display_size[1] / page_size[1]
    if (
        stats.gray_std < _MAX_HEADER_STRIP_STD
        and height < _MAX_HEADER_STRIP_HEIGHT
        and (
            _aspect_wide(width, height) > _MIN_HEADER_STRIP_ASPECT
            or (has_display_ratio and display_ratio <= _MAX_HEADER_STRIP_PAGE_RATIO)
        )
    ):
        return FurnitureReason.HEADER_STRIP

    # 3. Wide bands: aspect plus size or whiteness, or a very long thin sliver.
    long_aspect = _aspect_long(width, height)
    if long_aspect > _MIN_STRIP_ASPECT and (
        max(width, height) >= _MIN_STRIP_LONG_SIDE
        or stats.white_frac >= _MIN_STRIP_WHITE_FRAC
    ):
        return FurnitureReason.STRIP
    if (
        long_aspect > _MIN_TALL_STRIP_ASPECT
        and min(width, height) < _MAX_TALL_STRIP_SHORT_SIDE
    ):
        return FurnitureReason.STRIP
    # 3b. Shallow band invented by pdf2docx (Tales 03 236x80 with glyphs): not in
    #     the PDF, moderately wide and no taller than 100 px. Real small art keeps
    #     coming from the PDF, so it is protected by `present_in_pdf`.
    if (
        not present_in_pdf
        and long_aspect >= _MIN_INVENTED_STRIP_ASPECT
        and height <= _MAX_INVENTED_STRIP_HEIGHT
    ):
        return FurnitureReason.STRIP

    # 4. Large almost-flat rasters (blank pages, flat colour blocks).
    if stats.gray_std < _MIN_NEAR_UNIFORM_STD and area >= _MIN_NEAR_UNIFORM_AREA:
        return FurnitureReason.NEAR_UNIFORM

    return None


def _display_size(asset: ImageAsset) -> tuple[float, float] | None:
    """Displayed size in points, from the PDF box or the DOCX extent."""
    image = asset.pdf_image
    if image is not None and image.first_bbox is not None:
        x0, y0, x1, y1 = image.first_bbox
        return (max(0.0, x1 - x0), max(0.0, y1 - y0))
    if asset.width and asset.height:
        return (float(asset.width) * 0.75, float(asset.height) * 0.75)
    return None


def filter_assets(
    assets: list[ImageAsset],
    *,
    page_count: int = 0,
    keep_all: bool = False,
    pdf_pass: bool = True,
) -> tuple[list[ImageAsset], list[ImageAsset]]:
    """Split assets into (kept, dropped) using the furniture rules.

    `keep_all` disables every rule. `pdf_pass=False` (`--keep-docx-images`)
    disables `empty_frame`, which needs to know the image is absent from the PDF.
    `page_count` is accepted for symmetry with the other image passes.
    """
    if keep_all:
        return list(assets), []

    kept: list[ImageAsset] = []
    dropped: list[ImageAsset] = []
    for asset in assets:
        stats = measure_image_stats(asset.data)
        image = asset.pdf_image
        present = image is not None
        reason = classify_furniture(
            stats,
            pixel_size=stats.pixel_size
            or (int(asset.width or 0), int(asset.height or 0)),
            display_size=_display_size(asset),
            page_size=image.first_page_size if image is not None else None,
            present_in_pdf=present or not pdf_pass,
        )
        if reason is None:
            kept.append(asset)
        else:
            dropped.append(asset)

    return kept, dropped
