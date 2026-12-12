"""Structural metrics of an EPUB and its source PDF (spec 0.3.0/15).

The metrics are read-only: they open the EPUB with `zipfile` (+ XML) and the PDF
with PyMuPDF, never ``pdf2docx``. Furniture detection reuses the spec 11
classifier so the metrics see the same `empty_frame`/`header_strip`/`strip` as
the pipeline. The JSON form is deterministic (sorted keys, no absolute paths or
timestamps) so two runs can be diffed byte by byte.
"""

from __future__ import annotations

import hashlib
import math
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import pymupdf

from .image_filter import classify_furniture, measure_image_stats
from .text import normalize_text

LONG_PARAGRAPH_CHARS = 800

_MARGIN = 0.08
_MARGIN_MIN_RATIO = 0.5
_FULL_PAGE_AREA = 0.8

_CHAPTER_RE = re.compile(r"^chapter_\d+\.xhtml$")
_XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
_EPUB_TYPE = "{http://www.idpf.org/2007/ops}type"


@dataclass(frozen=True, slots=True)
class EpubMetrics:
    """What an EPUB looks like from the outside (no PDF needed)."""

    spine: int
    nav: int
    titles: tuple[str, ...]
    duplicate_nav: int
    duplicate_h1: int
    tables: int
    images: int
    image_bytes: int
    orphan_images: int
    empty_frames: int
    header_strips: int
    strips: int
    paragraphs: int
    long_paragraphs: int
    chars: int
    cover_referenced: bool


@dataclass(frozen=True, slots=True)
class PdfMetrics:
    """What the source PDF contributes to the regression signal."""

    pages: int
    embedded_images: int
    full_page_images: int
    margin_repeats: int
    text_chars: int


@dataclass(frozen=True, slots=True)
class BookMetrics:
    """One PDF/EPUB pair. `pdf` and `epub` are file names, not absolute paths."""

    pdf: str
    epub: str
    pdf_metrics: PdfMetrics
    epub_metrics: EpubMetrics

    def to_dict(self) -> dict[str, Any]:
        epub = asdict(self.epub_metrics)
        epub["titles"] = list(epub["titles"])
        return {
            "pdf": self.pdf,
            "epub": self.epub,
            "pdf_metrics": asdict(self.pdf_metrics),
            "epub_metrics": epub,
        }


@dataclass(slots=True)
class CorpusReport:
    """Result of measuring a directory of PDFs against a directory of EPUBs."""

    books: dict[str, BookMetrics]
    missing: list[str]
    extra: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "books": {
                name: book.to_dict() for name, book in sorted(self.books.items())
            },
            "missing": sorted(self.missing),
            "extra": sorted(self.extra),
        }


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(element: ET.Element) -> str:
    return normalize_text("".join(element.itertext()))


def _title_key(title: str) -> str:
    return normalize_text(title).casefold()


def _duplicates(titles: list[str]) -> int:
    keys = [_title_key(title) for title in titles]
    return len(keys) - len(set(keys))


def _container_opf(archive: zipfile.ZipFile) -> str:
    try:
        root = ET.fromstring(archive.read("META-INF/container.xml"))
        for element in root.iter():
            if _local(element.tag) == "rootfile":
                path = element.get("full-path")
                if path:
                    return path
    except (KeyError, ET.ParseError):
        pass
    for name in archive.namelist():
        if name.endswith(".opf"):
            return name
    raise ValueError("EPUB has no OPF package document")


def _manifest(
    root: ET.Element,
) -> tuple[dict[str, dict[str, str]], list[str], str | None]:
    items: dict[str, dict[str, str]] = {}
    spine: list[str] = []
    cover_id: str | None = None
    for element in root.iter():
        name = _local(element.tag)
        if name == "item":
            item_id = element.get("id", "")
            if item_id:
                items[item_id] = {
                    "href": element.get("href", ""),
                    "media-type": element.get("media-type", ""),
                    "properties": element.get("properties", ""),
                }
        elif name == "itemref":
            idref = element.get("idref")
            if idref:
                spine.append(idref)
        elif name == "meta" and element.get("name") == "cover":
            cover_id = element.get("content")
    return items, spine, cover_id


def _resolve(base: str, href: str) -> str:
    return posixpath.normpath(posixpath.join(posixpath.dirname(base), href))


