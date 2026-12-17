"""Deterministic expense-intent parser for English, Hindi, Hinglish, and mixed-script queries.

Uses a reviewed phrase list and deterministic negation/conjunction/context rules.
Broad college-fees requests are intentionally treated as ambiguous so the guided
interface asks the user to clarify tuition vs. living costs vs. both.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import Enum
from typing import Literal

_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u0900-\u097f]+")
_CLAUSE_SPLIT_RE = re.compile(r"[,;|।]+|\b(?:lekin|magar|par|but)\b|लेकिन|मगर")


class ExpenseIntent(str, Enum):
    """Normalized expense-intent classification."""

    TUITION = "tuition"
    ACCOMMODATION = "accommodation"
    COMBINED = "combined"
    UNSURE = "unsure"
    AMBIGUOUS = "ambiguous"
    NONE = "none"


PhraseRole = Literal[
    "tuition",
    "living",
    "combined",
    "broad_fees",
    "restriction",
    "negation_pre",
    "negation_post",
    "conjunction",
    "contextual_both",
    "unsure",
]


@dataclass(frozen=True)
class PhraseEntry:
    """Reviewed multilingual phrase entry for deterministic matching."""

    phrase: str
    language: Literal["en", "hi", "hi-Latn"]
    role: PhraseRole


# Reviewed phrase inventory covering English, Hindi (Devanagari), and Hinglish.
# Mixed-script inputs work naturally because every clause is tokenized across both
# Latin and Devanagari scripts and matched against this unified table.
REVIEWED_PHRASE_LIST: tuple[PhraseEntry, ...] = (
    # --- Explicit tuition phrases ---
    PhraseEntry("tuition fee", "en", "tuition"),
    PhraseEntry("tuition fees", "en", "tuition"),
    PhraseEntry("tuition", "en", "tuition"),
    PhraseEntry("tution", "hi-Latn", "tuition"),
    PhraseEntry("exam fee", "en", "tuition"),
    PhraseEntry("exam fees", "en", "tuition"),
    PhraseEntry("academic fee", "en", "tuition"),
    PhraseEntry("academic fees", "en", "tuition"),
    PhraseEntry("course fee", "en", "tuition"),
    PhraseEntry("course fees", "en", "tuition"),
    PhraseEntry("semester fee", "en", "tuition"),
    PhraseEntry("semester fees", "en", "tuition"),
    PhraseEntry("admission fee", "en", "tuition"),
    PhraseEntry("coaching fee", "en", "tuition"),
    PhraseEntry("coaching stipend", "en", "tuition"),
    PhraseEntry("ट्यूशन फीस", "hi", "tuition"),
    PhraseEntry("ट्यूशन शुल्क", "hi", "tuition"),
    PhraseEntry("ट्यूशन", "hi", "tuition"),
    PhraseEntry("परीक्षा शुल्क", "hi", "tuition"),
    PhraseEntry("शिक्षण शुल्क", "hi", "tuition"),
    PhraseEntry("पढ़ाई की फीस", "hi", "tuition"),
    PhraseEntry("कोचिंग फीस", "hi", "tuition"),
    PhraseEntry("tuition ki fees", "hi-Latn", "tuition"),
    PhraseEntry("padhai ki fees", "hi-Latn", "tuition"),
    # --- Broad / ambiguous fees phrases ---
    PhraseEntry("college expenses", "en", "broad_fees"),
    PhraseEntry("college costs", "en", "broad_fees"),
    PhraseEntry("student expenses", "en", "broad_fees"),
    PhraseEntry("education expenses", "en", "broad_fees"),
    PhraseEntry("costs of studying", "en", "broad_fees"),
    PhraseEntry("कॉलेज का खर्च", "hi", "broad_fees"),
    PhraseEntry("पढ़ाई का खर्च", "hi", "broad_fees"),
    PhraseEntry("college ka kharch", "hi-Latn", "broad_fees"),
    PhraseEntry("college ka kharcha", "hi-Latn", "broad_fees"),
    PhraseEntry("padhai ka kharch", "hi-Latn", "broad_fees"),
    PhraseEntry("padhai ka kharcha", "hi-Latn", "broad_fees"),
    PhraseEntry("college ki fees", "hi-Latn", "broad_fees"),
    PhraseEntry("clg ki fees", "hi-Latn", "broad_fees"),
    PhraseEntry("clg fees", "hi-Latn", "broad_fees"),
    PhraseEntry("college fees", "en", "broad_fees"),
    PhraseEntry("college fee", "en", "broad_fees"),
    PhraseEntry("school fees", "en", "broad_fees"),
    PhraseEntry("fees", "en", "broad_fees"),
    PhraseEntry("fee", "en", "broad_fees"),
    PhraseEntry("कॉलेज की फीस", "hi", "broad_fees"),
    PhraseEntry("कॉलेज फीस", "hi", "broad_fees"),
    PhraseEntry("फीस", "hi", "broad_fees"),
    PhraseEntry("फ़ीस", "hi", "broad_fees"),
    PhraseEntry("शुल्क", "hi", "broad_fees"),
    # --- Living costs / hostel / PG / rent phrases ---
    PhraseEntry("living cost", "en", "living"),
    PhraseEntry("living costs", "en", "living"),
    PhraseEntry("living expense", "en", "living"),
    PhraseEntry("living expenses", "en", "living"),
    PhraseEntry("accommodation", "en", "living"),
    PhraseEntry("hostel", "en", "living"),
    PhraseEntry("hostel fee", "en", "living"),
    PhraseEntry("hostel fees", "en", "living"),
    PhraseEntry("hostel rent", "en", "living"),
    PhraseEntry("public hostel", "en", "living"),
    PhraseEntry("private hostel", "en", "living"),
    PhraseEntry("pg", "en", "living"),
    PhraseEntry("paying guest", "en", "living"),
    PhraseEntry("room rent", "en", "living"),
    PhraseEntry("rent", "en", "living"),
    PhraseEntry("mess", "en", "living"),
    PhraseEntry("mess fee", "en", "living"),
    PhraseEntry("lodging", "en", "living"),
    PhraseEntry("boarding", "en", "living"),
    PhraseEntry("pg ka rent", "hi-Latn", "living"),
    PhraseEntry("hostel ki fees", "hi-Latn", "living"),
    PhraseEntry("हॉस्टल की फीस", "hi", "living"),
    PhraseEntry("छात्रावास शुल्क", "hi", "living"),
    PhraseEntry("hostel ka kharch", "hi-Latn", "living"),
    PhraseEntry("hostel ka kharcha", "hi-Latn", "living"),
    PhraseEntry("rehne ka kharch", "hi-Latn", "living"),
    PhraseEntry("kiraya", "hi-Latn", "living"),
    PhraseEntry("kiraye", "hi-Latn", "living"),
    PhraseEntry("rehne", "hi-Latn", "living"),
    PhraseEntry("awas", "hi-Latn", "living"),
    PhraseEntry("aawas", "hi-Latn", "living"),
    PhraseEntry("हॉस्टल", "hi", "living"),
    PhraseEntry("छात्रावास", "hi", "living"),
    PhraseEntry("आवास", "hi", "living"),
    PhraseEntry("पीजी", "hi", "living"),
    PhraseEntry("किराया", "hi", "living"),
    PhraseEntry("किराए", "hi", "living"),
    PhraseEntry("रहने का खर्च", "hi", "living"),
    PhraseEntry("रहने", "hi", "living"),
    PhraseEntry("मेस", "hi", "living"),
    PhraseEntry("कमरे का किराया", "hi", "living"),
    # --- Explicit combined phrases ---
    PhraseEntry("combined", "en", "combined"),
    PhraseEntry("combined tuition and accommodation", "en", "combined"),
    PhraseEntry("tuition and hostel", "en", "combined"),
    PhraseEntry("tuition and accommodation", "en", "combined"),
    PhraseEntry("tuition aur hostel", "hi-Latn", "combined"),
    PhraseEntry("tuition aur hostel dono", "hi-Latn", "combined"),
    PhraseEntry("ट्यूशन और आवास दोनों", "hi", "combined"),
    PhraseEntry("ट्यूशन और छात्रावास दोनों", "hi", "combined"),
    PhraseEntry("संयुक्त अनुदान", "hi", "combined"),
    # --- Restriction markers (narrowing broad fees to tuition-only or living-only) ---
    PhraseEntry("only", "en", "restriction"),
    PhraseEntry("just", "en", "restriction"),
    PhraseEntry("solely", "en", "restriction"),
    PhraseEntry("exclusively", "en", "restriction"),
    PhraseEntry("sirf", "hi-Latn", "restriction"),
    PhraseEntry("bas", "hi-Latn", "restriction"),
    PhraseEntry("keval", "hi-Latn", "restriction"),
    PhraseEntry("kewal", "hi-Latn", "restriction"),
    PhraseEntry("सिर्फ", "hi", "restriction"),
    PhraseEntry("केवल", "hi", "restriction"),
    PhraseEntry("बस", "hi", "restriction"),
    PhraseEntry("मात्र", "hi", "restriction"),
    # --- Negation markers ---
    PhraseEntry("no", "en", "negation_pre"),
    PhraseEntry("not", "en", "negation_pre"),
    PhraseEntry("without", "en", "negation_pre"),
    PhraseEntry("excluding", "en", "negation_pre"),
    PhraseEntry("bina", "hi-Latn", "negation_pre"),
    PhraseEntry("बिना", "hi", "negation_pre"),
    PhraseEntry("nahi", "hi-Latn", "negation_post"),
    PhraseEntry("nahin", "hi-Latn", "negation_post"),
    PhraseEntry("chhodkar", "hi-Latn", "negation_post"),
    PhraseEntry("mat", "hi-Latn", "negation_post"),
    PhraseEntry("नहीं", "hi", "negation_post"),
    PhraseEntry("छोड़कर", "hi", "negation_post"),
    PhraseEntry("मत", "hi", "negation_post"),
    # --- Conjunction markers ---
    PhraseEntry("and", "en", "conjunction"),
    PhraseEntry("plus", "en", "conjunction"),
    PhraseEntry("aur", "hi-Latn", "conjunction"),
    PhraseEntry("evam", "hi-Latn", "conjunction"),
    PhraseEntry("tatha", "hi-Latn", "conjunction"),
    PhraseEntry("और", "hi", "conjunction"),
    PhraseEntry("एवं", "hi", "conjunction"),
    PhraseEntry("तथा", "hi", "conjunction"),
    # --- Contextual "both" (ONLY valid in the context of expense_type question) ---
    PhraseEntry("both", "en", "contextual_both"),
    PhraseEntry("both of them", "en", "contextual_both"),
    PhraseEntry("dono", "hi-Latn", "contextual_both"),
    PhraseEntry("dono chahiye", "hi-Latn", "contextual_both"),
    PhraseEntry("दोनों", "hi", "contextual_both"),
    PhraseEntry("दोनों चाहिए", "hi", "contextual_both"),
    # --- Explicit unsure ---
    PhraseEntry("unsure", "en", "unsure"),
    PhraseEntry("not sure", "en", "unsure"),
    PhraseEntry("dont know", "en", "unsure"),
    PhraseEntry("don't know", "en", "unsure"),
    PhraseEntry("uncertain", "en", "unsure"),
    PhraseEntry("pata nahi", "hi-Latn", "unsure"),
    PhraseEntry("maloom nahi", "hi-Latn", "unsure"),
    PhraseEntry("tay nahi", "hi-Latn", "unsure"),
    PhraseEntry("samajh nahi", "hi-Latn", "unsure"),
    PhraseEntry("पता नहीं", "hi", "unsure"),
    PhraseEntry("मालूम नहीं", "hi", "unsure"),
    PhraseEntry("तय नहीं", "hi", "unsure"),
    PhraseEntry("अनिश्चित", "hi", "unsure"),
)


def _tokenize(text: str) -> tuple[str, ...]:
    normalized = unicodedata.normalize("NFKC", text).lower()
    return tuple(_TOKEN_RE.findall(normalized))


# Pre-tokenize reviewed phrase entries longest-first for deterministic matching.
_PHRASES_BY_ROLE: dict[PhraseRole, tuple[tuple[str, tuple[str, ...]], ...]] = {}
for _role in (
    "tuition",
    "living",
    "combined",
    "broad_fees",
    "restriction",
    "negation_pre",
    "negation_post",
    "conjunction",
    "contextual_both",
    "unsure",
):
    entries = [
        (entry.phrase, _tokenize(entry.phrase))
        for entry in REVIEWED_PHRASE_LIST
        if entry.role == _role and _tokenize(entry.phrase)
    ]
    entries.sort(key=lambda pair: len(pair[1]), reverse=True)
    _PHRASES_BY_ROLE[_role] = tuple(entries)


@dataclass(frozen=True)
class ExpenseParseResult:
    """Deterministic parse result from the expense-intent parser."""

    intent: ExpenseIntent
    explicit: bool
    should_skip_expense_question: bool
    avoid_hostel: bool
    needs: tuple[str, ...]
    matched_phrases: tuple[str, ...]
    reason: str
    contextual_both_rejected: bool = False


def _find_phrase_spans(
    tokens: tuple[str, ...], role: PhraseRole
) -> list[tuple[int, int, str]]:
    """Return non-overlapping (start, end, phrase) token spans for a role."""
    spans: list[tuple[int, int, str]] = []
    occupied: set[int] = set()
    for phrase_text, phrase_tokens in _PHRASES_BY_ROLE[role]:
        width = len(phrase_tokens)
        for idx in range(len(tokens) - width + 1):
            if any(pos in occupied for pos in range(idx, idx + width)):
                continue
            if tokens[idx : idx + width] == phrase_tokens:
                spans.append((idx, idx + width, phrase_text))
                occupied.update(range(idx, idx + width))
    return spans


_AFFORDABILITY_MARKERS: frozenset[str] = frozenset(
    {
        "afford",
        "pay",
        "bear",
        "manage",
        "bhar",
        "bharne",
        "bharna",
        "utha",
        "uthane",
        "uthana",
        "de",
        "dene",
        "dena",
        "पा",
        "भर",
        "उठा",
        "दे",
    }
)


def _is_span_negated(
    tokens: tuple[str, ...],
    start: int,
    end: int,
    pre_neg_indices: set[int],
    post_neg_indices: set[int],
) -> bool:
    """Check whether a matched concept span is negated within a local clause window."""
    # Pre-negation: "no hostel", "without hostel", "bina hostel", "not tuition"
    for idx in range(max(0, start - 3), start):
        if idx in pre_neg_indices:
            # Do not treat "cannot afford hostel" / "unable to pay hostel" as rejecting hostel.
            window_after_neg = set(tokens[idx + 1 : start])
            if window_after_neg & _AFFORDABILITY_MARKERS:
                continue
            return True
    # Post-negation: "hostel nahi", "hostel नहीं", "hostel chhodkar", "hostel ki zarurat nahi"
    # Exclude inability statements like "hostel ka kharcha afford nahi kar sakta".
    for idx in range(end, min(len(tokens), end + 4)):
        if idx in post_neg_indices:
            between = set(tokens[end:idx])
            if between & _AFFORDABILITY_MARKERS:
                continue
            return True
    return False


def parse_expense_intent(
    text: str,
    *,
    question_context: str | None = None,
) -> ExpenseParseResult:
    """Parse an English, Hindi, Hinglish, or mixed-script expense query/reply.

    Args:
        text: User query or answer text.
        question_context: Active question field (e.g. ``"expense_type"``).
            ``"Dono"`` / ``"दोनों"`` / ``"both"`` resolves to ``COMBINED`` ONLY
            when ``question_context == "expense_type"``.
    """
    normalized = unicodedata.normalize("NFKC", text).strip()
    if not normalized:
        return ExpenseParseResult(
            intent=ExpenseIntent.NONE,
            explicit=False,
            should_skip_expense_question=False,
            avoid_hostel=False,
            needs=(),
            matched_phrases=(),
            reason="Empty input.",
        )

    all_tokens = _tokenize(normalized)
    if not all_tokens:
        return ExpenseParseResult(
            intent=ExpenseIntent.NONE,
            explicit=False,
            should_skip_expense_question=False,
            avoid_hostel=False,
            needs=(),
            matched_phrases=(),
            reason="No recognizable tokens.",
        )

    matched: list[str] = []

    # Check explicit unsure before broad parsing, unless clear tuition/living cues override.
    unsure_spans = _find_phrase_spans(all_tokens, "unsure")
    combined_spans_global = _find_phrase_spans(all_tokens, "combined")
    contextual_both_spans = _find_phrase_spans(all_tokens, "contextual_both")

    # Split into clauses so negation stays scoped to its clause (e.g. "Hostel nahi, bas fees").
    raw_clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(normalized) if c.strip()]
    if not raw_clauses:
        raw_clauses = [normalized]

    pos_tuition = False
    pos_living = False
    pos_broad_fees = False
    has_restriction = False
    has_conjunction = bool(_find_phrase_spans(all_tokens, "conjunction")) or ("+" in normalized)
    avoid_hostel = False
    negated_tuition = False

    for clause in raw_clauses:
        tokens = _tokenize(clause)
        if not tokens:
            continue

        pre_negs = {s for s, _e, _p in _find_phrase_spans(tokens, "negation_pre")}
        post_negs = {s for s, _e, _p in _find_phrase_spans(tokens, "negation_post")}

        restrictions = _find_phrase_spans(tokens, "restriction")
        if restrictions:
            has_restriction = True
            matched.extend(p for _, _, p in restrictions)

        for start, end, phrase in _find_phrase_spans(tokens, "tuition"):
            matched.append(phrase)
            if _is_span_negated(tokens, start, end, pre_negs, post_negs):
                negated_tuition = True
            else:
                pos_tuition = True

        living_spans = _find_phrase_spans(tokens, "living")
        for start, end, phrase in living_spans:
            matched.append(phrase)
            if _is_span_negated(tokens, start, end, pre_negs, post_negs):
                avoid_hostel = True
            else:
                pos_living = True

        for start, end, phrase in _find_phrase_spans(tokens, "broad_fees"):
            matched.append(phrase)
            inside_living = any(lo <= start and end <= hi for lo, hi, _ in living_spans)
            if not inside_living and not _is_span_negated(tokens, start, end, pre_negs, post_negs):
                pos_broad_fees = True

        for _, _, phrase in _find_phrase_spans(tokens, "combined"):
            matched.append(phrase)

    if combined_spans_global and not avoid_hostel and not negated_tuition:
        matched.extend(p for _, _, p in combined_spans_global)
        dedup = tuple(dict.fromkeys(matched))
        return ExpenseParseResult(
            intent=ExpenseIntent.COMBINED,
            explicit=True,
            should_skip_expense_question=True,
            avoid_hostel=False,
            needs=("tuition", "accommodation"),
            matched_phrases=dedup,
            reason="Explicit combined tuition and accommodation phrase matched.",
        )

    # Case 1: Positive tuition + positive living -> combined (keeps both needs)
    # Also handle "fees aur hostel" / "PG ka rent aur fees" where broad_fees + living are joined.
    if pos_living and (pos_tuition or (pos_broad_fees and has_conjunction)) and not avoid_hostel:
        dedup = tuple(dict.fromkeys(matched))
        return ExpenseParseResult(
            intent=ExpenseIntent.COMBINED,
            explicit=True,
            should_skip_expense_question=True,
            avoid_hostel=False,
            needs=("tuition", "accommodation"),
            matched_phrases=dedup,
            reason="Both tuition/fees and living/rent needs explicitly stated.",
        )

    # Case 2: Negated hostel/living + fees/tuition -> tuition only, avoid hostel path
    if avoid_hostel and (pos_tuition or pos_broad_fees) and not pos_living:
        dedup = tuple(dict.fromkeys(matched))
        return ExpenseParseResult(
            intent=ExpenseIntent.TUITION,
            explicit=True,
            should_skip_expense_question=True,
            avoid_hostel=True,
            needs=("tuition",),
            matched_phrases=dedup,
            reason="Hostel/living explicitly negated; resolved to tuition only.",
        )

    # Case 3: Explicit tuition (e.g. "Sirf tuition fees", "tuition fees", or restriction + broad fees)
    if (pos_tuition or (pos_broad_fees and has_restriction)) and not pos_living:
        dedup = tuple(dict.fromkeys(matched))
        return ExpenseParseResult(
            intent=ExpenseIntent.TUITION,
            explicit=True,
            should_skip_expense_question=True,
            avoid_hostel=avoid_hostel,
            needs=("tuition",),
            matched_phrases=dedup,
            reason="Explicit tuition-only phrase matched.",
        )

    # Case 4: Explicit living costs only (e.g. "PG ka rent", "only hostel", "living costs")
    if pos_living and not pos_tuition and not pos_broad_fees:
        dedup = tuple(dict.fromkeys(matched))
        return ExpenseParseResult(
            intent=ExpenseIntent.ACCOMMODATION,
            explicit=True,
            should_skip_expense_question=True,
            avoid_hostel=False,
            needs=("accommodation",),
            matched_phrases=dedup,
            reason="Explicit living/hostel cost phrase matched.",
        )

    # Case 5: Contextual "both" ("Dono", "दोनों", "both")
    if contextual_both_spans:
        matched.extend(p for _, _, p in contextual_both_spans)
        dedup = tuple(dict.fromkeys(matched))
        if question_context == "expense_type":
            return ExpenseParseResult(
                intent=ExpenseIntent.COMBINED,
                explicit=True,
                should_skip_expense_question=True,
                avoid_hostel=False,
                needs=("tuition", "accommodation"),
                matched_phrases=dedup,
                reason="Contextual 'both'/'dono' resolved in expense_type question context.",
            )
        return ExpenseParseResult(
            intent=ExpenseIntent.AMBIGUOUS,
            explicit=False,
            should_skip_expense_question=False,
            avoid_hostel=False,
            needs=(),
            matched_phrases=dedup,
            reason="'Dono'/'both' cannot mean combined expenses outside the expense question context.",
            contextual_both_rejected=True,
        )

    # Case 6: Explicit unsure
    if unsure_spans:
        matched.extend(p for _, _, p in unsure_spans)
        dedup = tuple(dict.fromkeys(matched))
        return ExpenseParseResult(
            intent=ExpenseIntent.UNSURE,
            explicit=True,
            should_skip_expense_question=False,
            avoid_hostel=avoid_hostel,
            needs=(),
            matched_phrases=dedup,
            reason="User indicated uncertainty about expense type.",
        )

    # An education term and a general cost/budget term can appear anywhere in the query.
    query_words = set(all_tokens)
    education_costs = (
        query_words & {"college", "colege", "collage", "university", "student", "study", "studying", "education",
                       "padhai", "shiksha", "कॉलेज", "शिक्षा", "पढ़ाई"}
        and (
            query_words & {"cost", "costs", "expense", "expenses", "kharch", "kharcha", "खर्च", "खर्चों"}
            or (
                question_context is None
                and query_words & {"budget", "money", "afford", "financial", "paisa", "paise", "पैसे", "बजट", "आर्थिक"}
            )
        )
    )
    if pos_broad_fees or education_costs:
        dedup = tuple(dict.fromkeys(matched))
        return ExpenseParseResult(
            intent=ExpenseIntent.AMBIGUOUS,
            explicit=False,
            should_skip_expense_question=False,
            avoid_hostel=avoid_hostel,
            needs=(),
            matched_phrases=dedup,
            reason="Broad fees request is ambiguous; expense clarification question required.",
        )

    # Case 8: Negated hostel alone without positive fees
    if avoid_hostel:
        dedup = tuple(dict.fromkeys(matched))
        return ExpenseParseResult(
            intent=ExpenseIntent.AMBIGUOUS,
            explicit=False,
            should_skip_expense_question=False,
            avoid_hostel=True,
            needs=(),
            matched_phrases=dedup,
            reason="Hostel excluded, but specific expense type still needs confirmation.",
        )

    return ExpenseParseResult(
        intent=ExpenseIntent.NONE,
        explicit=False,
        should_skip_expense_question=False,
        avoid_hostel=False,
        needs=(),
        matched_phrases=(),
        reason="No expense-specific cues detected.",
    )


@dataclass(frozen=True)
class QueryHint:
    """Non-expense hint inferred deterministically from the user's query."""

    field: str
    value: str
    reason: str
    source_phrase: str
    explicit: bool = False


