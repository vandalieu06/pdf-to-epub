from __future__ import annotations

import zipfile
from pathlib import Path

from docx import Document
from ebooklib import epub

from pdf_to_epub.core.config import ConversionOptions
from pdf_to_epub.core.cover import CoverImage, external_cover
from pdf_to_epub.core.docx.images import extract_images
from pdf_to_epub.core.epub.builder import build_epub
from pdf_to_epub.core.epub.split import split_chapters
from pdf_to_epub.core.models import PdfMetadata


def _chapters_images_cover(docx_with_image: Path, *, skip_cover: bool = True):
    """Build chapters, images and the cover resolved from the first asset."""
    document = Document(str(docx_with_image))
    extraction = extract_images(document)
    cover: CoverImage | None = None
    if extraction.assets:
        asset = extraction.assets[0]
        cover = CoverImage(
            file_name=asset.file_name,
            data=asset.data,
            media_type=asset.media_type,
            source="asset",
            source_rel_id=asset.rel_id,
        )
        asset.is_cover = True
    skip = (
        {cover.source_rel_id}
        if skip_cover and cover and cover.source_rel_id
        else set()
    )
    chapters = split_chapters(
        document,
        extraction.assets,
        fallback_title="Book",
        skip_rel_ids=skip,
    )
    return chapters, extraction.assets, cover


def _first_spine_name(book: epub.EpubBook) -> str:
    first_id = book.spine[0][0]
    item = book.get_item_with_id(first_id)
    return item.get_name()


