"""Assemble the final EPUB 3 from cleaned chapters and embedded images."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from ebooklib import epub

from ..config import ConversionOptions
from ..cover import CoverImage, external_cover
from ..models import Chapter, ImageAsset, PdfMetadata
from .metadata import apply_metadata

_STYLE = """
body { font-family: serif; line-height: 1.5; margin: 1em; }
h1 { text-align: center; margin: 1.5em 0 1em; }
h2, h3, h4, h5, h6 { margin: 1.2em 0 0.5em; }
p { margin: 0 0 0.6em; text-indent: 1.2em; }
img { display: block; max-width: 100%; height: auto; margin: 1em auto; }
table { border-collapse: collapse; margin: 1em auto; }
td { border: 1px solid #999; padding: 0.3em 0.6em; }
.cover { margin: 0; padding: 0; text-align: center; }
.cover img { max-width: 100%; max-height: 100vh; margin: 0 auto; }
""".strip()


def build_epub(
    chapters: list[Chapter],
    images: list[ImageAsset],
    metadata: PdfMetadata,
    options: ConversionOptions,
    *,
    cover: CoverImage | None = None,
    progress: Callable[[str], None] | None = None,
) -> Path:
    """Build the EPUB and return its path.

    `cover` is the cover already resolved by the pipeline (asset, PDF-only image, page
    render or `--cover`). Without it the first image is **not** skipped: only the asset
    that actually is the cover leaves the body.
    """
    if progress:
        progress("Building EPUB")

    book = epub.EpubBook()
    apply_metadata(book, metadata, options)

    style = epub.EpubItem(
        uid="style_default",
        file_name="style/default.css",
        media_type="text/css",
        content=_STYLE,
    )
    book.add_item(style)

    cover_image = cover if cover is not None else external_cover(options.cover)
    cover_file = cover_image.file_name if cover_image is not None else None
    cover_page: epub.EpubHtml | None = None
    if cover_image is not None:
        book.set_cover(cover_image.file_name, cover_image.data, create_page=False)
        cover_page = epub.EpubHtml(
            uid="cover",
            title="Portada",
            file_name="cover.xhtml",
            lang=options.language or "es",
        )
        cover_page.content = (
            f'<div class="cover"><img src="{cover_image.file_name}" alt="Portada"/></div>'
        )
        cover_page.add_item(style)
        book.add_item(cover_page)

    for asset in images:
        if cover_image is not None and cover_image.source_rel_id == asset.rel_id:
            asset.is_cover = True
            continue
        if cover_file is not None and asset.file_name == cover_file:
            continue
        book.add_item(
            epub.EpubImage(
                uid=asset.uid,
                file_name=asset.file_name,
                media_type=asset.media_type,
                content=asset.data,
            )
        )

    spine: list[object] = []
    if cover_page is not None:
        spine.append(cover_page)
    spine.append("nav")

    toc: list[epub.EpubHtml] = []
    for chapter in chapters:
        item = epub.EpubHtml(
            title=chapter.title,
            file_name=chapter.file_name,
            lang=options.language or "es",
        )
        item.content = chapter.html
        item.add_item(style)
        book.add_item(item)
        spine.append(item)
        if chapter.in_toc:
            toc.append(item)

    book.toc = tuple(toc)
    book.spine = spine
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())

    output = options.resolved_output()
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_name(output.name + ".tmp")
    epub.write_epub(str(temp), book)
    os.replace(temp, output)
    return output
