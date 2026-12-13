"""Shared text helpers used by the PDF and DOCX stages."""

from __future__ import annotations

import re
import unicodedata

_PAGE_NUMBER_RE = re.compile(
    r"^[\s\-–—.()\[\]]*[0-9ivxlcdm]{1,8}[\s\-–—.()\[\]]*$",
    re.IGNORECASE,
)
_BARE_VOLUME_RE = re.compile(
    r"^(?:volumen|volume|tomo|libro|book)\s+(?:\d+|[ivxlcdm]+)[.:]?$",
    re.IGNORECASE,
)
_LABEL_FIX_RE = re.compile(r"\b(capitulo|prologo|epilogo)\b", re.IGNORECASE)
_LABEL_FIXES = {
    "capitulo": "Capítulo",
    "prologo": "Prólogo",
    "epilogo": "Epílogo",
}
_CHAPTER_LABEL_RE = re.compile(
    r"^(cap[ií]tulo|chapter|cap)\s+(\d+|[ivxlcdm]+)\b(.*)$",
    re.IGNORECASE | re.DOTALL,
)
_BARE_CHAPTER_TITLE_RE = re.compile(
    r"^(?:cap[ií]tulo|chapter|cap\.?)\s+(?:\d+|[ivxlcdm]+)$",
    re.IGNORECASE,
)
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([:;,.!?])")
_SECTION_LABEL_RE = re.compile(
    r"^(pr[oó]logo|prologue|ep[ií]logo|epilogue|interludio|interlude|sinopsis"
    r"|personajes|cortes[ií]a|palabras\s+del\s+autor|historias?\s+cortas?\s+extra"
    r"|agradecimientos|afterword|foreword|extra\b)\b",
    re.IGNORECASE,
)
_SECTION_LABEL_SEPARATOR_RE = re.compile(r"^\s*[:|·–—.]")
_SECTION_LABEL_ORDINAL_RE = re.compile(r"^\s*\d{1,3}(?=$|\s|[:|·–—.])")


def normalize_text(text: str) -> str:
    """Collapse whitespace so slightly different blocks compare equal."""
    text = text.replace("\u0131", "i").replace("\u0130", "I")
    text = unicodedata.normalize("NFC", text)
    return " ".join(text.split()).strip()


def fold_text(text: str) -> str:
    """Return an accent-insensitive, case-folded copy used only for matching."""
    text = text.replace("\u0131", "i").replace("\u0130", "I")
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).casefold()


def squash_text(text: str) -> str:
    """Return a comparison key with only letters and digits, without accents."""
    return "".join(char for char in fold_text(text) if char.isalnum())


def is_page_number(text: str) -> bool:
    """Return True for strings that look like a bare page number."""
    return bool(_PAGE_NUMBER_RE.match(text.strip()))


def is_bare_volume_title(text: str) -> bool:
    """Return True for front-matter volume labels such as `Volumen 01`."""
    return bool(_BARE_VOLUME_RE.match(normalize_text(text)))


def is_section_label(text: str) -> bool:
    """Return True when `text` starts with a section label (`Personajes`, `Extra`…)."""
    return _SECTION_LABEL_RE.match(fold_text(text)) is not None


def label_kind(text: str) -> str | None:
    """Classify a section-label line as `bare` or `phrase`, or None if not a label.

    `Personajes`, `Extra 1` and `Extra: Kimberley…` are section labels; a label
    followed by a word without a separator (`Personajes principales…`) is the first
    line of a body paragraph that happens to start with one (specs 20 and 21).
    """
    folded = fold_text(text)
    match = _SECTION_LABEL_RE.match(folded)
    if match is None:
        return None
    rest = folded[match.end() :]
    if not rest.strip():
        return "bare"
    if _SECTION_LABEL_SEPARATOR_RE.match(rest) or _SECTION_LABEL_ORDINAL_RE.match(rest):
        return "bare"
    return "phrase"


def _fix_label(match: re.Match[str]) -> str:
    word = match.group(0)
    fixed = _LABEL_FIXES[word.casefold()]
    if word.isupper():
        return fixed.upper()
    if word[:1].isupper():
        return fixed
    return fixed.lower()


