"""Deterministic Unicode text normalization and script detection for LAABH search."""

from __future__ import annotations

import re
import unicodedata

TEXT_VERSION = "laabh-passage-v1"
LOCAL_SEARCH_LABEL = "local keyword search"
LOCAL_MODEL_ID = "local-keyword-v1"

_NUMERIC_COMMA_RE = re.compile(r"(?<=\d),(?=\d)")

_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "have",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "to",
        "was",
        "were",
        "with",
        "और",
        "का",
        "की",
        "के",
        "को",
        "पर",
        "में",
        "से",
        "है",
        "हैं",
        "एक",
    }
)

_ASCII_WORD_RE = re.compile(r"^[a-z]+$")
_NON_PLURAL_ASCII_SUFFIXES: tuple[str, ...] = ("ss", "us", "is", "as", "os")


def _is_token_char(ch: str) -> bool:
    """Keep Unicode letters (L), combining marks (M), and numbers (N)."""
    return unicodedata.category(ch)[0] in ("L", "M", "N")


def _normalize_ascii_token(token: str) -> str:
    if len(token) > 3 and _ASCII_WORD_RE.match(token):
        if token.endswith("ies") and len(token) > 4:
            return token[:-3] + "y"
        if token.endswith("s") and not token.endswith(_NON_PLURAL_ASCII_SUFFIXES):
            return token[:-1]
    return token


def normalize_tokens(text: str) -> list[str]:
    """Normalize multilingual UTF-8 text into deterministic keyword tokens.

    Preserves Unicode combining marks (such as Devanagari and Gujarati matras)
    alongside base letters and digits while stripping punctuation and stopwords.
    """
    normalized = unicodedata.normalize("NFKC", text).casefold()
    normalized = _NUMERIC_COMMA_RE.sub("", normalized)

    raw_tokens: list[str] = []
    current: list[str] = []
    for ch in normalized:
        if _is_token_char(ch):
            current.append(ch)
        elif current:
            raw_tokens.append("".join(current))
            current.clear()
    if current:
        raw_tokens.append("".join(current))

    tokens: list[str] = []
    for tok in raw_tokens:
        if not tok or tok in _STOPWORDS:
            continue
        cleaned = _normalize_ascii_token(tok)
        if cleaned and cleaned not in _STOPWORDS:
            tokens.append(cleaned)
    return tokens


def detect_script_language(text: str) -> str:
    """Detect primary language script tag for unlabelled scheme text fields."""
    for ch in text:
        code = ord(ch)
        if 0x0900 <= code <= 0x097F:
            return "hi"
        if 0x0A80 <= code <= 0x0AFF:
            return "gu"
        if 0x0980 <= code <= 0x09FF:
            return "bn"
        if 0x0B80 <= code <= 0x0BFF:
            return "ta"
        if 0x0C00 <= code <= 0x0C7F:
            return "te"
        if 0x0C80 <= code <= 0x0CFF:
            return "kn"
        if 0x0D00 <= code <= 0x0D7F:
            return "ml"
    return "en"
