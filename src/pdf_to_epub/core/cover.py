"""Pick a real cover for the EPUB from the PDF pages 1-3.

`pdf2docx` has no notion of a cover: the old behaviour took the first image of the DOCX
blindly, which turned an interior illustration (Trench, page 9) into the cover and
dropped it from the body. Here the cover is decided from PDF signals instead: page,
displayed area, pixel aspect, resolution, colour spread, how many pages repeat the
image, and how much text the page has.

When no image qualifies, a pure-typography title page (Trench: 72 pt title, 504 chars)
is rendered; a text page with a small title (Arco 10: 24 pt) gets no cover at all. An
external `--cover` always wins and leaves the internal images untouched.
"""

from __future__ import annotations

import mimetypes
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .docx.images import extension_for
from .models import ImageAsset
from .pdf.images import PageCoverSignals, PdfImage, page_cover_signals, render_page

COVER_PAGES = (1, 2, 3)
MIN_AREA_RATIO = 0.25
MIN_ASPECT = 0.85
MAX_ASPECT = 2.0
MIN_SHORT_SIDE = 350
MIN_GRAY_STD = 8.0
MAX_OCCURRENCES = 5
RENDER_PAGE = 1
RENDER_DPI = 150
RENDER_MIN_TITLE_SIZE = 36.0
RENDER_MAX_TEXT_CHARS = 700
MAX_TEXT_BONUS_CHARS = 200
RESOLUTION_CAP = 1500.0
MIN_RENDER_IMAGE_AREA = 0.8

_AREA_WEIGHT = 0.5
_ASPECT_WEIGHT = 0.25
_RESOLUTION_WEIGHT = 0.15
_TEXT_WEIGHT = 0.10

# Scores closer than this are considered tied: the page the book presents first wins
# (spec 23). It absorbs irrelevant uniformity differences without overriding a clearly
# better image (Haburare: 0.078 gap stays outside).
SCORE_TIE_TOLERANCE = 0.05


@dataclass(slots=True)
class CoverCandidate:
    """An image placed on pages 1-3 with the signals needed to score it."""

    file_name: str
    data: bytes
    media_type: str
    page: int
    width: int
    height: int
    area_ratio: float
    occurrences: int
    gray_std: float
    text_chars: int
    title_size: float
    page_aspect: float
    rel_id: str | None = None

    @property
    def aspect(self) -> float:
        return self.height / self.width if self.width else 0.0


@dataclass(slots=True)
class CoverImage:
    """The cover resolved for this run.

    `source` is `asset` (an image of the DOCX, whose `rel_id` leaves the body), `pdf`
    (an image recovered from the PDF that never reached the DOCX), `render` (page 1
    rendered because it is a typographic title page) or `external` (`--cover`).
    """

    file_name: str
    data: bytes
    media_type: str
    source_rel_id: str | None = None
    source: str = "asset"
    page: int = 0


def _page_aspect(image: PdfImage) -> float:
    if image.first_page_size is None:
        return 0.0
    width, height = image.first_page_size
    return height / width if width else 0.0


def _area_ratio(image: PdfImage) -> float:
    """Displayed image area divided by the page area."""
    if image.first_bbox is None or image.first_page_size is None:
        return 0.0
    page_width, page_height = image.first_page_size
    if page_width <= 0 or page_height <= 0:
        return 0.0
    x0, y0, x1, y1 = image.first_bbox
    box = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    return box / (page_width * page_height)


def _candidate(
    file_name: str,
    data: bytes,
    media_type: str,
    image: PdfImage,
    rel_id: str | None,
) -> CoverCandidate | None:
    if image.first_page not in COVER_PAGES or image.is_margin_repeat:
        return None
    if image.width <= 0 or image.height <= 0:
        return None
    return CoverCandidate(
        file_name=file_name,
        data=data,
        media_type=media_type,
        page=image.first_page,
        width=image.width,
        height=image.height,
        area_ratio=_area_ratio(image),
        occurrences=image.placements,
        gray_std=image.gray_std,
        text_chars=image.first_page_text_chars,
        title_size=image.first_page_title_size,
        page_aspect=_page_aspect(image),
        rel_id=rel_id,
    )


def candidates_from_assets(assets: Sequence[ImageAsset]) -> list[CoverCandidate]:
    """Candidates for images of the DOCX that we know came from pages 1-3."""
    candidates: list[CoverCandidate] = []
    for asset in assets:
        image = asset.pdf_image
        if image is None:
            continue
        candidate = _candidate(
            asset.file_name, asset.data, asset.media_type, image, asset.rel_id or None
        )
        if candidate is not None:
            candidates.append(candidate)
    return candidates


def candidates_from_pdf_images(
    images: Sequence[PdfImage], *, used_digests: Sequence[str] = ()
) -> list[CoverCandidate]:
    """Candidates for page 1-3 images that never reached the DOCX (Tales 03)."""
    used = set(used_digests)
    candidates: list[CoverCandidate] = []
    for image in images:
        if image.digest in used:
            continue
        extension = extension_for(image.media_type)
        candidate = _candidate(
            f"images/cover_pdf{extension}",
            image.data,
            image.media_type,
            image,
            None,
        )
        if candidate is not None:
            candidates.append(candidate)
    return candidates