def _capitalize_first(text: str) -> str:
    for index, char in enumerate(text):
        if char.isalpha():
            return text[:index] + char.upper() + text[index + 1 :]
    return text


def _normalize_chapter_separator(text: str) -> str:
    match = _CHAPTER_LABEL_RE.match(text)
    if match is None:
        return text
    label, number, rest = match.groups()
    stripped = rest.strip()
    if not stripped:
        return f"{label} {number}"
    if stripped[0] in ":|.":
        return f"{label} {number}{rest}"
    if stripped[0] in "-–—":
        stripped = stripped[1:].strip()
        if not stripped:
            return f"{label} {number}"
        return f"{label} {number}: {stripped}"
    if stripped[0].islower():
        # `Capítulo 1 bis` / lowercase continuations are not subtitles.
        return f"{label} {number}{rest}"
    return f"{label} {number}: {stripped}"


def normalize_title(text: str) -> str:
    """Normalize a chapter title for display without changing its style.

    The function only fixes safe, deterministic artifacts: spacing, label spelling,
    a missing colon after the chapter number and a lowercase first letter. It keeps
    source styles such as `C1 - Título`, `Capítulo 1 | “…”` and existing colons.
    """
    normalized = normalize_text(text)
    if not normalized:
        return normalized
    normalized = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", normalized)
    normalized = _LABEL_FIX_RE.sub(_fix_label, normalized)
    normalized = _normalize_chapter_separator(normalized)
    if normalized.endswith(":"):
        without_colon = normalized[:-1].rstrip()
        if not any(char.isdigit() for char in normalized) or _BARE_CHAPTER_TITLE_RE.match(
            without_colon
        ):
            normalized = without_colon
    return _capitalize_first(normalized)


def _fragment_limit(max_fragments: int, paragraphs: list[str]) -> int:
    return max(0, min(max_fragments, len(paragraphs)))


def leading_title_fragment_count(
    title: str,
    paragraphs: list[str],
    *,
    max_fragments: int = 5,
    max_chars: int = 120,
) -> int:
    """Return how many leading paragraphs rebuild exactly the chapter title.

    Only short paragraphs are considered, so a body paragraph that starts with the
    title is never consumed. Fragments already present in the title (title split over
    several lines) are joined in order; symbol-only lines inside the title (for
    example `☆` or `】`) count as fragments too.
    """
    target = squash_text(title)
    if not target:
        return 0
    accumulated = ""
    consumed = 0
    limit = _fragment_limit(max_fragments, paragraphs)
    for text in paragraphs[:limit]:
        if len(text) > max_chars:
            break
        fragment = squash_text(text)
        if not fragment:
            if accumulated:
                consumed += 1
            continue
        candidate = accumulated + fragment
        if not target.startswith(candidate):
            break
        accumulated = candidate
        consumed += 1
        if accumulated == target:
            # Consume extra copies of the same title and trailing symbol-only lines.
            for extra in paragraphs[consumed : consumed + max_fragments]:
                if len(extra) > max_chars:
                    break
                extra_squash = squash_text(extra)
                if extra_squash == target or not extra_squash:
                    consumed += 1
                else:
                    break
            break
    if accumulated != target:
        return 0
    return consumed


def trailing_title_fragment_count(
    title: str,
    paragraphs: list[str],
    *,
    max_fragments: int = 5,
    max_chars: int = 120,
) -> int:
    """Return how many trailing paragraphs rebuild a suffix of `title`."""
    target = squash_text(title)
    if not target:
        return 0
    accumulated = ""
    consumed = 0
    limit = _fragment_limit(max_fragments, paragraphs)
    for text in reversed(paragraphs[-limit:] if limit else []):
        if len(text) > max_chars:
            break
        fragment = squash_text(text)
        if not fragment:
            continue
        candidate = fragment + accumulated
        if not target.endswith(candidate):
            break
        accumulated = candidate
        consumed += 1
        if accumulated == target:
            break
    return consumed if accumulated else 0