def _nav_href(manifest: dict[str, dict[str, str]]) -> str | None:
    for item in manifest.values():
        if "nav" in item["properties"].split():
            return item["href"]
    for item in manifest.values():
        if item["href"].endswith("nav.xhtml"):
            return item["href"]
    return None


def _cover_href(
    manifest: dict[str, dict[str, str]], cover_id: str | None
) -> str | None:
    for item in manifest.values():
        if "cover-image" in item["properties"].split():
            return item["href"]
    if cover_id is not None:
        item = manifest.get(cover_id)
        if item is not None:
            return item["href"]
    return None


def _parse_nav(data: bytes) -> list[tuple[str, str]]:
    """Return (title, href) for the TOC links of nav.xhtml."""
    root = ET.fromstring(data)
    candidates: list[ET.Element] = []
    for element in root.iter():
        if _local(element.tag) != "nav":
            continue
        nav_type = element.get(_EPUB_TYPE, "")
        role = element.get("role", "")
        if "toc" in nav_type.split() or role == "doc-toc":
            candidates.insert(0, element)
        else:
            candidates.append(element)
    if not candidates:
        return []
    links: list[tuple[str, str]] = []
    for anchor in candidates[0].iter():
        if _local(anchor.tag) != "a":
            continue
        href = anchor.get("href", "")
        text = _text(anchor)
        if text:
            links.append((text, href))
    return links


def _chapter_names(names: list[str]) -> list[str]:
    return sorted(
        name for name in names if _CHAPTER_RE.match(posixpath.basename(name))
    )


def _html_metrics(
    data: bytes,
) -> tuple[int, list[str], int, int, int]:
    """Return (tables, h1 texts, paragraphs, chars, long paragraphs)."""
    root = ET.fromstring(data)
    tables = 0
    h1_texts: list[str] = []
    paragraphs = 0
    chars = 0
    long_paragraphs = 0
    for element in root.iter():
        name = _local(element.tag)
        if name == "table":
            tables += 1
        elif name == "h1":
            text = _text(element)
            if text:
                h1_texts.append(text)
        elif name == "p":
            text = _text(element)
            if not text:
                continue
            paragraphs += 1
            chars += len(text)
            if len(text) > LONG_PARAGRAPH_CHARS:
                long_paragraphs += 1
    return tables, h1_texts, paragraphs, chars, long_paragraphs


def _image_references(data: bytes) -> set[str]:
    root = ET.fromstring(data)
    refs: set[str] = set()
    for element in root.iter():
        if _local(element.tag) != "img":
            continue
        src = element.get("src", "")
        if src:
            refs.add(posixpath.basename(src))
    return refs


