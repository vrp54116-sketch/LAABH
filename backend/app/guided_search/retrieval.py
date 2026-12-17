"""Multilingual semantic and local baseline retrieval over a LAABH Catalogue."""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from app.catalogue import Catalogue, SchemeRecord
from app.embeddings import Embedder

_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u0900-\u097f]+")

# Cross-script canonical semantic concept map bridging English, Hindi (Devanagari),
# and Hinglish terms for deterministic local retrieval.
_CONCEPT_ALIASES: dict[str, tuple[str, ...]] = {
    "concept:education": (
        "education", "padhai", "shiksha", "student", "students", "study",
        "शिक्षा", "छात्र", "छात्रों", "पढ़ाई", "अध्ययन", "विद्यार्थी",
    ),
    "concept:college": (
        "college", "university", "undergraduate", "higher", "graduation", "degree",
        "कॉलेज", "महाविद्यालय", "विश्वविद्यालय",
    ),
    "concept:school": (
        "school", "pre", "matric", "balika", "vidyalaya", "class",
        "स्कूल", "विद्यालय", "प्री", "मैट्रिक", "कक्षा", "स्कूली",
    ),
    "concept:vocational": (
        "vocational", "polytechnic", "iti", "technical",
        "पॉलिटेक्निक", "व्यावसायिक", "तकनीकी",
    ),
    "concept:fees": (
        "fee", "fees", "shulk", "kharch", "expense", "expenses", "bharne",
        "फीस", "शुल्क", "खर्च", "खर्चों",
    ),
    "concept:tuition": (
        "tuition", "tution", "exam", "coaching", "academic", "course", "semester",
        "ट्यूशन", "परीक्षा", "कोचिंग", "शिक्षण",
    ),
    "concept:hostel": (
        "hostel", "accommodation", "pg", "mess", "lodging", "boarding", "awas", "aawas", "chhatravas", "rehne",
        "हॉस्टल", "छात्रावास", "आवास", "पीजी", "मेस", "रहने",
    ),
    "concept:rent": (
        "rent", "kiraya", "kiraye", "niwas",
        "किराया", "किराए", "निवास",
    ),
    "concept:private": (
        "private", "pg", "niji", "landlord",
        "निजी", "पीजी",
    ),
    "concept:public": (
        "public", "government", "aided", "sarkari", "warden",
        "सरकारी", "सहायता",
    ),
    "concept:combined": (
        "combined", "both", "dono", "samanvay", "sanyukt",
        "दोनों", "संयुक्त", "समन्वय",
    ),
    "concept:scholarship": (
        "scholarship", "stipend", "grant", "bursary", "assistance", "aid", "sahayata", "madad", "yojana", "bhatta",
        "छात्रवृत्ति", "अनुदान", "सहायता", "भत्ता", "योजना", "मदद",
    ),
    "concept:gujarat": ("gujarat", "surat", "ahmedabad", "गुजरात", "सूरत"),
    "concept:rajasthan": ("rajasthan", "jaipur", "marudhar", "राजस्थान", "मरुधर"),
    "concept:maharashtra": ("maharashtra", "pune", "mumbai", "महाराष्ट्र"),
    "concept:puducherry": ("puducherry", "pondicherry", "पुडुचेरी"),
    "concept:agriculture": (
        "agriculture", "drip", "irrigation", "farm", "farmer", "farmers", "kheti", "kisan", "sinchai", "harit",
        "कृषि", "सिंचाई", "किसान", "किसानों", "ड्रिप", "हरित",
    ),
    "concept:livelihood": (
        "livelihood", "artisan", "artisans", "craft", "toolkit", "toolkits", "tools", "karigar", "shilpi", "rozgar",
        "आजीविका", "कारीगर", "कारीगरों", "टूलकिट", "शिल्पी",
    ),
    "concept:health": (
        "health", "mobility", "wheelchair", "walker", "senior", "varishth", "swasthya",
        "स्वास्थ्य", "वरिष्ठ", "गतिशीलता", "उपकरण",
    ),
    "concept:women": (
        "woman", "women", "girl", "girls", "widow", "mahila", "mahilaon", "balika",
        "महिला", "महिलाओं", "बालिका", "लड़की", "विधवा",
    ),
    "concept:pension": (
        "pension", "old", "elderly", "vridha", "vriddha",
        "पेंशन", "वृद्धावस्था", "वृद्ध",
    ),
    "concept:disability": (
        "disability", "disabled", "specially", "divyang", "handicapped",
        "दिव्यांग", "विकलांग",
    ),
}