def is_cover_candidate(candidate: CoverCandidate) -> bool:
    """Return True when the image looks like a cover rather than page furniture."""
    short_side = min(candidate.width, candidate.height)
    return (
        candidate.page in COVER_PAGES
        and candidate.occurrences < MAX_OCCURRENCES
        and candidate.area_ratio >= MIN_AREA_RATIO
        and MIN_ASPECT <= candidate.aspect <= MAX_ASPECT
        and short_side >= MIN_SHORT_SIDE
        and candidate.gray_std >= MIN_GRAY_STD
    )


def candidate_score(candidate: CoverCandidate) -> float:
    """Score a candidate: area, page-aspect closeness, resolution and little text."""
    area = min(1.0, max(0.0, candidate.area_ratio))
    if candidate.page_aspect > 0:
        difference = abs(candidate.aspect - candidate.page_aspect) / candidate.page_aspect
        aspect = 1.0 - min(1.0, difference)
    else:
        aspect = 0.0
    resolution = min(1.0, min(candidate.width, candidate.height) / RESOLUTION_CAP)
    if candidate.text_chars <= MAX_TEXT_BONUS_CHARS:
        text = 1.0
    else:
        text = max(0.0, 1.0 - (candidate.text_chars - MAX_TEXT_BONUS_CHARS) / 800)
    return (
        _AREA_WEIGHT * area
        + _ASPECT_WEIGHT * aspect
        + _RESOLUTION_WEIGHT * resolution
        + _TEXT_WEIGHT * text
    )


def select_candidate(candidates: Sequence[CoverCandidate]) -> CoverCandidate | None:
    """Return the best valid candidate; near-equal scores go to the earliest page."""
    scored = [
        (candidate_score(candidate), candidate)
        for candidate in candidates
        if is_cover_candidate(candidate)
    ]
    if not scored:
        return None
    best_score = max(score for score, _candidate in scored)
    tied = [
        candidate
        for score, candidate in scored
        if best_score - score <= SCORE_TIE_TOLERANCE
    ]
    return min(tied, key=lambda candidate: (candidate.page, candidate.file_name))


def external_cover(path: Path | None) -> CoverImage | None:
    """Wrap an external `--cover` file (absolute priority, no internal selection)."""
    if path is None or not path.exists():
        return None
    media_type = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    return CoverImage(
        file_name=f"images/cover{extension_for(media_type)}",
        data=path.read_bytes(),
        media_type=media_type,
        source="external",
    )


def _low_resolution_cover_image(images: Sequence[PdfImage]) -> bool:
    """True when page 1 carries a full-page cover image below the candidate size.

    The DUAL volumes embed a 300x400 cover: too small for `is_cover_candidate`, but
    rendering page 1 already gives a legible cover without lowering `MIN_SHORT_SIDE`
    (spec 24).
    """
    for image in images:
        if image.first_page != RENDER_PAGE:
            continue
        if image.width <= 0 or image.height <= 0:
            continue
        short_side = min(image.width, image.height)
        aspect = image.height / image.width
        if not (short_side < MIN_SHORT_SIDE):
            continue
        if not (MIN_ASPECT <= aspect <= MAX_ASPECT):
            continue
        if _area_ratio(image) < MIN_RENDER_IMAGE_AREA:
            continue
        return True
    return False


def _render_cover(
    pdf_path: Path | None,
    signals: Sequence[PageCoverSignals],
    images: Sequence[PdfImage] = (),
) -> CoverImage | None:
    """Render page 1 for a typographic title page or a tiny cover image."""
    if pdf_path is None:
        return None
    page_one = next((signal for signal in signals if signal.page == RENDER_PAGE), None)
    if page_one is None:
        return None
    if page_one.text_chars > RENDER_MAX_TEXT_CHARS:
        return None
    typographic = page_one.title_size >= RENDER_MIN_TITLE_SIZE
    if not typographic and not _low_resolution_cover_image(images):
        return None
    return CoverImage(
        file_name="images/cover_render.png",
        data=render_page(pdf_path, page=RENDER_PAGE, dpi=RENDER_DPI),
        media_type="image/png",
        source="render",
        page=RENDER_PAGE,
    )


def resolve_cover(
    *,
    assets: Sequence[ImageAsset] = (),
    pdf_images: Sequence[PdfImage] = (),
    pdf_path: Path | None = None,
    page_signals: Sequence[PageCoverSignals] | None = None,
    external: Path | None = None,
    allow_pdf_only: bool = True,
) -> CoverImage | None:
    """Resolve the cover of the run, or None when the book has no usable cover.

    `allow_pdf_only` is False when the body keeps the DOCX images (`--keep-docx-images`):
    using a PDF-only image then would duplicate an illustration in the body.
    """
    external_image = external_cover(external)
    if external_image is not None:
        return external_image

    candidates = candidates_from_assets(assets)
    if allow_pdf_only:
        used = [a.pdf_image.digest for a in assets if a.pdf_image is not None]
        candidates += candidates_from_pdf_images(pdf_images, used_digests=used)

    best = select_candidate(candidates)
    if best is not None:
        return CoverImage(
            file_name=best.file_name,
            data=best.data,
            media_type=best.media_type,
            source="asset" if best.rel_id else "pdf",
            source_rel_id=best.rel_id,
            page=best.page,
        )

    signals = list(page_signals) if page_signals is not None else []
    if not signals and pdf_path is not None:
        signals = page_cover_signals(pdf_path)
    return _render_cover(pdf_path, signals, pdf_images)
