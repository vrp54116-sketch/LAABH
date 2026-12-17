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
        "about",
        "am",
        "an",
        "and",
        "any",
        "apply",
        "are",
        "as",
        "assistance",
        "at",
        "be",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "financial",
        "for",
        "from",
        "get",
        "give",
        "has",
        "have",
        "help",
        "how",
        "i",
        "in",
        "is",
        "it",
        "looking",
        "me",
        "my",
        "need",
        "of",
        "on",
        "or",
        "our",
        "please",
        "should",
        "some",
        "start",
        "support",
        "tell",
        "that",
        "the",
        "their",
        "them",
        "there",
        "they",
        "this",
        "to",
        "want",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "with",
        "would",
        "you",
        "your",
        # Common Hinglish conversational fillers (keep domain nouns/negations)
        "apna",
        "aur",
        "bharne",
        "bhi",
        "chahiye",
        "dikkat",
        "dikat",
        "hai",
        "hain",
        "ho",
        "hoon",
        "hu",
        "ka",
        "karna",
        "karne",
        "ke",
        "ki",
        "ko",
        "koi",
        "kuch",
        "lekin",
        "liye",
        "madad",
        "magar",
        "me",
        "mein",
        "mera",
        "mere",
        "meri",
        "mujhe",
        "nahi",
        "nahin",
        "pata",
        "raha",
        "rahi",
        "rhi",
        "sakta",
        "sakti",
        "sakte",
        "scheme",
        "se",
        "unke",
        "yojana",
        # Common Hindi Devanagari conversational fillers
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
        "हूँ",
        "हूं",
        "हो",
        "एक",
        "कोई",
        "चाहिए",
        "मदद",
        "मुझे",
        "मेरा",
        "मेरी",
        "मेरे",
        "लिए",
        "नहीं",
        "पता",
        "रहा",
        "रही",
        "करना",
        "करने",
        "सकता",
        "सकती",
        "सकते",
        "सहायता",
        "आर्थिक",
        "योजना",
    }
)

_TOKEN_ALIASES: dict[str, str] = {
    "clg": "college",
    "colege": "college",
    "collage": "college",
    "univercity": "university",
    "tution": "tuition",
    "hostal": "hostel",
    "fess": "fee",
    "schlorship": "scholarship",
    "scholership": "scholarship",
    "schlarship": "scholarship",
    "scolarship": "scholarship",
    "farmar": "farmer",
    "formar": "farmer",
    "kisaan": "kisan",
    "agricultur": "agriculture",
    "healh": "health",
    "helth": "health",
    "medcal": "medical",
    "hospitl": "hospital",
    "treatmnt": "treatment",
    "employmnt": "employment",
    "trainning": "training",
    "housng": "housing",
    "subsidi": "subsidy",
    "penshon": "pension",
    "penshan": "pension",
    "rozgaar": "rozgar",
    "incme": "income",
}

