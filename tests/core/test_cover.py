from __future__ import annotations

from pathlib import Path

from pdf_to_epub.core.cover import (
    CoverImage,
    candidates_from_assets,
    candidates_from_pdf_images,
    external_cover,
    is_cover_candidate,
    resolve_cover,
    select_candidate,
)
from pdf_to_epub.core.models import ImageAsset
from pdf_to_epub.core.pdf.images import PdfImage
from tests.conftest import make_textured_png, make_title_page_pdf

PAGE_SIZE = (612.0, 792.0)
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _pdf_image(
    width: int,
    height: int,
    *,
    page: int = 1,
    area: float = 1.0,
    gray_std: float = 60.0,
    occurrences: int = 1,
    text_chars: int = 0,
    title_size: float = 0.0,
    margin_repeat: bool = False,
    digest: str | None = None,
    data: bytes = PNG_MAGIC + b"cover",
) -> PdfImage:
    """Build a PDF image with the displayed box that yields `area` on a letter page."""
    page_width, page_height = PAGE_SIZE
    aspect = height / width
    box_width = (area * page_width * page_height / aspect) ** 0.5
    box_height = box_width * aspect
    return PdfImage(
        xref=1,
        media_type="image/png",
        data=data,
        width=width,
        height=height,
        digest=digest or f"{width}x{height}@{page}:{area}",
        is_margin_repeat=margin_repeat,
        placements=occurrences,
        first_page=page,
        first_bbox=(0.0, 0.0, box_width, box_height),
        first_page_size=PAGE_SIZE,
        first_page_text_chars=text_chars,
        first_page_title_size=title_size,
        gray_std=gray_std,
    )


def _asset(image: PdfImage, *, rel_id: str = "rId9") -> ImageAsset:
    return ImageAsset(
        uid="img_0000",
        file_name="images/img_0000.png",
        media_type=image.media_type,
        data=image.data,
        width=float(image.width),
        height=float(image.height),
        rel_id=rel_id,
        pdf_image=image,
    )


def test_page_one_portrait_image_wins() -> None:
    page_one = _pdf_image(1270, 1800, page=1)
    page_two = _pdf_image(1270, 1800, page=2)
    interior = _pdf_image(1005, 594, page=9)

    candidates = candidates_from_pdf_images([page_one, page_two, interior])
    best = select_candidate(candidates)

    assert best is not None
    assert best.page == 1
    assert best.file_name == "images/cover_pdf.png"


def test_strip_aspect_is_rejected() -> None:
    strip = _pdf_image(1260, 112, page=1)
    assert select_candidate(candidates_from_pdf_images([strip])) is None


def test_small_page_area_is_rejected() -> None:
    banner = _pdf_image(1223, 303, page=2, area=0.109)
    assert select_candidate(candidates_from_pdf_images([banner])) is None


def test_uniform_image_is_rejected() -> None:
    uniform = _pdf_image(1270, 1800, page=1, gray_std=0.0)
    assert select_candidate(candidates_from_pdf_images([uniform])) is None


def test_repeated_image_is_rejected() -> None:
    banner = _pdf_image(1713, 2421, page=1, occurrences=5)
    assert select_candidate(candidates_from_pdf_images([banner])) is None
    assert is_cover_candidate(candidates_from_pdf_images([banner])[0]) is False


def test_small_short_side_is_rejected() -> None:
    tiny = _pdf_image(300, 420, page=1)
    assert select_candidate(candidates_from_pdf_images([tiny])) is None


def test_margin_repeat_image_is_not_a_candidate() -> None:
    logo = _pdf_image(800, 1200, page=1, margin_repeat=True)
    assert candidates_from_pdf_images([logo]) == []


def test_pdf_only_cover_has_no_rel_id() -> None:
    image = _pdf_image(1270, 1800, page=1)

    cover = resolve_cover(pdf_images=[image])

    assert cover is not None
    assert cover.source == "pdf"
    assert cover.source_rel_id is None
    assert cover.file_name == "images/cover_pdf.png"


def test_asset_cover_keeps_its_rel_id() -> None:
    image = _pdf_image(1270, 1800, page=1)
    asset = _asset(image)

    cover = resolve_cover(assets=[asset], pdf_images=[image])

    assert cover is not None
    assert cover.source == "asset"
    assert cover.source_rel_id == "rId9"
    assert len(candidates_from_assets([asset])) == 1


def test_pdf_image_already_in_the_docx_is_not_used_twice() -> None:
    image = _pdf_image(1270, 1800, page=1)
    asset = _asset(image)

    candidates = candidates_from_pdf_images([image], used_digests=[image.digest])

    assert candidates == []
    assert len(candidates_from_assets([asset])) == 1


def test_render_fallback_for_typographic_title_page(tmp_path: Path) -> None:
    pdf = make_title_page_pdf(tmp_path / "title.pdf", font_size=72)

    cover = resolve_cover(pdf_path=pdf)

    assert cover is not None
    assert cover.source == "render"
    assert cover.file_name == "images/cover_render.png"
    assert cover.data.startswith(PNG_MAGIC)