def measure_epub(
    path: str | Path, *, present_hashes: set[str] | None = None
) -> EpubMetrics:
    """Measure an EPUB's structure and image inventory.

    `present_hashes` are SHA-256 digests of PDF-embedded images. When given, an
    EPUB image whose bytes match one is treated as present in the source PDF (the
    same signal the spec 11 filter uses), so light real art is not mistaken for an
    empty frame. Without it, images are treated as present (conservative: a
    standalone EPUB is not flagged for `empty_frame` without PDF evidence).
    """
    epub_path = Path(path)
    with zipfile.ZipFile(epub_path) as archive:
        names = archive.namelist()
        opf_path = _container_opf(archive)
        root = ET.fromstring(archive.read(opf_path))
        manifest, spine, cover_id = _manifest(root)
        nav_href = _nav_href(manifest)
        cover_href = _cover_href(manifest, cover_id)
        cover_name = posixpath.basename(cover_href) if cover_href else None

        links: list[tuple[str, str]] = []
        if nav_href is not None:
            nav_path = _resolve(opf_path, nav_href)
            if nav_path in names:
                try:
                    links = _parse_nav(archive.read(nav_path))
                except ET.ParseError:
                    links = []
        titles = tuple(title for title, _href in links)

        chapters = _chapter_names(names)
        tables = 0
        h1_texts: list[str] = []
        paragraphs = 0
        chars = 0
        long_paragraphs = 0
        referenced: set[str] = set()
        cover_referenced = False
        for name in chapters:
            data = archive.read(name)
            try:
                (
                    chapter_tables,
                    chapter_h1,
                    chapter_paragraphs,
                    chapter_chars,
                    chapter_long,
                ) = _html_metrics(data)
                chapter_refs = _image_references(data)
            except ET.ParseError:
                continue
            tables += chapter_tables
            h1_texts.extend(chapter_h1)
            paragraphs += chapter_paragraphs
            chars += chapter_chars
            long_paragraphs += chapter_long
            referenced |= chapter_refs
            if cover_name and cover_name in chapter_refs:
                cover_referenced = True

        if cover_name and nav_href is not None:
            nav_path = _resolve(opf_path, nav_href)
            if nav_path in names:
                try:
                    if cover_name in _image_references(archive.read(nav_path)):
                        cover_referenced = True
                except ET.ParseError:
                    pass

        image_names = [
            name for name in names if "/images/" in name or name.startswith("images/")
        ]
        image_names.sort()
        image_bytes = sum(archive.getinfo(name).file_size for name in image_names)
        orphans = 0
        empty_frames = 0
        header_strips = 0
        strips = 0
        present = present_hashes or set()
        for name in image_names:
            base = posixpath.basename(name)
            if base not in referenced and not base.startswith("cover"):
                orphans += 1
            if base.startswith("cover"):
                continue
            data = archive.read(name)
            stats = measure_image_stats(data)
            if stats.pixel_size == (0, 0):
                continue
            in_pdf = (
                hashlib.sha256(data).hexdigest() in present
                if present_hashes is not None
                else True
            )
            reason = classify_furniture(
                stats, pixel_size=stats.pixel_size, present_in_pdf=in_pdf
            )
            if reason is None:
                continue
            if reason.value == "empty_frame":
                empty_frames += 1
            elif reason.value == "header_strip":
                header_strips += 1
            elif reason.value == "strip":
                strips += 1

    return EpubMetrics(
        spine=len(spine),
        nav=len(titles),
        titles=titles,
        duplicate_nav=_duplicates(list(titles)),
        duplicate_h1=_duplicates(h1_texts),
        tables=tables,
        images=len(image_names),
        image_bytes=image_bytes,
        orphan_images=orphans,
        empty_frames=empty_frames,
        header_strips=header_strips,
        strips=strips,
        paragraphs=paragraphs,
        long_paragraphs=long_paragraphs,
        chars=chars,
        cover_referenced=cover_referenced,
    )


def merge_epub_metrics(parts: list[EpubMetrics]) -> EpubMetrics:
    """Aggregate the metrics of the parts of one book (spec 0.3.0/17).

    Counters and byte sizes add up, `titles` keep the part order and boolean flags
    (only `cover_referenced`) use OR.
    """
    if not parts:
        raise ValueError("merge_epub_metrics needs at least one part")
    return EpubMetrics(
        spine=sum(part.spine for part in parts),
        nav=sum(part.nav for part in parts),
        titles=tuple(title for part in parts for title in part.titles),
        duplicate_nav=sum(part.duplicate_nav for part in parts),
        duplicate_h1=sum(part.duplicate_h1 for part in parts),
        tables=sum(part.tables for part in parts),
        images=sum(part.images for part in parts),
        image_bytes=sum(part.image_bytes for part in parts),
        orphan_images=sum(part.orphan_images for part in parts),
        empty_frames=sum(part.empty_frames for part in parts),
        header_strips=sum(part.header_strips for part in parts),
        strips=sum(part.strips for part in parts),
        paragraphs=sum(part.paragraphs for part in parts),
        long_paragraphs=sum(part.long_paragraphs for part in parts),
        chars=sum(part.chars for part in parts),
        cover_referenced=any(part.cover_referenced for part in parts),
    )


def nav_links(path: str | Path) -> list[str]:
    """Return the basenames of the chapter files referenced by nav.xhtml."""
    epub_path = Path(path)
    with zipfile.ZipFile(epub_path) as archive:
        names = archive.namelist()
        opf_path = _container_opf(archive)
        root = ET.fromstring(archive.read(opf_path))
        manifest, _spine, _cover = _manifest(root)
        nav_href = _nav_href(manifest)
        if nav_href is None:
            return []
        nav_path = _resolve(opf_path, nav_href)
        if nav_path not in names:
            return []
        try:
            links = _parse_nav(archive.read(nav_path))
        except ET.ParseError:
            return []
    return [posixpath.basename(href) for _title, href in links if href]


