"""Recover full-page illustrations that pdf2docx never emitted.

`pdf2docx` drops some full-page artwork instead of placing it in the DOCX (Tales 03
loses 15 of 16). Those pages are present in the PDF as one big image placement, so
they can be recovered by inserting the original image at the start of the matching
page group. The recovered image then follows the normal path (optimisation, cover
selection, chapter splitting) like any other asset.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from io import BytesIO
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Emu
from docx.text.paragraph import Paragraph

from ..epub.split import heading_level
from ..image_filter import classify_furniture, measure_image_stats
from ..models import ImageAsset
from ..pdf.images import PdfImage
from .images import EMU_PER_PX, extension_for, picture_rids
from .pages import page_groups

_W_P = qn("w:p")

MIN_AREA_RATIO = 0.8
MIN_SHORT_SIDE = 350
PICTURE_WIDTH_RATIO = 0.9


@dataclass(slots=True)
class RecoveryResult:
    """Images inserted into the DOCX and how many candidates were left out."""

    assets: list[ImageAsset] = field(default_factory=list)
    recovered: int = 0
    skipped: int = 0


def _area_ratio(image: PdfImage) -> float:
    if image.first_bbox is None or image.first_page_size is None:
        return 0.0
    page_width, page_height = image.first_page_size
    if page_width <= 0 or page_height <= 0:
        return 0.0
    x0, y0, x1, y1 = image.first_bbox
    box = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    return box / (page_width * page_height)


def _display_size(image: PdfImage) -> tuple[float, float] | None:
    if image.first_bbox is None:
        return None
    x0, y0, x1, y1 = image.first_bbox
    return (max(0.0, x1 - x0), max(0.0, y1 - y0))


def _section(document: Document, page: int) -> Any | None:
    sections = document.sections
    if not sections:
        return None
    return sections[min(max(page - 1, 0), len(sections) - 1)]


def _text_width(document: Document, page: int) -> int | None:
    section = _section(document, page)
    if section is None:
        return None
    width = section.page_width - section.left_margin - section.right_margin
    if width is None or width <= 0:
        return None
    return int(width)


def _starts_with_heading(document: Document, anchor: Any) -> bool:
    if anchor.tag != _W_P:
        return False
    try:
        return heading_level(Paragraph(anchor, document), textual=False) == 1
    except (KeyError, ValueError):
        return False


def _picture_extent(
    document: Document, page: int, image: PdfImage
) -> tuple[int, int]:
    """Return (cx, cy) in EMU, preserving the PDF pixel aspect.

    Both dimensions are always explicit: some PDF JPEGs carry no JFIF density
    (`horz_dpi == 0`), and python-docx would divide by zero when scaling from one
    side alone.
    """
    width = _text_width(document, page)
    if width:
        cx = int(width * PICTURE_WIDTH_RATIO)
    elif image.width > 0:
        cx = int(image.width * EMU_PER_PX)
    else:  # pragma: no cover - recovery candidates always have pixel dimensions
        cx = int(6 * 914400)
    cy = round(cx * image.height / image.width) if image.width > 0 else cx
    return cx, cy


def _insert_picture(
    document: Document, children: list[Any], page: int, image: PdfImage
) -> str | None:
    anchor = children[0]
    cx, cy = _picture_extent(document, page, image)

    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    run.add_picture(BytesIO(image.data), width=Emu(cx), height=Emu(cy))
    element = paragraph._p
    if _starts_with_heading(document, anchor):
        anchor.addnext(element)
    else:
        anchor.addprevious(element)

    rids = picture_rids(run._element)
    return rids[0] if rids else None


def recover_full_page_images(
    document: Document,
    assets: list[ImageAsset],
    pdf_images: Iterable[PdfImage],
    *,
    ignored_pages: Iterable[int] = (),
) -> RecoveryResult:
    """Insert one recovered full-page image per page and return their assets.

    Candidates need a page area ratio `>= 0.8`, a short side `>= 350 px`, must not
    be a margin repeat, must not be classified as furniture, and must have a digest
    not already used by an asset or by another recovery. Only the largest candidate
    of each page is inserted.
    """
    groups = page_groups(document)
    ignored = set(ignored_pages)
    used_digests = {
        asset.pdf_image.digest for asset in assets if asset.pdf_image is not None
    }
    used_hashes = {asset.sha256 for asset in assets if asset.sha256}
    result = RecoveryResult()
    per_page: dict[int, list[tuple[float, PdfImage]]] = defaultdict(list)

    for image in pdf_images:
        area = _area_ratio(image)
        if area < MIN_AREA_RATIO:
            continue
        if image.first_page <= 0:
            result.skipped += 1
            continue
        if image.is_margin_repeat or min(image.width, image.height) < MIN_SHORT_SIDE:
            result.skipped += 1
            continue
        digest = hashlib.sha256(image.data).hexdigest()
        if image.digest in used_digests or digest in used_hashes:
            result.skipped += 1
            continue
        stats = measure_image_stats(image.data)
        reason = classify_furniture(
            stats,
            pixel_size=(image.width, image.height),
            display_size=_display_size(image),
            page_size=image.first_page_size,
            present_in_pdf=True,
        )
        if reason is not None:
            result.skipped += 1
            continue
        per_page[image.first_page].append((area, image))

    index = 0
    for page in sorted(per_page):
        candidates = sorted(per_page[page], key=lambda item: item[0], reverse=True)
        winner = candidates[0][1]
        result.skipped += len(candidates) - 1
        winner_hash = hashlib.sha256(winner.data).hexdigest()
        if winner.digest in used_digests or winner_hash in used_hashes:
            result.skipped += 1
            continue
        children = groups.get(page)
        if page in ignored or not children:
            result.skipped += 1
            continue
        rel_id = _insert_picture(document, children, page, winner)
        if rel_id is None:
            result.skipped += 1
            continue

        used_digests.add(winner.digest)
        used_hashes.add(winner_hash)
        result.assets.append(
            ImageAsset(
                uid=f"img_r{index:04d}",
                file_name=f"images/img_r{index:04d}{extension_for(winner.media_type)}",
                media_type=winner.media_type,
                data=winner.data,
                width=float(winner.width),
                height=float(winner.height),
                position_index=index,
                sha256=winner_hash,
                rel_id=rel_id,
                pdf_image=winner,
                source_page=page,
            )
        )
        result.recovered += 1
        index += 1

    return result