def _read_opf(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        opf_name = next(n for n in archive.namelist() if n.endswith(".opf"))
        return archive.read(opf_name).decode("utf-8")


def _read_member(path: Path, suffix: str) -> str:
    with zipfile.ZipFile(path) as archive:
        name = next(n for n in archive.namelist() if n.endswith(suffix))
        return archive.read(name).decode("utf-8")


def _body_references(path: Path, needle: str) -> dict[str, int]:
    with zipfile.ZipFile(path) as archive:
        return {
            name: archive.read(name).decode("utf-8").count(needle)
            for name in archive.namelist()
            if name.endswith(".xhtml") and not name.endswith("cover.xhtml")
        }


def test_build_and_reopen(tmp_path: Path, docx_with_image: Path) -> None:
    chapters, images, cover = _chapters_images_cover(docx_with_image)
    options = ConversionOptions(
        input_pdf=tmp_path / "in.pdf",
        output_epub=tmp_path / "out.epub",
    )
    output = build_epub(
        chapters, images, PdfMetadata(title="Title"), options, cover=cover
    )
    assert output.exists()

    book = epub.read_epub(str(output))
    assert book.get_metadata("DC", "title")[0][0] == "Title"
    item_names = {item.get_name() for item in book.get_items()}
    assert "images/img_0000.png" in item_names
    assert "style/default.css" in item_names


def test_cover_is_first_in_spine(tmp_path: Path, docx_with_image: Path) -> None:
    chapters, images, cover = _chapters_images_cover(docx_with_image)
    options = ConversionOptions(
        input_pdf=tmp_path / "in.pdf",
        output_epub=tmp_path / "covered.epub",
    )
    output = build_epub(
        chapters, images, PdfMetadata(title="T"), options, cover=cover
    )

    book = epub.read_epub(str(output))
    assert _first_spine_name(book) == "cover.xhtml"

    cover_raw = _read_member(output, "cover.xhtml")
    assert 'src="images/img_0000.png"' in cover_raw
    assert 'lang="es"' in cover_raw

    opf = _read_opf(output)
    assert 'properties="cover-image"' in opf
    assert 'name="cover"' in opf


def test_cover_not_referenced_in_body(tmp_path: Path, docx_with_image: Path) -> None:
    chapters, images, cover = _chapters_images_cover(docx_with_image)
    options = ConversionOptions(
        input_pdf=tmp_path / "in.pdf",
        output_epub=tmp_path / "dedup.epub",
    )
    output = build_epub(
        chapters, images, PdfMetadata(title="T"), options, cover=cover
    )

    references = _body_references(output, "img_0000")
    assert references
    for name, count in references.items():
        assert count == 0, f"{name} still references the cover"
    cover_raw = _read_member(output, "cover.xhtml")
    assert cover_raw.count("img_0000") == 1


def test_pdf_only_cover_keeps_the_body_images(
    tmp_path: Path, docx_with_image: Path, png_file: Path
) -> None:
    chapters, images, _cover = _chapters_images_cover(
        docx_with_image, skip_cover=False
    )
    options = ConversionOptions(
        input_pdf=tmp_path / "in.pdf",
        output_epub=tmp_path / "pdf-only.epub",
    )
    cover = CoverImage(
        file_name="images/cover_pdf.png",
        data=png_file.read_bytes(),
        media_type="image/png",
        source="pdf",
        page=1,
    )
    output = build_epub(
        chapters, images, PdfMetadata(title="T"), options, cover=cover
    )

    book = epub.read_epub(str(output))
    item_names = {item.get_name() for item in book.get_items()}
    assert "images/cover_pdf.png" in item_names
    assert "images/img_0000.png" in item_names
    references = _body_references(output, "img_0000")
    assert any(count > 0 for count in references.values())
    assert _first_spine_name(book) == "cover.xhtml"


def test_no_cover_keeps_the_first_image_in_the_body(
    tmp_path: Path, docx_with_image: Path
) -> None:
    _, images, _cover = _chapters_images_cover(docx_with_image)
    chapters = split_chapters(
        Document(str(docx_with_image)), images, fallback_title="Book"
    )
    options = ConversionOptions(
        input_pdf=tmp_path / "in.pdf",
        output_epub=tmp_path / "bare.epub",
    )

    output = build_epub(chapters, images, PdfMetadata(title="T"), options, cover=None)

    assert _read_member(output, "nav.xhtml")
    with zipfile.ZipFile(output) as archive:
        assert not any(name.endswith("cover.xhtml") for name in archive.namelist())
    references = _body_references(output, "img_0000")
    assert any(count > 0 for count in references.values())


def test_external_cover_is_first_in_spine(
    tmp_path: Path, png_file: Path, docx_with_image: Path
) -> None:
    chapters, images, _cover = _chapters_images_cover(
        docx_with_image, skip_cover=False
    )
    options = ConversionOptions(
        input_pdf=tmp_path / "in.pdf",
        output_epub=tmp_path / "covered.epub",
        cover=png_file,
        language="en",
    )
    output = build_epub(chapters, images, PdfMetadata(title="T"), options)

    book = epub.read_epub(str(output))
    item_names = {item.get_name() for item in book.get_items()}
    assert "images/cover.png" in item_names
    # The first internal image is no longer discarded by an external cover.
    assert "images/img_0000.png" in item_names
    first_id = book.spine[0][0]
    assert book.get_item_with_id(first_id).get_name() == "cover.xhtml"
    cover_raw = _read_member(output, "cover.xhtml")
    assert 'src="images/cover.png"' in cover_raw
    assert 'lang="en"' in cover_raw
    references = _body_references(output, "img_0000")
    assert any(count > 0 for count in references.values())


def test_external_cover_helper_copies_the_file(tmp_path: Path, png_file: Path) -> None:
    cover = external_cover(png_file)

    assert cover is not None
    assert cover.source == "external"
    assert cover.file_name == "images/cover.png"
    assert cover.data == png_file.read_bytes()


def test_front_matter_is_not_listed_in_the_toc(tmp_path: Path) -> None:
    from pdf_to_epub.core.models import Chapter

    chapters = [
        Chapter(
            title="Portada",
            html="<p>Portada</p>",
            file_name="chapter_0000.xhtml",
            order=0,
            in_toc=False,
        ),
        Chapter(
            title="Capítulo 1",
            html="<p>Cuerpo</p>",
            file_name="chapter_0001.xhtml",
            order=1,
        ),
    ]
    options = ConversionOptions(
        input_pdf=tmp_path / "in.pdf",
        output_epub=tmp_path / "out.epub",
    )
    output = build_epub(chapters, [], PdfMetadata(title="Title"), options)

    nav = _read_member(output, "nav.xhtml")
    assert "Capítulo 1" in nav
    assert 'href="chapter_0000.xhtml"' not in nav
