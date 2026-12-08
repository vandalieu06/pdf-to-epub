"""Shared test fixtures: synthetic PDFs/DOCX built without network access."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pymupdf
import pytest
from docx import Document


def make_png(path: Path, *, color: tuple[float, float, float] = (0.8, 0.2, 0.2)) -> Path:
    """Create a small solid-color PNG using PyMuPDF (no Pillow dependency)."""
    doc = pymupdf.open()
    page = doc.new_page(width=200, height=300)
    page.draw_rect(pymupdf.Rect(0, 0, 200, 300), color=color, fill=color)
    pixmap = page.get_pixmap()
    pixmap.save(str(path))
    doc.close()
    return path


def make_textured_png(
    path: Path, *, size: tuple[int, int] = (420, 640)
) -> Path:
    """Create a non-uniform PNG (bands + shapes) that passes the cover filters."""
    width, height = size
    doc = pymupdf.open()
    page = doc.new_page(width=width, height=height)
    shades = [
        (0.15, 0.2, 0.65),
        (0.9, 0.35, 0.1),
        (0.2, 0.7, 0.3),
        (0.55, 0.1, 0.5),
    ]
    bands = 8
    band_height = height / bands
    for index in range(bands):
        color = shades[index % len(shades)]
        page.draw_rect(
            pymupdf.Rect(0, index * band_height, width, (index + 1) * band_height),
            color=color,
            fill=color,
        )
    page.draw_circle(
        pymupdf.Point(width / 2, height / 3),
        min(width, height) / 5,
        color=(1, 1, 1),
        fill=(1, 1, 1),
    )
    pixmap = page.get_pixmap()
    pixmap.save(str(path))
    doc.close()
    return path


def make_framed_png(
    path: Path,
    *,
    size: tuple[int, int] = (1200, 1600),
    border: float = 12,
    fill: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> Path:
    """Create a near-white/light-gray PNG with a dark border (a pdf2docx frame)."""
    width, height = size
    doc = pymupdf.open()
    page = doc.new_page(width=width, height=height)
    page.draw_rect(page.rect, color=(0, 0, 0), fill=fill, width=border)
    pixmap = page.get_pixmap(dpi=72)
    pixmap.save(str(path))
    doc.close()
    return path


def make_cover_pdf(path: Path, image: Path) -> Path:
    """Create a one-page PDF whose page 1 is a full-page image (a cover)."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(page.rect, filename=str(image))
    # A tiny text line keeps pdf2docx from ignoring the page as image-only.
    page.insert_text((24, 24), "Cover", fontsize=8)
    doc.save(str(path))
    doc.close()
    return path


