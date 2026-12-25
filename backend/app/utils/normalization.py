"""Single source of truth for query/prefix normalization and validation.

The read path (``/suggest``), the write path (``/search``), cache-key
construction and cache invalidation must all agree on how text is normalized,
otherwise rows written by one path are unreachable from the other.
"""
from __future__ import annotations

import unicodedata


# Invisible characters that make two different strings look identical: soft hyphen, zero-width space, word joiner,
# BOM and the bidirectional controls. ZWJ/ZWNJ (U+200C/D) are kept, several scripts and emoji need them.
_INVISIBLE = dict.fromkeys(
    [0x00AD, 0x061C, 0x200B, 0x200E, 0x200F, 0x2060, 0xFEFF, *range(0x202A, 0x202F), *range(0x2066, 0x206A)]
)


class EmptyText(ValueError):
    """Input is empty / whitespace-only after normalization."""


def normalize_text(raw: str) -> str:
    """Drop invisible characters, NFC-normalize, lower-case, trim and collapse internal whitespace."""
    lowered = unicodedata.normalize("NFC", raw.translate(_INVISIBLE)).lower()
    # NFC again: a lower-case letter can have a composed form its upper-case letter lacks (H + U+0331 -> U+1E96)
    return " ".join(unicodedata.normalize("NFC", lowered).split())


def validate_text(raw: str, max_length: int, *, what: str = "q") -> str:
    """Normalize ``raw`` and reject anything that cannot be stored or matched safely.

    Raises ``ValueError`` (message is safe to return to clients) for:
    empty/whitespace-only input, over-long input, control characters
    (PostgreSQL ``text`` cannot hold NUL) and lone surrogates (not UTF-8 encodable).
    """
    text = normalize_text(raw)
    if not text:
        raise EmptyText(f"{what} is required")
    if len(text) > max_length:
        raise ValueError(f"{what} is too long")
    for ch in text:
        if unicodedata.category(ch) == "Cc":
            raise ValueError(f"{what} contains control characters")
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError(f"{what} contains invalid characters") from None
    return text


def suggestion_cache_key(normalized_prefix: str) -> str:
    """Cache key for a *normalized* prefix. Used by reads, invalidation and debug tooling."""
    return f"suggestion:{normalized_prefix}"


def escape_like(prefix: str) -> str:
    """Escape LIKE metacharacters so user input is matched literally (use with ESCAPE '\\')."""
    return prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