_TERM_TO_CONCEPTS: dict[str, list[str]] = {}
for _concept, _aliases in _CONCEPT_ALIASES.items():
    for _alias in _aliases:
        _TERM_TO_CONCEPTS.setdefault(_alias, []).append(_concept)


@dataclass(frozen=True)
class RetrievalHit:
    """Ranked scheme candidate returned by retrieval."""

    scheme_id: str
    score: float
    matched_concepts: tuple[str, ...] = ()


class Retriever(Protocol):
    """Protocol for semantic or local scheme retrieval."""

    def retrieve(
        self,
        query: str,
        *,
        top_k: int | None = None,
        exclude_terms: tuple[str, ...] = (),
    ) -> list[RetrievalHit]:
        ...


def _extract_features(text: str, *, exclude_terms: set[str] | None = None) -> list[str]:
    normalized = unicodedata.normalize("NFKC", text).lower()
    raw_tokens = _TOKEN_RE.findall(normalized)
    tokens = [t for t in raw_tokens if not exclude_terms or t not in exclude_terms]

    features: list[str] = []
    for tok in tokens:
        features.append(f"tok:{tok}")
        # Concept expansion (weighted slightly higher via explicit concept tokens)
        for concept in _TERM_TO_CONCEPTS.get(tok, ()):
            features.append(concept)
            features.append(concept)
        # Character 3-grams and 4-grams for fuzzy/morphological overlap
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                features.append(f"c3:{tok[i:i+3]}")
            for i in range(len(tok) - 3):
                features.append(f"c4:{tok[i:i+4]}")
        elif len(tok) == 3:
            features.append(f"c3:{tok}")
    return features


def _build_scheme_text(catalogue: Catalogue, scheme: SchemeRecord) -> str:
    parts: list[str] = []
    if scheme.name:
        parts.append(scheme.name)
    parts.extend(scheme.aliases)
    if scheme.summary:
        parts.append(scheme.summary)
    if scheme.eligibility_text:
        parts.append(scheme.eligibility_text)
    parts.extend(scheme.jurisdictions)
    parts.extend(scheme.categories)
    parts.extend(scheme.needs)
    for entry in catalogue.list_retrieval_entries(scheme_id=scheme.id):
        parts.append(entry.text)
    return " ".join(parts)