_STAGE_HINTS: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("polytechnic", "vocational", "iti", "पॉलिटेक्निक", "व्यावसायिक"), "vocational", "Vocational/polytechnic mentioned in query"),
    (("school", "pre matric", "pre-matric", "class 10", "class 12", "स्कूल", "कक्षा", "विद्यालय"), "school", "School stage mentioned in query"),
    (("college", "clg", "university", "graduation", "degree", "pg", "कॉलेज", "महाविद्यालय", "विश्वविद्यालय", "पीजी"), "college", "College/higher education mentioned in query"),
)

_STATE_HINTS: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("gujarat", "surat", "ahmedabad", "vadodara", "गुजरात", "सूरत"), "Gujarat", "Gujarat jurisdiction mentioned in query"),
    (("rajasthan", "jaipur", "udaipur", "राजस्थान"), "Rajasthan", "Rajasthan jurisdiction mentioned in query"),
    (("maharashtra", "pune", "mumbai", "nagpur", "महाराष्ट्र"), "Maharashtra", "Maharashtra jurisdiction mentioned in query"),
    (("puducherry", "pondicherry", "पुडुचेरी"), "Puducherry", "Puducherry jurisdiction mentioned in query"),
    (("assam", "guwahati", "असम"), "Assam", "Assam jurisdiction mentioned in query"),
    (("chhattisgarh", "raipur", "छत्तीसगढ़"), "Chhattisgarh", "Chhattisgarh jurisdiction mentioned in query"),
    (("andhra pradesh", "andhra", "आंध्र प्रदेश"), "Andhra Pradesh", "Andhra Pradesh jurisdiction mentioned in query"),
    (("karnataka", "bengaluru", "bangalore", "कर्नाटक"), "Karnataka", "Karnataka jurisdiction mentioned in query"),
    (("kerala", "केरल"), "Kerala", "Kerala jurisdiction mentioned in query"),
    (("tamil nadu", "chennai", "तमिलनाडु"), "Tamil Nadu", "Tamil Nadu jurisdiction mentioned in query"),
    (("telangana", "hyderabad", "तेलंगाना"), "Telangana", "Telangana jurisdiction mentioned in query"),
    (("haryana", "हरियाणा"), "Haryana", "Haryana jurisdiction mentioned in query"),
    (("himachal pradesh", "himachal", "हिमाचल प्रदेश"), "Himachal Pradesh", "Himachal Pradesh jurisdiction mentioned in query"),
    (("punjab", "पंजाब"), "Punjab", "Punjab jurisdiction mentioned in query"),
    (("uttar pradesh", "lucknow", "उत्तर प्रदेश"), "Uttar Pradesh", "Uttar Pradesh jurisdiction mentioned in query"),
    (("uttarakhand", "dehradun", "उत्तराखंड"), "Uttarakhand", "Uttarakhand jurisdiction mentioned in query"),
    (("jharkhand", "ranchi", "झारखंड"), "Jharkhand", "Jharkhand jurisdiction mentioned in query"),
    (("west bengal", "kolkata", "पश्चिम बंगाल"), "West Bengal", "West Bengal jurisdiction mentioned in query"),
    (("madhya pradesh", "bhopal", "मध्य प्रदेश"), "Madhya Pradesh", "Madhya Pradesh jurisdiction mentioned in query"),
    (("goa", "गोवा"), "Goa", "Goa jurisdiction mentioned in query"),
    (("meghalaya", "shillong", "मेघालय"), "Meghalaya", "Meghalaya jurisdiction mentioned in query"),
    (("nagaland", "नागालैंड"), "Nagaland", "Nagaland jurisdiction mentioned in query"),
    (("tripura", "त्रिपुरा"), "Tripura", "Tripura jurisdiction mentioned in query"),
    (("jammu", "kashmir", "जम्मू", "कश्मीर"), "Jammu and Kashmir", "Jammu and Kashmir jurisdiction mentioned in query"),
    (("ladakh", "leh", "लद्दाख"), "Ladakh", "Ladakh jurisdiction mentioned in query"),
)

