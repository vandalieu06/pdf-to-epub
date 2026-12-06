"""Extract the original embedded images from a PDF.

`pdf2docx` re-rasterises illustration pages (page-aspect, ~260 DPI), distorting the
artwork. We read the **original** images with PyMuPDF so the EPUB can use them
unchanged, and we flag images that repeat in the margin bands (logos/scan banners) so
they can be dropped instead of being inserted on every page.

The same pass records the signals used to decide the cover (first page, displayed box,
page size, page text, typography and colour spread); `page_cover_signals` reads those
signals page by page and `render_page` renders a page when the cover is pure typography.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

DEFAULT_MARGIN = 0.08
DEFAULT_COVER_PAGES = (1, 2, 3)
_SAMPLE_TARGET = 20_000

_MEDIA_TYPES = {
    "jpeg": "image/jpeg",
    "jpg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "bmp": "image/bmp",
    "tiff": "image/tiff",
    "webp": "image/webp",
}


@dataclass(slots=True)
class PdfImage:
    """An embedded PDF image, in first-placement order.

    The `first_*` fields describe the first placement of the image and are the signals
    used to tell a cover from an interior illustration. `gray_std` is the standard
    deviation (0-255) of a downsampled grayscale version, only measured for first
    placements inside `DEFAULT_COVER_PAGES` (nearly uniform images are page furniture).
    """

    xref: int
    media_type: str
    data: bytes
    width: int
    height: int
    digest: str
    is_margin_repeat: bool = False
    placements: int = 0
    display_sizes: list[tuple[float, float]] = field(default_factory=list)
    first_page: int = 0
    first_bbox: tuple[float, float, float, float] | None = None
    first_page_size: tuple[float, float] | None = None
    first_page_text_chars: int = 0
    first_page_title_size: float = 0.0
    gray_std: float = 0.0


@dataclass(slots=True)
class PageImagePlacement:
    """Where an image sits on a page (used for diagnostics and page signals)."""

    xref: int
    bbox: tuple[float, float, float, float]
    area_ratio: float
    aspect: float


@dataclass(slots=True)
class PageCoverSignals:
    """Signals read from one page to decide whether it is a cover."""

    page: int
    width: float
    height: float
    text_chars: int
    title_size: float
    vector_coverage: float
    images: list[PageImagePlacement] = field(default_factory=list)


def _media_type(extension: str) -> str:
    return _MEDIA_TYPES.get(extension.lower(), f"image/{extension.lower()}")


def _digest(info: dict) -> str:
    raw = info.get("digest")
    if isinstance(raw, bytes):
        return raw.hex()
    if raw:
        return str(raw)
    return str(info.get("xref", ""))


def _page_text_stats(page: pymupdf.Page) -> tuple[int, float]:
    """Return (text characters, largest span size) for a page."""
    chars = len(" ".join(page.get_text("text").split()))
    title_size = 0.0
    for block in page.get_text("dict").get("blocks", []):
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                if not str(span.get("text", "")).strip():
                    continue
                title_size = max(title_size, float(span.get("size", 0.0)))
    return chars, title_size


def _vector_coverage(page: pymupdf.Page) -> float:
    """Ratio of the page covered by vector drawings (informative only)."""
    area = page.rect.width * page.rect.height
    if area <= 0:
        return 0.0
    covered = 0.0
    for drawing in page.get_drawings():
        rect = pymupdf.Rect(drawing["rect"]) & page.rect
        if rect.is_empty:
            continue
        covered += rect.width * rect.height
    return min(1.0, covered / area)


def image_gray_std(data: bytes) -> float:
    """Return the grayscale standard deviation (0-255) of an image.

    Only ~20 k pixels are sampled. Images that cannot be decoded yield 0.0, which the
    cover filter treats as page furniture.
    """
    try:
        pixmap = pymupdf.Pixmap(data)
    except Exception:  # noqa: BLE001 - unsupported/undecodable image
        return 0.0
    return _pixmap_gray_std(pixmap)


def _pixmap_gray_std(pixmap: pymupdf.Pixmap) -> float:
    try:
        gray = pymupdf.Pixmap(pymupdf.csGRAY, pixmap)
    except Exception:  # noqa: BLE001 - cannot convert to grayscale
        return 0.0
    width, height = gray.width, gray.height
    if width <= 0 or height <= 0:
        return 0.0
    # A grayscale pixmap may keep the alpha channel (two components per pixel).
    components = max(1, gray.n)
    step = max(1, int(math.sqrt(width * height / _SAMPLE_TARGET)))
    samples = gray.samples
    stride = gray.stride
    total = 0.0
    total_squared = 0.0
    count = 0
    for y in range(0, height, step):
        row = y * stride
        for x in range(0, width, step):
            value = samples[row + x * components]
            total += value
            total_squared += value * value
            count += 1
    if count == 0:
        return 0.0
    mean = total / count
    variance = max(0.0, total_squared / count - mean * mean)
    return math.sqrt(variance)


def _bbox_tuple(bbox: object) -> tuple[float, float, float, float]:
    values = list(bbox)  # type: ignore[call-overload]
    return (float(values[0]), float(values[1]), float(values[2]), float(values[3]))


def extract_pdf_images(
    path: Path,
    *,
    header_margin: float = DEFAULT_MARGIN,
    footer_margin: float = DEFAULT_MARGIN,
    min_ratio: float = 0.5,
    cover_pages: tuple[int, ...] = DEFAULT_COVER_PAGES,
) -> list[PdfImage]:
    """Return the unique embedded images, in first-placement order.

    `is_margin_repeat` marks images whose placement falls in a margin band on at least
    `min_ratio` of the pages (recurring banners/logos). The `first_*` signals (page,
    displayed box, page size, page text and typography) are recorded for every image;
    `gray_std` is measured only when the first placement is on a `cover_pages` page.
    """
    images: list[PdfImage] = []
    margin_pages: dict[str, set[int]] = defaultdict(set)
    placements: dict[str, int] = defaultdict(int)
    display_sizes: dict[str, list[tuple[float, float]]] = defaultdict(list)
    seen: set[int] = set()
    page_text: dict[int, tuple[int, float]] = {}

    with pymupdf.open(path) as doc:
        page_count = doc.page_count
        min_pages = max(2, math.ceil(page_count * min_ratio))

        for page_index, page in enumerate(doc):
            number = page_index + 1
            height = page.rect.height
            top_limit = height * header_margin
            bottom_limit = height * (1.0 - footer_margin)
            for info in page.get_image_info(xrefs=True):
                xref = int(info.get("xref", 0))
                if xref == 0:
                    continue
                digest = _digest(info)
                placements[digest] += 1
                bbox = info["bbox"]
                display_sizes[digest].append((bbox[2] - bbox[0], bbox[3] - bbox[1]))
                center_y = (bbox[1] + bbox[3]) / 2.0
                if center_y <= top_limit or center_y >= bottom_limit:
                    margin_pages[digest].add(page_index)
                if xref in seen:
                    continue
                seen.add(xref)
                raw = doc.extract_image(xref)
                if number in cover_pages:
                    if number not in page_text:
                        page_text[number] = _page_text_stats(page)
                    text_chars, title_size = page_text[number]
                    gray_std = image_gray_std(raw["image"])
                else:
                    text_chars, title_size, gray_std = 0, 0.0, 0.0
                images.append(
                    PdfImage(
                        xref=xref,
                        media_type=_media_type(raw.get("ext", "png")),
                        data=raw["image"],
                        width=int(raw.get("width", 0)),
                        height=int(raw.get("height", 0)),
                        digest=digest,
                        first_page=number,
                        first_bbox=_bbox_tuple(bbox),
                        first_page_size=(page.rect.width, page.rect.height),
                        first_page_text_chars=text_chars,
                        first_page_title_size=title_size,
                        gray_std=gray_std,
                    )
                )

    for image in images:
        image.placements = placements.get(image.digest, 0)
        image.is_margin_repeat = len(margin_pages.get(image.digest, set())) >= min_pages
        image.display_sizes = display_sizes.get(image.digest, [])

    return images


def page_cover_signals(
    path: Path, pages: tuple[int, ...] = DEFAULT_COVER_PAGES
) -> list[PageCoverSignals]:
    """Read the cover signals of the first pages of a PDF."""
    signals: list[PageCoverSignals] = []
    with pymupdf.open(path) as doc:
        for number in pages:
            if not 1 <= number <= doc.page_count:
                continue
            page = doc[number - 1]
            text_chars, title_size = _page_text_stats(page)
            width = page.rect.width
            height = page.rect.height
            area = width * height
            placements: list[PageImagePlacement] = []
            for info in page.get_image_info(xrefs=True):
                xref = int(info.get("xref", 0))
                if xref == 0:
                    continue
                bbox = _bbox_tuple(info["bbox"])
                box_width = max(0.0, bbox[2] - bbox[0])
                box_height = max(0.0, bbox[3] - bbox[1])
                placements.append(
                    PageImagePlacement(
                        xref=xref,
                        bbox=bbox,
                        area_ratio=(box_width * box_height / area) if area else 0.0,
                        aspect=(box_height / box_width) if box_width else 0.0,
                    )
                )
            signals.append(
                PageCoverSignals(
                    page=number,
                    width=width,
                    height=height,
                    text_chars=text_chars,
                    title_size=title_size,
                    vector_coverage=_vector_coverage(page),
                    images=placements,
                )
            )
    return signals


def render_page(path: Path, page: int = 1, dpi: int = 150) -> bytes:
    """Render a page to PNG bytes (used when the cover is pure typography)."""
    with pymupdf.open(path) as doc:
        if not 1 <= page <= doc.page_count:
            raise ValueError(f"page {page} is out of range (1-{doc.page_count})")
        return doc[page - 1].get_pixmap(dpi=dpi).tobytes("png")

