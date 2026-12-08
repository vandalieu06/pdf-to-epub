"""Tests for full-page image recovery (spec 0.3.0/11)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pymupdf
from docx import Document
from docx.enum.section import WD_SECTION
from docx.image.image import Image
from docx.oxml.ns import qn

from pdf_to_epub.core.docx.images import picture_rids
from pdf_to_epub.core.docx.recover import recover_full_page_images
from pdf_to_epub.core.epub.split import split_chapters
from pdf_to_epub.core.models import ImageAsset
from pdf_to_epub.core.pdf.images import PdfImage
from tests.conftest import make_textured_png


def _two_page_docx(*, page_two_heading: bool = False) -> Document:
    document = Document()
    document.add_paragraph("Page 1 body")
    document.add_section(WD_SECTION.NEW_PAGE)
    if page_two_heading:
        document.add_heading("Capítulo 1", level=1)
    document.add_paragraph("Page 2 body")
    return document


def _image(
    data: bytes,
    *,
    digest: str,
    page: int = 2,
    bbox: tuple[float, float, float, float] = (0.0, 0.0, 612.0, 792.0),
    size: tuple[float, float] = (612.0, 792.0),
    pixel_size: tuple[int, int] = (420, 640),
    margin_repeat: bool = False,
    media_type: str = "image/png",
) -> PdfImage:
    width, height = pixel_size
    return PdfImage(
        xref=1,
        media_type=media_type,
        data=data,
        width=width,
        height=height,
        digest=digest,
        is_margin_repeat=margin_repeat,
        first_page=page,
        first_bbox=bbox,
        first_page_size=size,
        gray_std=0.0,
    )


def _solid_png(size: tuple[int, int]) -> bytes:
    width, height = size
    doc = pymupdf.open()
    page = doc.new_page(width=width, height=height)
    page.draw_rect(page.rect, color=(0.6, 0.2, 0.3), fill=(0.6, 0.2, 0.3))
    data = page.get_pixmap(dpi=72).tobytes("png")
    doc.close()
    return data


def _jpeg_without_density(size: tuple[int, int] = (420, 640)) -> bytes:
    """Return a textured JFIF JPEG with X/Y density zero (horz_dpi == 0)."""
    width, height = size
    doc = pymupdf.open()
    page = doc.new_page(width=width, height=height)
    shades = [
        (0.15, 0.2, 0.65),
        (0.9, 0.35, 0.1),
        (0.2, 0.7, 0.3),
        (0.55, 0.1, 0.5),
    ]
    band_height = height / 8
    for index in range(8):
        color = shades[index % len(shades)]
        page.draw_rect(
            pymupdf.Rect(0, index * band_height, width, (index + 1) * band_height),
            color=color,
            fill=color,
        )
    pixmap = page.get_pixmap(dpi=72)
    doc.close()
    data = bytearray(pixmap.tobytes("jpeg", jpg_quality=85))
    assert data[2:4] == b"\xff\xe0"
    # JFIF APP0 payload starts at 6: "JFIF\0" (5) + version (2) + units (1),
    # then Xdensity (2) and Ydensity (2) at offsets 14-17.
    data[14:18] = b"\x00\x00\x00\x00"
    return bytes(data)


def test_inserts_one_picture_per_page(tmp_path: Path) -> None:
    document = _two_page_docx()
    data = make_textured_png(tmp_path / "art.png").read_bytes()

    result = recover_full_page_images(
        document, [], [_image(data, digest="art")]
    )

    assert result.recovered == 1
    assert result.skipped == 0
    assert len(result.assets) == 1
    asset = result.assets[0]
    assert asset.uid == "img_r0000"
    assert asset.source_page == 2
    assert asset.rel_id
    assert asset.pdf_image is not None
    assert asset.sha256 == hashlib.sha256(data).hexdigest()


def test_keeps_the_largest_candidate_of_a_page(tmp_path: Path) -> None:
    document = _two_page_docx()
    big = make_textured_png(tmp_path / "big.png", size=(500, 700)).read_bytes()
    small = make_textured_png(tmp_path / "small.png", size=(400, 600)).read_bytes()
    images = [
        _image(big, digest="big"),
        _image(
            small,
            digest="small",
            bbox=(0.0, 0.0, 612.0, 660.0),
        ),
    ]

    result = recover_full_page_images(document, [], images)

    assert result.recovered == 1
    assert result.skipped == 1
    assert result.assets[0].pdf_image is not None
    assert result.assets[0].pdf_image.digest == "big"


def test_inserts_after_a_heading(tmp_path: Path) -> None:
    document = _two_page_docx(page_two_heading=True)
    data = make_textured_png(tmp_path / "art.png").read_bytes()

    recover_full_page_images(document, [], [_image(data, digest="art")])

    paragraphs = document.paragraphs
    assert paragraphs[2].text == "Capítulo 1"
    assert paragraphs[3].text == ""
    assert paragraphs[4].text == "Page 2 body"
    assert picture_rids(paragraphs[3].runs[0]._element)


def test_skips_a_digest_already_used_by_an_asset(tmp_path: Path) -> None:
    document = _two_page_docx()
    data = make_textured_png(tmp_path / "art.png").read_bytes()
    image = _image(data, digest="used")
    asset = ImageAsset(
        uid="img_0000",
        file_name="images/img_0000.png",
        media_type="image/png",
        data=data,
        rel_id="rId1",
        pdf_image=image,
    )

    result = recover_full_page_images(document, [asset], [image])

    assert result.recovered == 0
    assert result.skipped == 1


def test_skips_a_digest_already_embedded_by_pdf2docx(tmp_path: Path) -> None:
    document = _two_page_docx()
    data = make_textured_png(tmp_path / "art.png").read_bytes()
    image = _image(data, digest="pdf-digest")
    asset = ImageAsset(
        uid="img_0000",
        file_name="images/img_0000.png",
        media_type="image/png",
        data=data,
        rel_id="rId1",
        sha256=hashlib.sha256(data).hexdigest(),
    )

    result = recover_full_page_images(document, [asset], [image])

    assert result.recovered == 0
    assert result.skipped == 1


def test_skips_margin_small_missing_and_low_area_candidates(tmp_path: Path) -> None:
    document = _two_page_docx()
    margin = make_textured_png(tmp_path / "margin.png").read_bytes()
    tiny = make_textured_png(tmp_path / "tiny.png", size=(100, 400)).read_bytes()
    missing = make_textured_png(tmp_path / "missing.png").read_bytes()
    low_area = make_textured_png(tmp_path / "low.png").read_bytes()
    images = [
        _image(margin, digest="margin", margin_repeat=True),
        _image(tiny, digest="tiny", pixel_size=(100, 400)),
        _image(missing, digest="missing", page=9),
        _image(
            low_area,
            digest="low",
            bbox=(0.0, 0.0, 612.0, 396.0),
        ),
    ]

    result = recover_full_page_images(document, [], images)

    assert result.recovered == 0
    # area < 0.8 is not a candidate; the other three are counted as skipped.
    assert result.skipped == 3


def test_skips_an_ignored_page(tmp_path: Path) -> None:
    document = _two_page_docx()
    data = make_textured_png(tmp_path / "art.png").read_bytes()

    result = recover_full_page_images(
        document, [], [_image(data, digest="art")], ignored_pages=[2]
    )

    assert result.recovered == 0
    assert result.skipped == 1


def test_skips_a_flat_candidate(tmp_path: Path) -> None:
    document = _two_page_docx()
    flat = _solid_png((420, 640))

    result = recover_full_page_images(
        document, [], [_image(flat, digest="flat")]
    )

    assert result.recovered == 0
    assert result.skipped == 1


def test_width_and_aspect_follow_the_section_and_image(tmp_path: Path) -> None:
    document = _two_page_docx()
    data = make_textured_png(tmp_path / "art.png", size=(420, 640)).read_bytes()

    recover_full_page_images(document, [], [_image(data, digest="art")])

    section = document.sections[1]
    text_width = section.page_width - section.left_margin - section.right_margin
    expected = int(text_width * 0.9)
    extent = next(document.element.body.iter(qn("wp:extent")))
    cx = int(extent.get("cx", "0"))
    cy = int(extent.get("cy", "0"))
    assert abs(cx - expected) <= 10
    assert abs(cy / cx - 640 / 420) < 0.01


def test_inserts_a_jpeg_without_jfif_density(tmp_path: Path) -> None:
    data = _jpeg_without_density()
    assert Image.from_blob(data).horz_dpi == 0
    document = _two_page_docx()
    image = _image(
        data, digest="no-jfif", pixel_size=(420, 640), media_type="image/jpeg"
    )

    result = recover_full_page_images(document, [], [image])

    assert result.recovered == 1
    extent = next(document.element.body.iter(qn("wp:extent")))
    cx = int(extent.get("cx", "0"))
    cy = int(extent.get("cy", "0"))
    assert cx > 0
    assert abs(cy / cx - 640 / 420) < 0.01


def test_recovered_asset_renders_in_split_chapters(tmp_path: Path) -> None:
    document = _two_page_docx()
    data = make_textured_png(tmp_path / "art.png").read_bytes()

    result = recover_full_page_images(document, [], [_image(data, digest="art")])
    chapters = split_chapters(
        document, result.assets, fallback_title="Book", mode="book"
    )

    html = "\n".join(chapter.html for chapter in chapters)
    assert "images/img_r0000.png" in html