class LocalRetriever:
    """Deterministic multilingual TF-IDF + cross-script concept retriever using NumPy."""

    def __init__(self, catalogue: Catalogue) -> None:
        self._schemes = catalogue.list_schemes()
        self._scheme_ids = [s.id for s in self._schemes]

        doc_features = [
            _extract_features(_build_scheme_text(catalogue, scheme))
            for scheme in self._schemes
        ]

        vocab: dict[str, int] = {}
        df: dict[int, int] = {}
        for feats in doc_features:
            seen_ids: set[int] = set()
            for feat in feats:
                idx = vocab.setdefault(feat, len(vocab))
                if idx not in seen_ids:
                    df[idx] = df.get(idx, 0) + 1
                    seen_ids.add(idx)

        self._vocab = vocab
        n_docs = max(len(self._schemes), 1)
        idf = np.zeros(len(vocab), dtype=np.float64)
        for idx, count in df.items():
            idf[idx] = math.log((n_docs + 1) / (count + 1)) + 1.0
        self._idf = idf

        matrix = np.zeros((len(self._schemes), len(vocab)), dtype=np.float64)
        for row_idx, feats in enumerate(doc_features):
            if not feats:
                continue
            counts: dict[int, int] = {}
            for feat in feats:
                idx = vocab[feat]
                counts[idx] = counts.get(idx, 0) + 1
            for idx, tf in counts.items():
                matrix[row_idx, idx] = (1.0 + math.log(tf)) * idf[idx]
            norm = np.linalg.norm(matrix[row_idx])
            if norm > 0:
                matrix[row_idx] /= norm
        self._doc_matrix = matrix

    def retrieve(
        self,
        query: str,
        *,
        top_k: int | None = None,
        exclude_terms: tuple[str, ...] = (),
    ) -> list[RetrievalHit]:
        if not query.strip():
            return [RetrievalHit(scheme_id=sid, score=1.0) for sid in self._scheme_ids]

        excluded = {t.lower() for t in exclude_terms}
        q_feats = _extract_features(query, exclude_terms=excluded)
        if not q_feats:
            return [RetrievalHit(scheme_id=sid, score=0.0) for sid in self._scheme_ids]

        q_vec = np.zeros(len(self._vocab), dtype=np.float64)
        counts: dict[int, int] = {}
        matched_concepts: set[str] = set()
        for feat in q_feats:
            if feat.startswith("concept:"):
                matched_concepts.add(feat.removeprefix("concept:"))
            idx = self._vocab.get(feat)
            if idx is not None:
                counts[idx] = counts.get(idx, 0) + 1

        if not counts:
            return [RetrievalHit(scheme_id=sid, score=0.0) for sid in self._scheme_ids]

        for idx, tf in counts.items():
            q_vec[idx] = (1.0 + math.log(tf)) * self._idf[idx]
        q_norm = np.linalg.norm(q_vec)
        if q_norm > 0:
            q_vec /= q_norm

        scores = self._doc_matrix @ q_vec
        concept_tuple = tuple(sorted(matched_concepts))
        hits = [
            RetrievalHit(
                scheme_id=self._scheme_ids[i],
                score=round(float(scores[i]), 6),
                matched_concepts=concept_tuple,
            )
            for i in range(len(self._scheme_ids))
        ]
        hits.sort(key=lambda h: (-h.score, h.scheme_id))
        if top_k is not None:
            return hits[:top_k]
        return hits


class EmbeddingRetriever:
    """Optional vector retriever backed by an Embedder (e.g. Param 2 when configured)."""

    def __init__(self, catalogue: Catalogue, embedder: Embedder) -> None:
        self._schemes = catalogue.list_schemes()
        self._scheme_ids = [s.id for s in self._schemes]
        self._embedder = embedder
        docs = [_build_scheme_text(catalogue, scheme) for scheme in self._schemes]
        raw_vecs = embedder.embed(docs, "document") if docs else []
        matrix = np.array(raw_vecs, dtype=np.float64)
        if matrix.size > 0:
            norms = np.linalg.norm(matrix, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            matrix = matrix / norms
        self._doc_matrix = matrix

    def retrieve(
        self,
        query: str,
        *,
        top_k: int | None = None,
        exclude_terms: tuple[str, ...] = (),
    ) -> list[RetrievalHit]:
        del exclude_terms
        if not query.strip():
            return [RetrievalHit(scheme_id=sid, score=1.0) for sid in self._scheme_ids]
        q_raw = self._embedder.embed([query], "query")[0]
        q_vec = np.array(q_raw, dtype=np.float64)
        q_norm = np.linalg.norm(q_vec)
        if q_norm > 0:
            q_vec /= q_norm
        scores = self._doc_matrix @ q_vec
        hits = [
            RetrievalHit(scheme_id=self._scheme_ids[i], score=round(float(scores[i]), 6))
            for i in range(len(self._scheme_ids))
        ]
        hits.sort(key=lambda h: (-h.score, h.scheme_id))
        if top_k is not None:
            return hits[:top_k]
        return hits