def _pdf_image_hashes(document: pymupdf.Document) -> set[str]:
    hashes: set[str] = set()
    seen: set[int] = set()
    for page in document:
        for info in page.get_image_info(xrefs=True):
            xref = int(info.get("xref", 0))
            if xref == 0 or xref in seen:
                continue
            seen.add(xref)
            try:
                data = document.extract_image(xref)["image"]
            except Exception:  # noqa: BLE001 - broken/mask image
                continue
            hashes.add(hashlib.sha256(data).hexdigest())
    return hashes


def pdf_image_hashes(path: str | Path) -> set[str]:
    """SHA-256 digests of the unique embedded images of a PDF."""
    with pymupdf.open(path) as document:
        return _pdf_image_hashes(document)


def _area_ratio(
    bbox: tuple[float, float, float, float], width: float, height: float
) -> float:
    if width <= 0 or height <= 0:
        return 0.0
    x0, y0, x1, y1 = bbox
    return max(0.0, x1 - x0) * max(0.0, y1 - y0) / (width * height)


def measure_pdf(path: str | Path) -> PdfMetrics:
    """Measure the source PDF with PyMuPDF only (no pdf2docx)."""
    pages = 0
    text_chars = 0
    max_area: dict[int, float] = {}
    margin_pages: dict[int, set[int]] = {}
    with pymupdf.open(path) as document:
        pages = document.page_count
        min_pages = max(2, math.ceil(pages * _MARGIN_MIN_RATIO))
        for index, page in enumerate(document):
            text_chars += len(normalize_text(page.get_text("text")))
            width = page.rect.width
            height = page.rect.height
            top = height * _MARGIN
            bottom = height * (1.0 - _MARGIN)
            for info in page.get_image_info(xrefs=True):
                xref = int(info.get("xref", 0))
                if xref == 0:
                    continue
                bbox = tuple(float(value) for value in info["bbox"])
                max_area[xref] = max(
                    max_area.get(xref, 0.0), _area_ratio(bbox, width, height)
                )
                center_y = (bbox[1] + bbox[3]) / 2.0
                if center_y <= top or center_y >= bottom:
                    margin_pages.setdefault(xref, set()).add(index)
    return PdfMetrics(
        pages=pages,
        embedded_images=len(max_area),
        full_page_images=sum(
            1 for area in max_area.values() if area >= _FULL_PAGE_AREA
        ),
        margin_repeats=sum(
            1 for pages in margin_pages.values() if len(pages) >= min_pages
        ),
        text_chars=text_chars,
    )


def _metric_diffs(name: str, baseline: dict, current: dict) -> list[str]:
    diffs: list[str] = []
    for section in ("pdf_metrics", "epub_metrics"):
        before = baseline.get(section, {})
        after = current.get(section, {})
        prefix = "pdf" if section == "pdf_metrics" else ""
        for metric in sorted(set(before) | set(after)):
            old = before.get(metric)
            new = after.get(metric)
            if old == new:
                continue
            label = f"{name}.{prefix + '.' if prefix else ''}{metric}"
            diffs.append(f"{label}: {old} -> {new}")
    for metric in ("pdf", "epub"):
        if baseline.get(metric) != current.get(metric):
            diffs.append(
                f"{name}.{metric}: {baseline.get(metric)} -> {current.get(metric)}"
            )
    return diffs


def diff_metrics(baseline: dict, current: dict) -> list[str]:
    """Return readable differences between two `CorpusReport.to_dict()` values."""
    diffs: list[str] = []
    before = baseline.get("books", {})
    after = current.get("books", {})
    for name in sorted(set(before) | set(after)):
        if name not in before:
            diffs.append(f"{name}: (missing) -> present")
        elif name not in after:
            diffs.append(f"{name}: present -> (missing)")
        else:
            diffs.extend(_metric_diffs(name, before[name], after[name]))
    for key in ("missing", "extra"):
        old_items = set(baseline.get(key, []))
        new_items = set(current.get(key, []))
        for item in sorted(old_items - new_items):
            diffs.append(f"{key}.{item}: present -> (missing)")
        for item in sorted(new_items - old_items):
            diffs.append(f"{key}.{item}: (missing) -> present")
    return diffs