_SECTOR_HINTS: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("irrigation", "drip", "farm", "farmer", "agriculture", "kheti", "kisan", "सिंचाई", "किसान", "कृषि"), "agriculture", "Agriculture keywords detected"),
    (("artisan", "craft", "toolkit", "karigar", "livelihood", "कारीगर", "टूलकिट"), "livelihood", "Artisan livelihood keywords detected"),
    (("mobility", "wheelchair", "walker", "senior citizen", "varishth", "वरिष्ठ", "स्वास्थ्य"), "health", "Senior health/mobility keywords detected"),
    (("college", "clg", "school", "tuition", "hostel", "pg", "fees", "fee", "scholarship", "polytechnic", "कॉलेज", "स्कूल", "ट्यूशन", "फीस", "छात्रावास", "हॉस्टल", "छात्रवृत्ति"), "education", "Education/student support keywords detected"),
)

_ACCOMMODATION_HINTS: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("private hostel", "pg", "paying guest", "kiraye", "kiraya", "rent", "निजी छात्रावास", "निजी हॉस्टल", "पीजी", "किराया", "किराए"), "private_hostel", "Private rented hostel/PG mentioned in query"),
    (("public hostel", "government hostel", "sarkari hostel", "सरकारी छात्रावास", "सरकारी हॉस्टल"), "public_hostel", "Public/government hostel mentioned in query"),
)