def make_title_page_pdf(
    path: Path, *, font_size: float = 72, body_lines: int = 0
) -> Path:
    """Create a one-page PDF with a typographic title page (no images)."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 200), "THE LONG BOOK TITLE", fontsize=font_size)
    page.insert_text((72, 260), "A subtitle in small print", fontsize=16)
    for index in range(body_lines):
        page.insert_text((72, 300 + index * 12), "Body line of the page.", fontsize=9)
    doc.save(str(path))
    doc.close()
    return path


def make_pdf(
    path: Path,
    *,
    pages: int = 3,
    header: str | None = "The Book",
    footer: str | None = "Confidential",
    body: str = "Body paragraph",
    metadata: dict[str, str] | None = None,
    image_path: Path | None = None,
    footer_image: Path | None = None,
) -> Path:
    """Create a synthetic multi-page PDF with an optional header/footer and image."""
    doc = pymupdf.open()
    for index in range(pages):
        page = doc.new_page()
        width = page.rect.width
        height = page.rect.height
        if header:
            page.insert_text((72, 40), header, fontsize=9)
        if footer:
            page.insert_text((72, height - 40), footer.format(n=index + 1), fontsize=9)
        if footer_image is not None:
            page.insert_image(
                pymupdf.Rect(20, height - 60, 160, height - 20),
                filename=str(footer_image),
            )
        page.insert_text((72, 120), f"{body} {index + 1}", fontsize=12)
        for line in range(6):
            page.insert_text(
                (72, 160 + line * 18),
                f"Line {line} of page {index + 1}.",
                fontsize=12,
            )
        if image_path is not None and index == 0:
            page.insert_image(pymupdf.Rect(72, 300, width - 72, 560), filename=str(image_path))
    if metadata:
        doc.set_metadata(metadata)
    doc.save(str(path))
    doc.close()
    return path


@pytest.fixture
def png_file(tmp_path: Path) -> Path:
    return make_png(tmp_path / "cover.png")


@pytest.fixture
def repeated_pdf(tmp_path: Path) -> Path:
    return make_pdf(tmp_path / "repeated.pdf")


@pytest.fixture
def page_number_pdf(tmp_path: Path) -> Path:
    return make_pdf(tmp_path / "numbers.pdf", header=None, footer="{n}")


@pytest.fixture
def clean_pdf_noise(tmp_path: Path) -> Path:
    return make_pdf(tmp_path / "clean.pdf", header=None, footer=None)


@pytest.fixture
def pdf_with_image(tmp_path: Path, png_file: Path) -> Path:
    return make_pdf(
        tmp_path / "illustrated.pdf",
        pages=2,
        header="The Book",
        footer="Confidential",
        image_path=png_file,
    )


@pytest.fixture
def docx_with_header_footer(tmp_path: Path) -> Path:
    doc = Document()
    doc.add_paragraph("Body paragraph one.")
    section = doc.sections[0]
    section.header.paragraphs[0].text = "Repeated header"
    section.footer.paragraphs[0].text = "Confidential"
    path = tmp_path / "noisy.docx"
    doc.save(str(path))
    return path


@pytest.fixture
def docx_with_image(tmp_path: Path, png_file: Path) -> Path:
    doc = Document()
    doc.add_paragraph("Before image.")
    doc.add_picture(str(png_file))
    doc.add_paragraph("After image.")
    path = tmp_path / "illustrated.docx"
    doc.save(str(path))
    return path


@pytest.fixture
def textured_png(tmp_path: Path) -> Path:
    return make_textured_png(tmp_path / "textured.png")


@pytest.fixture
def pdf_with_cover(tmp_path: Path, textured_png: Path) -> Path:
    return make_cover_pdf(tmp_path / "covered.pdf", textured_png)


def make_frame_table_docx(
    path: Path,
    *,
    first_cell: str = "",
    icon: Path | None = None,
    heading: str | None = None,
    body: str | None = "Cuerpo dentro del marco.",
    body_image: Path | None = None,
    nested_rows: int = 0,
    lead: bool = True,
) -> Path:
    """Create a DOCX whose content sits in a 1x2 pdf2docx frame table.

    The first cell mimics the margin banner/icon (empty by default); the second cell
    holds an optional `Heading 1`, a body paragraph, an image and/or a nested table.
    """
    document = Document()
    if lead:
        document.add_paragraph("Antes del marco.")
    table = document.add_table(rows=1, cols=2)
    first, second = table.rows[0].cells
    if first_cell:
        first.text = first_cell
    if icon is not None:
        first.paragraphs[0].add_run().add_picture(str(icon))
    if heading is not None:
        paragraph = second.paragraphs[0]
        paragraph.text = heading
        paragraph.style = "Heading 1"
        if body is not None:
            second.add_paragraph(body)
    elif body is not None:
        second.paragraphs[0].text = body
    if body_image is not None:
        second.add_paragraph().add_run().add_picture(str(body_image))
    if nested_rows:
        nested = second.add_table(rows=nested_rows, cols=2)
        for index, row in enumerate(nested.rows):
            row.cells[0].text = f"clave {index}"
            row.cells[1].text = f"valor {index}"
    document.save(str(path))
    return path


def make_synthetic_epub(
    path: Path,
    *,
    chapters: list[tuple[str, str]],
    nav_titles: list[str] | None = None,
    images: dict[str, bytes] | None = None,
    cover: str | None = None,
    cover_in_chapter: bool = False,
) -> Path:
    """Write a minimal EPUB 3 for metric tests (nav, spine, chapters, images)."""
    images = dict(images or {})
    titles = list(nav_titles if nav_titles is not None else [t for t, _ in chapters])
    chapter_files = [f"chapter_{index:04d}.xhtml" for index in range(len(chapters))]

    nav_items = "".join(
        f'<li><a href="{chapter_files[min(index, len(chapters) - 1)]}">{title}</a></li>'
        for index, title in enumerate(titles)
    )
    nav_xhtml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<html xmlns="http://www.w3.org/1999/xhtml" '
        'xmlns:epub="http://www.idpf.org/2007/ops">'
        '<body><nav epub:type="toc" role="doc-toc"><ol>'
        f"{nav_items}"
        "</ol></nav></body></html>"
    )

    manifest_items = [
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
    ]
    spine_items: list[str] = []
    if cover is not None:
        manifest_items.append(
            '<item id="cover" href="cover.xhtml" media-type="application/xhtml+xml"/>'
        )
        manifest_items.append(
            f'<item id="cover-img" href="images/{cover}" media-type="image/png" '
            'properties="cover-image"/>'
        )
        spine_items.append('<itemref idref="cover"/>')
    spine_items.append('<itemref idref="nav"/>')

    chapter_docs: dict[str, str] = {}
    for index, (title, body) in enumerate(chapters):
        if cover_in_chapter and index == 0 and cover is not None:
            body = f'<img src="images/{cover}" alt=""/>' + body
        manifest_items.append(
            f'<item id="chapter_{index}" href="{chapter_files[index]}" '
            'media-type="application/xhtml+xml"/>'
        )
        spine_items.append(f'<itemref idref="chapter_{index}"/>')
        chapter_docs[chapter_files[index]] = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<html xmlns="http://www.w3.org/1999/xhtml"><body>'
            f"<h1>{title}</h1>{body}</body></html>"
        )

    for index, name in enumerate(sorted(images)):
        manifest_items.append(
            f'<item id="img_{index}" href="images/{name}" media-type="image/png"/>'
        )

    opf = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
        'unique-identifier="id">'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
        '<dc:identifier id="id">synthetic</dc:identifier>'
        "<dc:title>Synthetic</dc:title><dc:language>es</dc:language></metadata>"
        f"<manifest>{''.join(manifest_items)}</manifest>"
        f"<spine>{''.join(spine_items)}</spine></package>"
    )
    container = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0">'
        '<rootfiles><rootfile full-path="EPUB/content.opf" '
        'media-type="application/oebps-package+xml"/></rootfiles></container>'
    )

    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mimetype", "application/epub+zip")
        archive.writestr("META-INF/container.xml", container)
        archive.writestr("EPUB/content.opf", opf)
        archive.writestr("EPUB/nav.xhtml", nav_xhtml)
        if cover is not None:
            archive.writestr(
                "EPUB/cover.xhtml",
                '<?xml version="1.0" encoding="utf-8"?>'
                '<html xmlns="http://www.w3.org/1999/xhtml"><body>'
                f'<img src="images/{cover}" alt=""/></body></html>',
            )
        for name, content in chapter_docs.items():
            archive.writestr(f"EPUB/{name}", content)
        for name, data in images.items():
            archive.writestr(f"EPUB/images/{name}", data)
    return path
