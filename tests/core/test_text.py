"""Tests for shared text normalization and title fragment helpers."""

from __future__ import annotations

from pdf_to_epub.core.text import (
    is_bare_volume_title,
    leading_title_fragment_count,
    normalize_title,
    trailing_title_fragment_count,
)


def test_normalize_title_capitalizes_and_fixes_labels() -> None:
    assert normalize_title("epílogo") == "Epílogo"
    assert normalize_title("«capítulo 1» el niño") == "«Capítulo 1» el niño"
    assert normalize_title("Capitulo IX: Algo") == "Capítulo IX: Algo"
    assert normalize_title("Prologo") == "Prólogo"
    assert normalize_title("Epilogo") == "Epílogo"


def test_normalize_title_inserts_a_missing_separator() -> None:
    assert (
        normalize_title("Capítulo 397 De regreso al Gran Continente Marino")
        == "Capítulo 397: De regreso al Gran Continente Marino"
    )
    assert (
        normalize_title("Capítulo 55 Sociedad Cielo y Tierra.")
        == "Capítulo 55: Sociedad Cielo y Tierra."
    )
    assert normalize_title("Capítulo 3 - Experto/Experto") == "Capítulo 3: Experto/Experto"


def test_normalize_title_keeps_source_styles() -> None:
    assert normalize_title("C1 - El Hombre Que Cayó Del Cielo") == (
        "C1 - El Hombre Que Cayó Del Cielo"
    )
    assert normalize_title("Capítulo 1 | “La mazmorra”") == (
        "Capítulo 1 | “La mazmorra”"
    )
    assert normalize_title("Capítulo 1: El niño") == "Capítulo 1: El niño"
    assert normalize_title("Capítulo 1 bis") == "Capítulo 1 bis"
    assert normalize_title("Sinopsis :") == "Sinopsis"


def test_is_bare_volume_title() -> None:
    assert is_bare_volume_title("Volumen 01")
    assert is_bare_volume_title("volume 2")
    assert is_bare_volume_title("Tomo I")
    assert not is_bare_volume_title("Volumen 1: El inicio")
    assert not is_bare_volume_title("Capítulo 1")


def test_leading_title_fragments_rebuild_a_wrapped_title() -> None:
    paragraphs = [
        "Armamento de la",
        "Cruzada de Trincheras",
        "Después de ocho siglos…",
    ]
    assert (
        leading_title_fragment_count(
            "Armamento de la Cruzada de Trincheras", paragraphs
        )
        == 2
    )
    assert leading_title_fragment_count("Capítulo 55", ["Capítulo 55", "Otro"]) == 1
    assert leading_title_fragment_count("Capítulo 55", ["Capítulo 550", "Otro"]) == 0


def test_trailing_title_fragments_rebuild_the_next_title() -> None:
    paragraphs = ["Texto final.", "El Principado de", "Nueva Antioquía"]
    assert (
        trailing_title_fragment_count(
            "El Principado de Nueva Antioquía", paragraphs
        )
        == 2
    )
    assert trailing_title_fragment_count("Otra cosa", ["Texto final."]) == 0


def test_leading_fragments_count_symbol_only_lines() -> None:
    paragraphs = [
        "【Contenido Extra Exclusivo BOOK",
        "☆",
        "WALKER",
        "】",
        "Cuando yo era estudiante…",
    ]
    assert (
        leading_title_fragment_count(
            "【 Contenido Extra Exclusivo BOOK ☆ WALKER 】", paragraphs
        )
        == 4
    )


def test_normalize_title_strips_a_bare_chapter_colon() -> None:
    assert normalize_title("Capítulo 826:") == "Capítulo 826"
    assert normalize_title("Capítulo 826 :") == "Capítulo 826"
    assert normalize_title("Capítulo 826: Algo") == "Capítulo 826: Algo"