_INCOME_HINT_RE = re.compile(
    r"(?:income|aay|आय)[^\d]{0,20}(\d+(?:[.,]\d+)?)\s*(lakh|lakhs|lac|लाख)?\b",
    re.IGNORECASE,
)


def _classify_state_role(clause: str, pattern: str) -> Literal["domicile", "study", "neutral"]:
    escaped = re.escape(pattern.lower())
    if re.search(
        rf"\b{escaped}\s+(?:se\s+hoo?n?|ka\s+(?:student|niwasi|resident|rehne)|ki\s+(?:student|niwasi|rehne)|ke\s+student|domicile|से|निवासी|का\s+छात्र|की\s+छात्रा)"
        rf"|(?:from|resident\s+of|domicile\s+of)\s+{escaped}\b",
        clause,
    ):
        return "domicile"
    if re.search(
        rf"\b{escaped}\s+(?:mein\s+padh|me\s+padh|mein\s+college|me\s+college|mein\s+study|में\s+पढ़)"
        rf"|(?:studying\s+in|study\s+in|college\s+in|university\s+in)\s+{escaped}\b",
        clause,
    ):
        return "study"
    return "neutral"


def extract_query_suggestions(query: str) -> dict[str, QueryHint]:
    """Extract typed inferred suggestions from a user search query.

    Explicit expense intents set ``explicit=True`` so the expense question is skipped;
    contextual hints such as ``education_stage`` or ``state`` remain ``explicit=False``
    so they guide the user without silently locking unconfirmed facts.
    """
    suggestions: dict[str, QueryHint] = {}
    expense = parse_expense_intent(query, question_context=None)
    if expense.explicit and expense.intent in (
        ExpenseIntent.TUITION,
        ExpenseIntent.ACCOMMODATION,
        ExpenseIntent.COMBINED,
    ):
        suggestions["expense_type"] = QueryHint(
            field="expense_type",
            value=expense.intent.value,
            reason=expense.reason,
            source_phrase=", ".join(expense.matched_phrases) or query,
            explicit=True,
        )

    normalized = unicodedata.normalize("NFKC", query).lower()
    tokens = set(_TOKEN_RE.findall(normalized))

    def _matches_any(patterns: tuple[str, ...]) -> str | None:
        for pat in patterns:
            pat_tokens = _TOKEN_RE.findall(pat.lower())
            if len(pat_tokens) == 1 and pat_tokens[0] in tokens:
                return pat
            if len(pat_tokens) > 1 and pat.lower() in normalized:
                return pat
        return None

    for patterns, value, reason in _SECTOR_HINTS:
        hit = _matches_any(patterns)
        if hit is not None:
            suggestions["sector"] = QueryHint(
                field="sector",
                value=value,
                reason=reason,
                source_phrase=hit,
                explicit=False,
            )
            break

    for patterns, value, reason in _STAGE_HINTS:
        hit = _matches_any(patterns)
        if hit is not None:
            suggestions["education_stage"] = QueryHint(
                field="education_stage",
                value=value,
                reason=reason,
                source_phrase=hit,
                explicit=False,
            )
            break

    clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(normalized) if c.strip()] or [normalized]
    domicile_hits: list[tuple[str, str, str]] = []
    neutral_hits: list[tuple[str, str, str]] = []
    for clause in clauses:
        clause_tokens = set(_TOKEN_RE.findall(clause))
        for patterns, value, reason in _STATE_HINTS:
            hit = None
            for pat in patterns:
                pat_tokens = _TOKEN_RE.findall(pat.lower())
                if len(pat_tokens) == 1 and pat_tokens[0] in clause_tokens:
                    hit = pat
                    break
                if len(pat_tokens) > 1 and pat.lower() in clause:
                    hit = pat
                    break
            if hit is None:
                continue
            role = _classify_state_role(clause, hit)
            if role == "domicile":
                domicile_hits.append((value, reason, hit))
            elif role == "neutral":
                neutral_hits.append((value, reason, hit))
    chosen_state = domicile_hits[0] if domicile_hits else (neutral_hits[0] if neutral_hits else None)
    if chosen_state is not None:
        suggestions["state"] = QueryHint(
            field="state",
            value=chosen_state[0],
            reason=chosen_state[1],
            source_phrase=chosen_state[2],
            explicit=False,
        )

    income_match = _INCOME_HINT_RE.search(normalized)
    if income_match:
        raw_num = float(income_match.group(1).replace(",", ""))
        if income_match.group(2):
            raw_num *= 100_000
        bracket = (
            "under_100000"
            if raw_num <= 100_000
            else "100001_to_800000"
            if raw_num <= 800_000
            else "above_800000"
        )
        suggestions["family_annual_income"] = QueryHint(
            field="family_annual_income",
            value=bracket,
            reason="Family income mentioned in query",
            source_phrase=income_match.group(0).strip(),
            explicit=False,
        )

    if not expense.avoid_hostel and expense.intent in (
        ExpenseIntent.ACCOMMODATION,
        ExpenseIntent.COMBINED,
    ):
        for patterns, value, reason in _ACCOMMODATION_HINTS:
            hit = _matches_any(patterns)
            if hit is not None:
                suggestions["accommodation_type"] = QueryHint(
                    field="accommodation_type",
                    value=value,
                    reason=reason,
                    source_phrase=hit,
                    explicit=False,
                )
                break

    return suggestions