def test_small_title_page_gets_no_cover(tmp_path: Path) -> None:
    pdf = make_title_page_pdf(tmp_path / "text.pdf", font_size=24)

    assert resolve_cover(pdf_path=pdf) is None


def test_text_heavy_title_page_gets_no_cover(tmp_path: Path) -> None:
    # 30 lines + the title lines take the page well over the 700 character limit.
    pdf = make_title_page_pdf(tmp_path / "long.pdf", font_size=72, body_lines=30)

    assert resolve_cover(pdf_path=pdf) is None


def test_external_cover_wins_and_ignores_inner_images(tmp_path: Path) -> None:
    texture = make_textured_png(tmp_path / "cover.png")
    image = _pdf_image(1270, 1800, page=1)
    asset = _asset(image)

    assert external_cover(None) is None
    assert external_cover(tmp_path / "missing.png") is None

    cover = resolve_cover(
        assets=[asset], pdf_images=[image], external=texture
    )

    assert cover is not None
    assert cover.source == "external"
    assert cover.source_rel_id is None
    assert cover.file_name == "images/cover.png"
    assert isinstance(cover, CoverImage)


# --- Spec 23: near-equal scores go to the earliest page ----------------------


def test_negligible_score_gap_goes_to_the_earlier_page() -> None:
    page_one = _pdf_image(1270, 1800, page=1, area=0.9972)
    page_two = _pdf_image(1270, 1800, page=2, area=1.0)

    best = select_candidate(candidates_from_pdf_images([page_one, page_two]))

    assert best is not None
    assert best.page == 1


def test_score_gap_above_the_tolerance_keeps_the_best_score() -> None:
    page_one = _pdf_image(1270, 1800, page=1, area=0.72)
    page_two = _pdf_image(1270, 1800, page=2, area=0.876)

    best = select_candidate(candidates_from_pdf_images([page_one, page_two]))

    assert best is not None
    assert best.page == 2


def test_single_candidate_is_unchanged() -> None:
    page_two = _pdf_image(1270, 1800, page=2)

    best = select_candidate(candidates_from_pdf_images([page_two]))

    assert best is not None
    assert best.page == 2


def test_exact_tie_on_the_same_page_uses_the_file_name() -> None:
    first = _asset(_pdf_image(1270, 1800, page=2, digest="first"))
    second = _asset(_pdf_image(1270, 1800, page=2, digest="second"))
    second.file_name = "images/img_0001.png"

    best = select_candidate(candidates_from_assets([first, second]))

    assert best is not None
    assert best.file_name == "images/img_0000.png"


def test_invalid_first_page_is_skipped() -> None:
    page_one = _pdf_image(1270, 1800, page=1, gray_std=0.0)
    page_two = _pdf_image(1270, 1800, page=2)

    best = select_candidate(candidates_from_pdf_images([page_one, page_two]))

    assert best is not None
    assert best.page == 2


# --- Spec 24: render page 1 when its embedded cover is too small -------------


def _small_title_pdf(tmp_path: Path, *, body_lines: int = 0) -> Path:
    return make_title_page_pdf(
        tmp_path / "small-title.pdf", font_size=24, body_lines=body_lines
    )


def test_low_resolution_page_one_cover_is_rendered(tmp_path: Path) -> None:
    pdf = _small_title_pdf(tmp_path)
    image = _pdf_image(300, 400, page=1, area=1.0, text_chars=9)

    cover = resolve_cover(pdf_images=[image], pdf_path=pdf)

    assert cover is not None
    assert cover.source == "render"
    assert cover.file_name == "images/cover_render.png"
    assert cover.data.startswith(PNG_MAGIC)


def test_page_one_without_images_gets_no_cover(tmp_path: Path) -> None:
    pdf = _small_title_pdf(tmp_path)

    assert resolve_cover(pdf_images=[], pdf_path=pdf) is None


def test_small_image_not_filling_the_page_gets_no_cover(tmp_path: Path) -> None:
    pdf = _small_title_pdf(tmp_path)
    image = _pdf_image(300, 400, page=1, area=0.5)

    assert resolve_cover(pdf_images=[image], pdf_path=pdf) is None


def test_low_resolution_cover_with_long_text_gets_no_cover(tmp_path: Path) -> None:
    pdf = _small_title_pdf(tmp_path, body_lines=30)
    image = _pdf_image(300, 400, page=1, area=1.0)

    assert resolve_cover(pdf_images=[image], pdf_path=pdf) is None


def test_typographic_title_page_still_renders(tmp_path: Path) -> None:
    pdf = make_title_page_pdf(tmp_path / "title-page.pdf", font_size=72)

    cover = resolve_cover(pdf_images=[], pdf_path=pdf)

    assert cover is not None
    assert cover.source == "render"
    assert cover.file_name == "images/cover_render.png"


def test_valid_candidate_wins_over_the_render(tmp_path: Path) -> None:
    pdf = _small_title_pdf(tmp_path)
    image = _pdf_image(1270, 1800, page=1)

    cover = resolve_cover(pdf_images=[image], pdf_path=pdf)

    assert cover is not None
    assert cover.source == "pdf"
    assert cover.file_name == "images/cover_pdf.png"
    assert cover.data != b""
