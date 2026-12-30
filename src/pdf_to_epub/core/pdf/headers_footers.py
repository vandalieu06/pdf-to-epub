"""Detect and remove repeated headers/footers from a PDF via redaction.

A PDF has no semantic header/footer: they are ordinary text positioned in the top
and bottom bands of each page. We detect them because they repeat across pages at a
similar vertical position, and remove them with redaction annotations so the text is
gone before `pdf2docx` ever sees it.

Repeated *images* in the margins (logos, scan banners) are handled separately by
`core/pdf/images.py` and dropped from the EPUB, because redacting them in the PDF can
also remove illustrations that overlap the same band.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

from ..models import HeaderFooterCandidate, HeaderFooterReport
from ..text import normalize_text

DEFAULT_MARGIN = 0.08
MAX_BLOCK_AREA_RATIO = 0.15
MULTILINE_ZONE_RATIO = 0.25
MAX_MULTILINE_BLOCKS = 8
MAX_CANONICAL_BLOCKS = 6

Block = tuple[float, float, float, float, str]


def fingerprint(text: str) -> str:
    """Normalize a margin line, masking digit runs so page numbers compare equal."""
    return re.sub(r"\d+", "#", normalize_text(text)).lower()


@dataclass(slots=True)
class PageGeometry:
    """The text blocks and dimensions of a single PDF page."""

    index: int
    width: float
    height: float
    blocks: list[Block] = field(default_factory=list)


@dataclass(slots=True)
class DetectionResult:
    """Candidate header/footer lines and the rectangles to redact."""

    candidates: list[HeaderFooterCandidate] = field(default_factory=list)
    removals: list[tuple[int, float, float, float, float]] = field(default_factory=list)


def _center_y(block: Block) -> float:
    return (block[1] + block[3]) / 2.0


def _area_ok(
    page: PageGeometry, block: Block, max_block_area_ratio: float
) -> bool:
    page_area = page.width * page.height
    if page_area <= 0:
        return True
    x0, y0, x1, y1, _text = block
    block_area = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    return block_area / page_area <= max_block_area_ratio


def detect_headers_footers(
    pages: list[PageGeometry],
    *,
    header_margin: float = DEFAULT_MARGIN,
    footer_margin: float = DEFAULT_MARGIN,
    min_ratio: float = 0.5,
    max_block_area_ratio: float = MAX_BLOCK_AREA_RATIO,
) -> DetectionResult:
    """Find repeated/page-number-like blocks inside the top and bottom bands.

    Multi-line headers/footers are grown from the margin band: a block immediately
    below a confirmed header (or above a confirmed footer) joins it when its text
    repeats on enough pages and it stays inside the top/bottom 25 % zone. A final
    canonical-sequence pass absorbs pages where the same repeated header is wrapped
    into a different number of blocks (e.g. two blocks on most pages, three on a few).
    """
    result = DetectionResult()
    page_count = len(pages)
    if page_count == 0:
        return result

    min_pages = max(2, math.ceil(page_count * min_ratio))
    entries_by_page: list[list[tuple[Block, str, str, bool]]] = []
    for page in pages:
        entries: list[tuple[Block, str, str, bool]] = []
        for block in page.blocks:
            normalized = normalize_text(block[4])
            if not normalized:
                continue
            entries.append(
                (
                    block,
                    normalized,
                    fingerprint(normalized),
                    _area_ok(page, block, max_block_area_ratio),
                )
            )
        entries.sort(key=lambda item: (item[0][1], item[0][0], item[0][3], item[0][2]))
        entries_by_page.append(entries)

    confirmed: dict[str, dict[str, object]] = {}
    seed_occ: dict[str, list[tuple[int, int]]] = defaultdict(list)
    seed_text: dict[str, str] = {}
    for page_index, page in enumerate(pages):
        top_limit = page.height * header_margin
        bottom_limit = page.height * (1.0 - footer_margin)
        for position, (block, normalized, key, area_ok) in enumerate(
            entries_by_page[page_index]
        ):
            if not area_ok:
                continue
            center_y = _center_y(block)
            if center_y <= top_limit or center_y >= bottom_limit:
                seed_occ[key].append((page_index, position))
                seed_text.setdefault(key, normalized)

    for key, occ in seed_occ.items():
        pages_found = {page_index for page_index, _pos in occ}
        if len(pages_found) < min_pages:
            continue
        first_page, first_pos = occ[0]
        first_block = entries_by_page[first_page][first_pos][0]
        kind = "header" if _center_y(first_block) < pages[first_page].height / 2 else "footer"
        confirmed[key] = {
            "text": seed_text[key],
            "kind": kind,
            "occ": set(occ),
            "pages": set(pages_found),
        }

    for _ in range(MAX_MULTILINE_BLOCKS):
        neighbor_occ: dict[str, set[tuple[int, int]]] = defaultdict(set)
        neighbor_meta: dict[str, tuple[str, str]] = {}
        for info in confirmed.values():
            for page_index, position in info["occ"]:  # type: ignore[union-attr]
                page = pages[page_index]
                entries = entries_by_page[page_index]
                block = entries[position][0]
                is_header = _center_y(block) < page.height / 2
                neighbor_pos = position + 1 if is_header else position - 1
                if not 0 <= neighbor_pos < len(entries):
                    continue
                neighbor, normalized, key, area_ok = entries[neighbor_pos]
                if not area_ok:
                    continue
                center_y = _center_y(neighbor)
                if is_header:
                    if center_y > page.height * MULTILINE_ZONE_RATIO:
                        continue
                    gap = neighbor[1] - block[3]
                    kind = "header"
                else:
                    if center_y < page.height * (1.0 - MULTILINE_ZONE_RATIO):
                        continue
                    gap = block[1] - neighbor[3]
                    kind = "footer"
                line_height = max(
                    block[3] - block[1],
                    neighbor[3] - neighbor[1],
                    1.0,
                )
                if gap > line_height:
                    continue
                neighbor_occ[key].add((page_index, neighbor_pos))
                neighbor_meta.setdefault(key, (normalized, kind))
        added = False
        for key, occ in neighbor_occ.items():
            if key in confirmed:
                continue
            pages_found = {page_index for page_index, _pos in occ}
            if len(pages_found) < min_pages:
                continue
            normalized, kind = neighbor_meta[key]
            confirmed[key] = {
                "text": normalized,
                "kind": kind,
                "occ": set(occ),
                "pages": set(pages_found),
            }
            added = True
        if not added:
            break

    # Canonical sequences of confirmed blocks anchored in the original margin band.
    signatures: dict[str, dict[str, object]] = {}
    for page_index, page in enumerate(pages):
        entries = entries_by_page[page_index]
        height = page.height
        for kind in ("header", "footer"):
            run: list[int] = []
            for position, (block, _normalized, key, area_ok) in enumerate(entries):
                center_y = _center_y(block)
                in_zone = (
                    center_y <= height * MULTILINE_ZONE_RATIO
                    if kind == "header"
                    else center_y >= height * (1.0 - MULTILINE_ZONE_RATIO)
                )
                info = confirmed.get(key)
                if (
                    area_ok
                    and in_zone
                    and info is not None
                    and info["kind"] == kind
                ):
                    run.append(position)
                    continue
                if run:
                    _add_signature(
                        run,
                        kind,
                        page,
                        entries,
                        signatures,
                        header_margin,
                        footer_margin,
                    )
                    run = []
            if run:
                _add_signature(
                    run,
                    kind,
                    page,
                    entries,
                    signatures,
                    header_margin,
                    footer_margin,
                )

    valid_signatures = {
        key: info
        for key, info in signatures.items()
        if len(info["pages"]) >= min_pages  # type: ignore[arg-type]
    }

    matched_occ: dict[str, set[tuple[int, int]]] = defaultdict(set)
    matched_text: dict[str, str] = {}
    matched_kind: dict[str, str] = {}
    for page_index, page in enumerate(pages):
        entries = entries_by_page[page_index]
        height = page.height
        # Header runs anchored at the top band, growing downwards.
        for start, (block, _normalized, _key, area_ok) in enumerate(entries):
            if not area_ok or _center_y(block) > height * header_margin:
                continue
            parts: list[tuple[int, str]] = []
            for end in range(start, min(start + MAX_CANONICAL_BLOCKS, len(entries))):
                cand, normalized, _ckey, ok = entries[end]
                if not ok or _center_y(cand) > height * MULTILINE_ZONE_RATIO:
                    break
                parts.append((end, normalized))
                sig = fingerprint(" ".join(text for _pos, text in parts))
                info = valid_signatures.get(sig)
                if info is not None and info["kind"] == "header":
                    for pos, text in parts:
                        key = entries[pos][2]
                        matched_occ[key].add((page_index, pos))
                        matched_text.setdefault(key, text)
                        matched_kind.setdefault(key, "header")
                    break
        # Footer runs anchored at the bottom band, growing upwards.
        for end, (block, _normalized, _key, area_ok) in enumerate(entries):
            if not area_ok or _center_y(block) < height * (1.0 - footer_margin):
                continue
            parts: list[tuple[int, str]] = []
            for start in range(end, max(end - MAX_CANONICAL_BLOCKS, -1), -1):
                cand, normalized, _ckey, ok = entries[start]
                if (
                    not ok
                    or _center_y(cand)
                    < height * (1.0 - MULTILINE_ZONE_RATIO)
                ):
                    break
                parts.append((start, normalized))
                sig = fingerprint(" ".join(text for _pos, text in reversed(parts)))
                info = valid_signatures.get(sig)
                if info is not None and info["kind"] == "footer":
                    for pos, text in parts:
                        key = entries[pos][2]
                        matched_occ[key].add((page_index, pos))
                        matched_text.setdefault(key, text)
                        matched_kind.setdefault(key, "footer")
                    break

    all_occ: dict[str, set[tuple[int, int]]] = {}
    candidate_text: dict[str, str] = {}
    candidate_kind: dict[str, str] = {}
    for key, info in confirmed.items():
        all_occ[key] = set(info["occ"])  # type: ignore[arg-type]
        candidate_text[key] = str(info["text"])
        candidate_kind[key] = str(info["kind"])
    for key, occ in matched_occ.items():
        all_occ.setdefault(key, set()).update(occ)
        candidate_text.setdefault(key, matched_text[key])
        candidate_kind.setdefault(key, matched_kind[key])

    for key, occ in all_occ.items():
        pages_found = sorted({page_index for page_index, _pos in occ})
        result.candidates.append(
            HeaderFooterCandidate(
                text=candidate_text[key],
                kind=candidate_kind[key],
                pages=pages_found,
            )
        )

    removal_occ: dict[tuple[int, int], Block] = {}
    for occ in all_occ.values():
        for page_index, position in occ:
            removal_occ[(page_index, position)] = entries_by_page[page_index][position][0]
    for (page_index, _position), block in sorted(
        removal_occ.items(), key=lambda item: (item[0][0], item[1][1], item[1][0])
    ):
        result.removals.append(_removal(block, page_index))

    return result


def _add_signature(
    run: list[int],
    kind: str,
    page: PageGeometry,
    entries: list[tuple[Block, str, str, bool]],
    signatures: dict[str, dict[str, object]],
    header_margin: float,
    footer_margin: float,
) -> None:
    if len(run) > MAX_CANONICAL_BLOCKS:
        return
    height = page.height
    first_block = entries[run[0]][0]
    last_block = entries[run[-1]][0]
    if kind == "header":
        anchored = _center_y(first_block) <= height * header_margin
    else:
        anchored = _center_y(last_block) >= height * (1.0 - footer_margin)
    if not anchored:
        return
    signature = fingerprint(" ".join(entries[pos][1] for pos in run))
    info = signatures.setdefault(signature, {"kind": kind, "pages": set()})
    info["pages"].add(page.index)  # type: ignore[union-attr]


def _removal(block: Block, page_index: int) -> tuple[int, float, float, float, float]:
    x0, y0, x1, y1, _text = block
    return (page_index, x0, y0, x1, y1)


def _apply_redactions(page: pymupdf.Page) -> None:
    kwargs: dict[str, object] = {}
    images_mode = getattr(pymupdf, "PDF_REDACT_IMAGE_NONE", None)
    graphics_mode = getattr(pymupdf, "PDF_REDACT_LINE_ART_NONE", None)
    if images_mode is not None:
        kwargs["images"] = images_mode
    if graphics_mode is not None:
        kwargs["graphics"] = graphics_mode
    try:
        page.apply_redactions(**kwargs)
    except TypeError:  # pragma: no cover - older PyMuPDF signatures
        page.apply_redactions()


def clean_pdf(
    path: Path,
    *,
    clean_path: Path | None = None,
    header_margin: float | None = None,
    footer_margin: float | None = None,
    min_ratio: float = 0.5,
    progress: Callable[[str], None] | None = None,
) -> tuple[Path, HeaderFooterReport]:
    """Detect and redact repeated headers/footers.

    Returns the path to the cleaned PDF (or the original when nothing matched) and a
    report describing what was found and removed.
    """
    header_margin = DEFAULT_MARGIN if header_margin is None else header_margin
    footer_margin = DEFAULT_MARGIN if footer_margin is None else footer_margin
    report = HeaderFooterReport(header_margin=header_margin, footer_margin=footer_margin)

    if progress:
        progress("Detecting headers/footers")

    with pymupdf.open(path) as doc:
        pages: list[PageGeometry] = []
        for page_index, page in enumerate(doc):
            blocks: list[Block] = []
            for block in page.get_text("blocks"):
                x0, y0, x1, y1, text, _block_no, block_type = block
                if block_type != 0 or not text.strip():
                    continue
                blocks.append((x0, y0, x1, y1, text))
            pages.append(
                PageGeometry(
                    index=page_index,
                    width=page.rect.width,
                    height=page.rect.height,
                    blocks=blocks,
                )
            )

        detection = detect_headers_footers(
            pages,
            header_margin=header_margin,
            footer_margin=footer_margin,
            min_ratio=min_ratio,
        )

        if not detection.removals:
            report.clean_pdf = path
            return path, report

        unique: dict[tuple[int, int, int, int, int], tuple[int, float, float, float, float]] = {}
        for removal in detection.removals:
            page_index, x0, y0, x1, y1 = removal
            key = (page_index, round(x0), round(y0), round(x1), round(y1))
            unique.setdefault(key, removal)

        for page_index, x0, y0, x1, y1 in unique.values():
            doc[page_index].add_redact_annot(pymupdf.Rect(x0, y0, x1, y1))
        for page in doc:
            _apply_redactions(page)

        target = clean_path or path.with_name(path.stem + ".clean.pdf")
        target.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(target), garbage=3, deflate=True)

    report.applied = True
    report.clean_pdf = target
    report.candidates = detection.candidates
    report.redacted_pages = sorted({removal[0] for removal in unique.values()})
    return target, report