_LOCAL_CONCEPT_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "c_education",
        (
            "education", "educational", "student", "study", "studying", "padhai",
            "shiksha", "vidyarthi", "शिक्षा", "पढ़ाई", "छात्र", "छात्रों", "विद्यार्थी",
            "अध्ययन",
        ),
    ),
    (
        "c_college",
        (
            "college", "university", "graduation", "undergraduate", "degree",
            "higher", "postmatric", "matric", "कॉलेज", "महाविद्यालय", "विश्वविद्यालय",
            "उच्च", "मैट्रिक",
        ),
    ),
    (
        "c_school",
        ("school", "prematric", "balika", "vidyalaya", "स्कूल", "विद्यालय", "स्कूली"),
    ),
    (
        "c_vocational",
        ("vocational", "polytechnic", "iti", "technical", "पॉलिटेक्निक", "व्यावसायिक", "तकनीकी"),
    ),
    (
        "c_scholarship",
        (
            "scholarship", "stipend", "grant", "bursary", "fellowship",
            "reimbursement", "chhatravritti", "छात्रवृत्ति", "अनुदान", "भत्ता", "वजीफा",
        ),
    ),
    (
        "c_tuition",
        ("tuition", "exam", "examination", "coaching", "academic", "course", "semester", "ट्यूशन", "परीक्षा", "कोचिंग", "शिक्षण"),
    ),
    (
        "c_fees",
        ("fee", "shulk", "kharch", "kharcha", "expense", "budget", "money", "paisa", "paise", "afford", "cost", "फीस", "फ़ीस", "शुल्क", "खर्च", "पैसे", "बजट"),
    ),
    (
        "c_hostel",
        (
            "hostel", "accommodation", "pg", "mess", "lodging", "boarding",
            "vastigruh", "chhatravas", "rehne", "हॉस्टल", "छात्रावास", "मेस", "पीजी", "रहने",
        ),
    ),
    (
        "c_housing",
        ("house", "housing", "home", "ghar", "makan", "awas", "aawas", "subsidy", "homeless", "shelter", "घर", "मकान", "आवास", "गृह", "सब्सिडी"),
    ),
    (
        "c_farmer",
        ("farmer", "farm", "farming", "agriculture", "agricultural", "kisan", "kheti", "krishi", "crop", "किसान", "किसानों", "कृषि", "खेती", "फसल"),
    ),
    (
        "c_business",
        (
            "business", "enterprise", "startup", "mudra", "loan", "credit",
            "micro", "vyapar", "udyam", "dukan", "karobar", "व्यापार", "उद्यम", "व्यवसाय", "ऋण", "लोन",
        ),
    ),
    (
        "c_women",
        (
            "woman", "women", "girl", "female", "widow", "mahila", "mahilaon",
            "vidhwa", "balika", "mummy", "mother", "maa", "mahtari", "maiya",
            "महिला", "महिलाओं", "विधवा", "बालिका", "लड़की", "माता",
        ),
    ),
    (
        "c_pension",
        ("pension", "old", "elderly", "senior", "vridha", "vriddha", "vridhavastha", "budhapa", "पेंशन", "वृद्ध", "वृद्धावस्था", "बुजुर्ग", "वरिष्ठ"),
    ),
    (
        "c_poverty",
        ("poor", "poverty", "garib", "gareeb", "bpl", "destitute", "family", "household", "parivar", "parivaar", "monthly", "masik", "गरीब", "निर्धन", "परिवार", "मासिक", "बीपीएल"),
    ),
    (
        "c_sc_st_obc",
        (
            "sc", "st", "obc", "ebc", "ews", "sebc", "tribal", "adivasi",
            "scheduled", "caste", "tribe", "minority", "अनुसूचित", "जाति", "जनजाति",
            "पिछड़ा", "आदिवासी", "अल्पसंख्यक",
        ),
    ),
    (
        "c_disability",
        ("disability", "disabled", "specially", "abled", "divyang", "handicapped", "दिव्यांग", "विकलांग"),
    ),
    (
        "c_livelihood",
        (
            "livelihood", "worker", "labour", "labor", "artisan", "construction", "unorganized", "transport", "karigar",
            "job", "employment", "unemployed", "skill", "training", "rojgar", "rozgar", "naukri", "kaushal",
            "श्रमिक", "मजदूर", "आजीविका", "कारीगर", "नौकरी", "रोजगार", "कौशल", "प्रशिक्षण",
        ),
    ),
    (
        "c_health",
        (
            "health", "healthcare", "medical", "medicine", "hospital", "treatment", "doctor", "illness", "disease",
            "insurance", "bima", "swasthya", "ilaj", "dawai", "dava",
            "स्वास्थ्य", "चिकित्सा", "इलाज", "दवा", "अस्पताल", "बीमा",
        ),
    ),
    ("c_state_ap", ("andhra", "आंध्र")),
    ("c_state_as", ("assam", "असम")),
    ("c_state_cg", ("chhattisgarh", "छत्तीसगढ़")),
    ("c_state_ga", ("goa", "गोवा")),
    ("c_state_gj", ("gujarat", "गुजरात")),
    ("c_state_hp", ("himachal", "हिमाचल")),
    ("c_state_hr", ("haryana", "हरियाणा")),
    ("c_state_jh", ("jharkhand", "झारखंड")),
    ("c_state_jk", ("jammu", "kashmir", "जम्मू", "कश्मीर")),
    ("c_state_ka", ("karnataka", "कर्नाटक")),
    ("c_state_kl", ("kerala", "केरल")),
    ("c_state_la", ("ladakh", "लद्दाख")),
    ("c_state_mh", ("maharashtra", "महाराष्ट्र")),
    ("c_state_ml", ("meghalaya", "मेघालय")),
    ("c_state_mp", ("madhya", "मध्य")),
    ("c_state_nl", ("nagaland", "नागालैंड")),
    ("c_state_pb", ("punjab", "पंजाब")),
    ("c_state_py", ("puducherry", "pondicherry", "पुडुचेरी")),
    ("c_state_rj", ("rajasthan", "राजस्थान")),
    ("c_state_tn", ("tamil", "तमिलनाडु")),
    ("c_state_tr", ("tripura", "त्रिपुरा")),
    ("c_state_ts", ("telangana", "तेलंगाना")),
    ("c_state_uk", ("uttarakhand", "उत्तराखंड")),
    ("c_state_up", ("uttar", "उत्तर")),
    ("c_state_wb", ("bengal", "बंगाल")),
)

_TOKEN_TO_LOCAL_CONCEPTS: dict[str, tuple[str, ...]] = {}
for _concept_id, _aliases in _LOCAL_CONCEPT_GROUPS:
    for _alias in _aliases:
        _TOKEN_TO_LOCAL_CONCEPTS.setdefault(_alias, ())
        _TOKEN_TO_LOCAL_CONCEPTS[_alias] = (*_TOKEN_TO_LOCAL_CONCEPTS[_alias], _concept_id)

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
        cleaned = _TOKEN_ALIASES.get(cleaned, cleaned)
        if cleaned and cleaned not in _STOPWORDS:
            tokens.append(cleaned)
    return tokens


def local_concepts_for_token(token: str) -> tuple[str, ...]:
    """Return canonical local concept tokens associated with a normalized token."""
    return _TOKEN_TO_LOCAL_CONCEPTS.get(token, ())


def expand_local_tokens(text: str) -> list[str]:
    """Expand normalized tokens with deterministic cross-script local concepts."""
    base_tokens = normalize_tokens(text)
    if not base_tokens:
        return []
    expanded: list[str] = []
    for tok in base_tokens:
        expanded.append(tok)
        expanded.extend(_TOKEN_TO_LOCAL_CONCEPTS.get(tok, ()))
    return expanded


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
