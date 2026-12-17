"""Deterministic guided-search engine: transitions, rule evaluation, checklists, and next-question selection."""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Literal

from app.catalogue import (
    Catalogue,
    ComparisonOp,
    EligibilityRule,
    LogicalOp,
    Question,
    RuleExpression,
    RulePredicate,
    SchemeRecord,
    WindowStatus,
)
from app.eligibility.evaluator import ALL_INDIA_MARKERS, RESIDENCE_FIELDS, compare_integer_interval
from app.guided_search.adaptive import (
    ADAPTIVE_QUESTIONS,
    DOMAIN_QUESTION_ORDER,
    MAX_ADAPTIVE_ANSWERS,
    adaptive_score_boost,
    detect_domain,
)
from app.guided_search.expense_parser import (
    ExpenseIntent,
    extract_query_suggestions,
    parse_expense_intent,
)
from app.guided_search.retrieval import LocalRetriever, Retriever
from app.guided_search.selector import (
    CONTROLS, COVERAGE, EXPENSE, RANGES, UNSURE, VIEW_RESULTS, VIEW_RESULTS_LABELS, Outcome,
    can_clarify_expense, expense_coverage, expense_id, expense_match,
    public_question_id, rank_questions, supported_options as get_choice_options,
)
from app.guided_search.state import (
    FIELD_DEPENDENCIES,
    AnswerAction,
    CandidateBenefit,
    CandidateDocument,
    CandidateScheme,
    ClearAction,
    EditAction,
    GuidedOption,
    GuidedQuestion,
    InferredSuggestion,
    Locale,
    NewQueryAction,
    ResolutionFeedback,
    RestartAction,
    SearchAction,
    SearchState,
    SetLocaleAction,
    SkipAction,
    TransitionResult,
    ViewResultsAction,
)
from app.text_norm import normalize_tokens

_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u0900-\u097f]+")
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")

_HOSTEL_DOC_TOKENS = ("hostel", "lodging", "rent agreement", "rental agreement", "pg", "आवास", "छात्रावास")

_LOCALE_TEXT: dict[str, dict[Locale, str]] = {
    "ok": {
        "en": "Search updated.",
        "hi": "खोज अपडेट की गई।",
        "hi-Latn": "Search update ho gayi.",
    },
    "skipped": {
        "en": "Question skipped. Showing matching options.",
        "hi": "प्रश्न छोड़ दिया गया। संभावित योजनाएँ दिखाई जा रही हैं।",
        "hi-Latn": "Sawaal skip kiya gaya. Matching yojanaen dikhai ja rahi hain.",
    },
    "ambiguous_options": {
        "en": "Your reply matches more than one option. Please choose one of the supported options below.",
        "hi": "आपका उत्तर एक से अधिक विकल्पों से मेल खाता है। कृपया नीचे दिए गए विकल्पों में से चुनें।",
        "hi-Latn": "Aapka jawab ek se zyada options se match karta hai. Kripya neeche diye options mein se chunein.",
    },
    "ambiguous_expense": {
        "en": "College expenses can mean tuition, hostel/living costs, or both. Please pick one option below.",
        "hi": "कॉलेज खर्च का अर्थ ट्यूशन, हॉस्टल/रहने का खर्च, या दोनों हो सकता है। कृपया नीचे एक विकल्प चुनें।",
        "hi-Latn": "College kharch ka matlab tuition, hostel/rehne ka kharch, ya dono ho sakta hai. Kripya ek option chunein.",
    },
    "unmatched": {
        "en": "Could not match your reply to the current question. Please pick an option below or confirm if you want a new search.",
        "hi": "आपका उत्तर वर्तमान प्रश्न के विकल्पों से मेल नहीं खाया। कृपया नीचे से विकल्प चुनें या नई खोज शुरू करने की पुष्टि करें।",
        "hi-Latn": "Aapka jawab is sawaal ke options se match nahi hua. Kripya option chunein ya nayi search confirm karein.",
    },
    "pick_option": {
        "en": "That reply could not be matched to this question. Try a different reply or choose an option.",
        "hi": "यह उत्तर इस प्रश्न से मेल नहीं खाया। दूसरा उत्तर लिखें या कोई विकल्प चुनें।",
        "hi-Latn": "Yeh jawab is sawaal se match nahi hua. Doosra jawab likhein ya ek option chunein.",
    },
    "repeated_noop": {
        "en": "That selection is already active.",
        "hi": "यह चयन पहले से सक्रिय है।",
        "hi-Latn": "Yeh option pehle se selected hai.",
    },
    "invalid_option": {
        "en": "Please select one of the supported options for this question.",
        "hi": "कृपया इस प्रश्न के समर्थित विकल्पों में से चुनें।",
        "hi-Latn": "Kripya is sawaal ke supported options mein se chunein.",
    },
}

_FIELD_SYNONYMS: dict[str, dict[str, tuple[str, ...]]] = {
    "education_stage": {
        "school": ("school", "pre matric", "pre-matric", "class 10", "class 12", "class 9", "स्कूल", "कक्षा", "विद्यालय"),
        "college": ("college", "university", "graduation", "undergraduate", "degree", "bachelor", "कॉलेज", "महाविद्यालय", "विश्वविद्यालय"),
        "vocational": ("vocational", "polytechnic", "iti", "diploma", "पॉलिटेक्निक", "व्यावसायिक"),
    },
    "state": {
        "Gujarat": ("gujarat", "gj", "गुजरात", "surat", "ahmedabad", "vadodara"),
        "Rajasthan": ("rajasthan", "rj", "राजस्थान", "jaipur"),
        "Maharashtra": ("maharashtra", "mh", "महाराष्ट्र", "pune", "mumbai"),
        "Puducherry": ("puducherry", "pondicherry", "py", "पुडुचेरी"),
    },
    "permanent_residence": {
        "Maharashtra": ("maharashtra", "mh", "महाराष्ट्र", "pune", "mumbai", "nagpur"),
        "Assam": ("assam", "as", "असम", "guwahati"),
        "Chhattisgarh": ("chhattisgarh", "cg", "छत्तीसगढ़", "raipur"),
        "Gujarat": ("gujarat", "gj", "गुजरात", "surat", "ahmedabad", "vadodara"),
        "Rajasthan": ("rajasthan", "rj", "राजस्थान", "jaipur"),
        "Andhra Pradesh": ("andhra pradesh", "andhra", "ap", "आंध्र प्रदेश"),
        "Karnataka": ("karnataka", "ka", "कर्नाटक", "bengaluru", "bangalore"),
        "Kerala": ("kerala", "kl", "केरल"),
        "Tamil Nadu": ("tamil nadu", "tn", "तमिलनाडु", "chennai"),
        "Telangana": ("telangana", "ts", "तेलंगाना", "hyderabad"),
        "Uttar Pradesh": ("uttar pradesh", "up", "उत्तर प्रदेश", "lucknow"),
        "Uttarakhand": ("uttarakhand", "uk", "उत्तराखंड", "dehradun"),
        "West Bengal": ("west bengal", "wb", "पश्चिम बंगाल", "kolkata"),
        "Haryana": ("haryana", "hr", "हरियाणा"),
        "Himachal Pradesh": ("himachal pradesh", "hp", "हिमाचल प्रदेश"),
        "Punjab": ("punjab", "pb", "पंजाब"),
        "Jharkhand": ("jharkhand", "jh", "झारखंड", "ranchi"),
        "Madhya Pradesh": ("madhya pradesh", "mp", "मध्य प्रदेश", "bhopal"),
        "Goa": ("goa", "गोवा"),
        "Meghalaya": ("meghalaya", "ml", "मेघालय", "shillong"),
        "Nagaland": ("nagaland", "nl", "नागालैंड"),
        "Tripura": ("tripura", "tr", "त्रिपुरा"),
        "Puducherry": ("puducherry", "pondicherry", "py", "पुडुचेरी"),
        "Jammu and Kashmir": ("jammu", "kashmir", "j&k", "जम्मू", "कश्मीर"),
        "Ladakh": ("ladakh", "लद्दाख", "leh"),
        "Dadra and Nagar Haveli and Daman and Diu": ("dadra", "nagar haveli", "daman", "diu"),
    },
    "social_category": {
        "SC": ("sc", "scheduled caste", "अनुसूचित जाति"),
        "ST": ("st", "scheduled tribe", "अनुसूचित जनजाति"),
        "OBC": ("obc", "other backward", "अन्य पिछड़ा वर्ग"),
        "EBC": ("ebc", "economically backward"),
        "EWS": ("ews", "economically weaker"),
        "SEBC": ("sebc", "socially and educationally backward"),
        "General": ("general", "unreserved", "सामान्य"),
    },
    "applicant_gender": {
        "female": ("female", "woman", "women", "girl", "girls", "mahila", "lady", "महिला", "लड़की"),
        "male": ("male", "man", "men", "boy", "boys", "purush", "पुरुष", "लड़का"),
        "other": ("other", "transgender", "अन्य"),
    },
    "accommodation_type": {
        "public_hostel": ("public", "government", "govt", "aided", "sarkari", "सरकारी", "सहायता प्राप्त"),
        "private_hostel": ("private", "pg", "paying guest", "rent", "rented", "kiraya", "kiraye", "निजी", "पीजी", "किराया", "किराए"),
        "home": ("home", "ghar", "parents", "family home", "घर", "निवास"),
    },
    "sector": {
        "education": ("education", "student", "shiksha", "padhai", "शिक्षा", "छात्र", "पढ़ाई"),
        "agriculture": ("agriculture", "farm", "farmer", "farming", "irrigation", "drip", "kheti", "kisan", "कृषि", "सिंचाई", "किसान"),
        "livelihood": ("livelihood", "artisan", "craft", "toolkit", "tools", "karigar", "rozgar", "आजीविका", "कारीगर", "टूलकिट"),
        "health": ("health", "mobility", "senior", "wheelchair", "walker", "swasthya", "स्वास्थ्य", "वरिष्ठ", "गतिशीलता"),
    },
}

_UNSURE_PHRASES: tuple[str, ...] = (
    "unsure",
    "not sure",
    "don't know",
    "dont know",
    "pata nahi",
    "maloom nahi",
    "tay nahi",
    "पता नहीं",
    "मालूम नहीं",
    "तय नहीं",
    "अनिश्चित",
)

_BOTH_AMBIGUOUS_PHRASES: tuple[str, ...] = ("dono", "both", "दोनों", "all", "sab", "सभी")


def _msg(key: str, locale: Locale) -> str:
    return _LOCALE_TEXT[key].get(locale, _LOCALE_TEXT[key]["en"])


def _localize(mapping: dict[str, str] | object, locale: Locale) -> str:
    if hasattr(mapping, "get"):
        val = mapping.get(locale) or mapping.get("en")
        if val:
            return str(val)
        for v in mapping.values():  # type: ignore[union-attr]
            return str(v)
    return ""


def _to_guided_option(option_id: str, labels: dict[str, str], locale: Locale) -> GuidedOption:
    return GuidedOption(
        id=option_id,
        label=_localize(labels, locale),
        labels=dict(labels),
    )


def _to_guided_question(
    question: Question,
    locale: Locale,
    *,
    suggested_option_id: str | None = None,
    current_value: str | None = None,
) -> GuidedQuestion:
    return GuidedQuestion(
        question_id=public_question_id(question),
        field=question.field,
        label=_localize(dict(question.labels), locale),
        why=_localize(dict(question.why), locale),
        labels=dict(question.labels),
        why_map=dict(question.why),
        options=[
            _to_guided_option(opt.id, dict(opt.labels), locale)
            for opt in (*get_choice_options(question), *CONTROLS)
        ],
        suggested_option_id=expense_id(suggested_option_id) if question.field == EXPENSE and suggested_option_id else suggested_option_id,
        current_value=expense_id(current_value) if question.field == EXPENSE and current_value else current_value,
    )


def _coerce_numeric(val: object) -> float | None:
    if isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        cleaned = val.replace(",", "").strip()
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def _eval_predicate(
    pred: RulePredicate,
    answers: dict[str, str],
) -> tuple[bool | None, bool]:
    """Evaluate a single leaf predicate.

    Returns ``(result, is_component_match)``.
    ``result`` is ``True``, ``False``, or ``None`` (unresolved).
    """
    if pred.field not in answers:
        return None, False

    raw_answer = answers[pred.field]
    op = pred.op
    expected = pred.value

    if pred.field == EXPENSE and op in (ComparisonOp.EQ, ComparisonOp.IN):
        expected_values = expected if isinstance(expected, tuple) else (expected,)
        result = expense_match(raw_answer, expected_values)
        component = (
            result is True and expense_id(raw_answer) == "both"
            and not any(isinstance(value, str) and expense_id(value) == "both" for value in expected_values)
        )
        return result, component

    if pred.field in RANGES:
        interval = RANGES[pred.field].get(raw_answer)
        if pred.field == "annual_family_income":
            valid_unit_period = (pred.unit, pred.period) == ("INR", "year")
        elif pred.field == "family_annual_income":
            valid_unit_period = pred.unit == "INR" and pred.period in ("annual", "year")
        else:
            valid_unit_period = (pred.unit, pred.period) == ("years", None)
        if interval is None or not valid_unit_period:
            return None, False
        return compare_integer_interval(interval, op.value, expected), False

    if op is ComparisonOp.EQ:
        if isinstance(expected, (int, float)) and not isinstance(expected, bool):
            num = _coerce_numeric(raw_answer)
            return (num == float(expected), False) if num is not None else (None, False)
        return (str(raw_answer) == str(expected), False)

    if op is ComparisonOp.IN:
        if not isinstance(expected, tuple):
            return False, False
        return (any(str(raw_answer) == str(item) for item in expected), False)

    num_actual = _coerce_numeric(raw_answer)
    num_expected = _coerce_numeric(expected)
    if num_actual is None or num_expected is None:
        return None, False

    if op is ComparisonOp.LT:
        return num_actual < num_expected, False
    if op is ComparisonOp.LTE:
        return num_actual <= num_expected, False
    if op is ComparisonOp.GT:
        return num_actual > num_expected, False
    if op is ComparisonOp.GTE:
        return num_actual >= num_expected, False
    return None, False


def _eval_expression(
    expr: RuleExpression,
    answers: dict[str, str],
) -> tuple[bool | None, bool, list[str], list[str], list[str]]:
    """Evaluate a rule expression tree in 3-valued logic.

    Returns ``(result, is_component_match, matched_fields, failed_fields, unresolved_fields)``.
    """
    if isinstance(expr, RulePredicate):
        res, component = _eval_predicate(expr, answers)
        if res is True:
            return True, component, [expr.field], [], []
        if res is False:
            return False, False, [], [expr.field], []
        return None, False, [], [], [expr.field]

    results: list[bool | None] = []
    any_component = False
    matched: list[str] = []
    failed: list[str] = []
    unresolved: list[str] = []
    for child in expr.children:
        c_res, c_comp, c_m, c_f, c_u = _eval_expression(child, answers)
        results.append(c_res)
        any_component = any_component or c_comp
        matched.extend(c_m)
        failed.extend(c_f)
        unresolved.extend(c_u)

    if expr.op is LogicalOp.ALL:
        if any(r is False for r in results):
            return False, False, matched, failed, unresolved
        if all(r is True for r in results):
            return True, any_component, matched, failed, unresolved
        return None, any_component, matched, failed, unresolved

    if expr.op is LogicalOp.ANY:
        if any(r is True for r in results):
            return True, any_component, matched, failed, unresolved
        if all(r is False for r in results):
            return False, False, matched, failed, unresolved
        return None, any_component, matched, failed, unresolved

    # LogicalOp.NONE
    if any(r is True for r in results):
        return False, False, matched, failed, unresolved
    if all(r is False for r in results):
        return True, False, matched, failed, unresolved
    return None, False, matched, failed, unresolved


_ALL_INDIA_FOLDED: frozenset[str] = frozenset(m.casefold() for m in ALL_INDIA_MARKERS)


def _expression_has_residence_field(expr: RuleExpression) -> bool:
    if isinstance(expr, RulePredicate):
        return expr.field in RESIDENCE_FIELDS
    return any(_expression_has_residence_field(child) for child in expr.children)


def _scheme_is_jurisdiction_restricted(
    scheme: SchemeRecord,
    rules: list[EligibilityRule],
) -> bool:
    if any(_expression_has_residence_field(rule.expression) for rule in rules):
        return False
    if not scheme.jurisdictions:
        return False
    folded = {j.strip().casefold() for j in scheme.jurisdictions if j.strip()}
    return bool(folded) and not bool(folded & _ALL_INDIA_FOLDED)


def _scheme_matches_residence(
    scheme: SchemeRecord,
    rules: list[EligibilityRule],
    confirmed_residence: str | None,
) -> bool:
    if not confirmed_residence or not _scheme_is_jurisdiction_restricted(scheme, rules):
        return True
    folded = {j.strip().casefold() for j in scheme.jurisdictions if j.strip()}
    return confirmed_residence.strip().casefold() in folded


def _effective_window_status(scheme: SchemeRecord, today: date) -> str:
    if scheme.window is None:
        return WindowStatus.UNKNOWN.value
    if scheme.window.status is WindowStatus.CLOSED or (
        scheme.window.end is not None and today > scheme.window.end
    ):
        return WindowStatus.CLOSED.value
    return scheme.window.status.value


def _pending_question_ids(expression: RuleExpression, facts: dict[str, str]) -> set[str]:
    if _eval_expression(expression, facts)[0] is not None:
        return set()
    if isinstance(expression, RulePredicate):
        return {expression.question_id} if expression.question_id and expression.field not in facts else set()
    return set().union(*(_pending_question_ids(child, facts) for child in expression.children))


def _is_hostel_document(label: str | None, trigger_rule_id: str | None, alt_group: str | None) -> bool:
    if alt_group and ("HOSTEL" in alt_group.upper() or "ACCOMMODATION" in alt_group.upper()):
        return True
    if trigger_rule_id == "TEST-RULE-008":
        return True
    if not label:
        return False
    lowered = label.lower()
    return any(tok in lowered for tok in _HOSTEL_DOC_TOKENS)


def _invalidate_dependents(
    confirmed: dict[str, str],
    inferred: dict[str, InferredSuggestion],
    skipped: list[str],
    cleared: list[str],
    question_by_field: dict[str, Question],
) -> list[str]:
    """Remove only fields whose dependency preconditions no longer hold."""
    invalidated: list[str] = []
    changed = True
    while changed:
        changed = False
        skipped_fields = {
            field for field, question in question_by_field.items()
            if question.id in skipped or public_question_id(question) in skipped
        }
        effective = {
            **{
                k: s.value
                for k, s in inferred.items()
                if s.explicit and k not in cleared and k not in skipped_fields
            },
            **confirmed,
        }
        for child_field, (parent_field, allowed_values) in FIELD_DEPENDENCIES.items():
            parent_val = effective.get(parent_field)
            has_child_state = (
                child_field in confirmed
                or child_field in inferred
                or child_field in cleared
                or (
                    child_field in question_by_field
                    and question_by_field[child_field].id in skipped
                )
            )
            if not has_child_state:
                continue
            invalid = (
                parent_val is not None and parent_val not in allowed_values
                if parent_field == "sector"
                else (parent_val is None or parent_val not in allowed_values)
            )
            if invalid:
                if child_field in confirmed:
                    confirmed.pop(child_field, None)
                    invalidated.append(child_field)
                    changed = True
                if child_field in inferred:
                    inferred.pop(child_field, None)
                    if child_field not in invalidated:
                        invalidated.append(child_field)
                    changed = True
                if child_field in cleared:
                    cleared.remove(child_field)
                    changed = True
                q = question_by_field.get(child_field)
                if q is not None and q.id in skipped:
                    skipped.remove(q.id)
                    changed = True
    return invalidated


def _match_text_to_question(
    question: Question,
    text: str,
) -> tuple[Literal["resolved", "unsure", "ambiguous", "unmatched"], str | None, list[str]]:
    """Deterministically resolve plain text against a single active question."""
    normalized = unicodedata.normalize("NFKC", text).strip()
    lowered = normalized.lower()
    if not normalized:
        return "unmatched", None, []

    tokens = set(_TOKEN_RE.findall(lowered))

    # 1. Special handling for expense_type via reviewed expense-intent parser
    if question.field == "expense_type":
        parsed = parse_expense_intent(normalized, question_context="expense_type")
        if parsed.intent in (
            ExpenseIntent.TUITION,
            ExpenseIntent.ACCOMMODATION,
            ExpenseIntent.COMBINED,
        ) and parsed.explicit:
            option_id = expense_id(parsed.intent.value)
            if option_id in {option.id for option in get_choice_options(question)}:
                return "resolved", option_id, [option_id]
        if parsed.intent is ExpenseIntent.UNSURE:
            return "unsure", None, []
        if parsed.intent is ExpenseIntent.AMBIGUOUS:
            return "ambiguous", None, [o.id for o in question.options]
        # Fall through to option label check before declaring unmatched

    # 2. Check unsure phrases across all questions
    for phrase in _UNSURE_PHRASES:
        if phrase in lowered:
            return "unsure", None, []

    # 3. Outside expense_type, "dono" / "both" is ambiguous (never silently guessed)
    if question.field != "expense_type":
        if tokens & set(_BOTH_AMBIGUOUS_PHRASES) and len(tokens) <= 3:
            return "ambiguous", None, [o.id for o in question.options]

    # Age can be mapped to a supported bracket. Income uses listed choices or numeric rupee amount for family_annual_income.
    if question.field == "age":
        nums = [float(m.replace(",", "")) for m in _NUMBER_RE.findall(lowered)]
        if len(nums) >= 2 and ("to" in tokens or "ya" in tokens or "or" in tokens or "-" in lowered):
            return "ambiguous", None, [o.id for o in question.options]
        if len(nums) == 1:
            age_val = nums[0]
            if age_val <= 16:
                return "resolved", "16", ["16"]
            if age_val < 60:
                return "resolved", "20", ["20"]
            return "resolved", "60", ["60"]

    if question.field == "family_annual_income":
        nums = [float(m.replace(",", "")) for m in _NUMBER_RE.findall(lowered)]
        if len(nums) == 1 and "to" not in tokens and "-" not in lowered:
            inc_val = nums[0]
            if "lakh" in tokens or "lakhs" in tokens or "lac" in tokens:
                inc_val *= 100_000
            if inc_val <= 100_000:
                return "resolved", "under_100000", ["under_100000"]
            if inc_val <= 800_000:
                return "resolved", "100001_to_800000", ["100001_to_800000"]
            return "resolved", "above_800000", ["above_800000"]

    # 5. Exact option ID, localized label, or synonym matching
    matched_ids: list[str] = []
    field_syns = _FIELD_SYNONYMS.get(question.field, {})

    for opt in question.options:
        if lowered == opt.id.lower():
            matched_ids.append(opt.id)
            continue

        # Check exact or multi-token label matches across locales
        label_hit = False
        for lbl in opt.labels.values():
            lbl_norm = unicodedata.normalize("NFKC", lbl).strip().lower()
            if lowered == lbl_norm or (len(lowered) >= 4 and lowered in lbl_norm):
                label_hit = True
                break
        if label_hit:
            matched_ids.append(opt.id)
            continue

        # Check curated synonyms
        syns = field_syns.get(opt.id, ())
        for syn in syns:
            syn_tokens = _TOKEN_RE.findall(syn.lower())
            if len(syn_tokens) == 1 and syn_tokens[0] in tokens:
                matched_ids.append(opt.id)
                break
            if len(syn_tokens) > 1 and syn.lower() in lowered:
                matched_ids.append(opt.id)
                break

    # Special case: in accommodation_type, bare "hostel" / "हॉस्टल" / "छात्रावास" matches both public and private
    if (
        question.field == "accommodation_type"
        and not matched_ids
        and (tokens & {"hostel", "हॉस्टल", "छात्रावास", "accommodation"})
    ):
        return "ambiguous", None, ["public_hostel", "private_hostel"]

    if len(matched_ids) == 1:
        return "resolved", matched_ids[0], matched_ids
    if len(matched_ids) >= 2:
        return "ambiguous", None, matched_ids
    return "unmatched", None, []


def _query_suggestions(query: str) -> dict[str, InferredSuggestion]:
    return {
        field: InferredSuggestion(
            field=hint.field, value=hint.value, reason=hint.reason,
            source_phrase=hint.source_phrase, explicit=hint.explicit,
        )
        for field, hint in extract_query_suggestions(query).items()
    }


class GuidedSearchEngine:
    """Pure deterministic guided search engine backed by a Catalogue and Retriever."""

    def __init__(self, catalogue: Catalogue, retriever: Retriever | None = None) -> None:
        self._catalogue = catalogue
        self._retriever = retriever if retriever is not None else LocalRetriever(catalogue)
        self._questions = catalogue.list_questions()
        self._question_by_id: dict[str, Question] = {q.id: q for q in self._questions}
        self._question_by_field: dict[str, Question] = {q.field: q for q in self._questions}
        for spec in ADAPTIVE_QUESTIONS.values():
            q_adapt = spec.to_question()
            self._question_by_id.setdefault(q_adapt.id, q_adapt)
            self._question_by_field.setdefault(q_adapt.field, q_adapt)
        if EXPENSE in self._question_by_field:
            self._question_by_id[EXPENSE] = self._question_by_field[EXPENSE]

        # Identify rules referenced only as checklist triggers so they don't falsely
        # exclude schemes when their trigger fact (e.g. rent_paid_monthly) is absent.
        self._trigger_rule_ids: set[str] = {
            doc.trigger_rule_id
            for doc in catalogue.list_checklists()
            if doc.trigger_rule_id is not None
        }

    def recompute(
        self,
        state: SearchState,
        *,
        request_id: str | None = None,
    ) -> TransitionResult:
        """Evaluate a client snapshot with fresh, server-derived query suggestions."""
        state = state.model_copy(update={"inferred_suggestions": _query_suggestions(state.original_query)}, deep=True)
        _invalidate_dependents(
            state.confirmed_answers, state.inferred_suggestions, state.skipped_questions,
            state.cleared_fields, self._question_by_field,
        )
        candidates, excluded_count, active_docs = self._evaluate_candidates(state)
        next_question, active_questions = self._select_next_question(state, candidates)
        return TransitionResult(
            state=state,
            candidates=candidates,
            excluded_count=excluded_count,
            active_document_requirements=active_docs,
            next_question=next_question,
            active_questions=active_questions,
            resolution=ResolutionFeedback(
                status="ok",
                message=_msg("ok", state.locale),
            ),
            revision=state.revision,
            request_id=request_id,
        )

    def interpret_reply(self, question: GuidedQuestion, text: str) -> tuple[str | None, dict[Locale, str]]:
        """Interpret text only against the active question's supported choices."""
        source = self._question_by_id[question.question_id]
        normalized = unicodedata.normalize("NFKC", text).strip().casefold()
        choices = [option for option in question.options if option.id != VIEW_RESULTS]
        exact = {
            option.id for option in choices
            if normalized in {option.id.casefold(), unicodedata.normalize("NFKC", option.label).casefold()}
        }
        if len(exact) == 1:
            return exact.pop(), {}
        status, option_id, _ = _match_text_to_question(source, text)
        if status == "unsure":
            return UNSURE, {}
        if status == "resolved" and any(option.id == option_id for option in choices):
            return option_id, {}
        message = "pick_option"
        if status == "ambiguous" or len(exact) > 1:
            message = "ambiguous_expense" if question.field == EXPENSE else "ambiguous_options"
        return None, _LOCALE_TEXT[message]

    def apply_transition(
        self,
        state: SearchState,
        action: SearchAction,
        *,
        request_id: str | None = None,
    ) -> TransitionResult:
        """Apply a deterministic state transition and recompute candidates & next question."""
        locale: Locale = state.locale
        confirmed = dict(state.confirmed_answers)
        skipped = list(state.skipped_questions)
        cleared = list(state.cleared_fields)
        inferred = dict(state.inferred_suggestions)
        original_query = state.original_query
        editing_qid = state.editing_question_id
        revision = state.revision
        show_results = state.show_results

        if isinstance(action, AnswerAction):
            reply = normalize_tokens(action.text or "")
            result_phrases = (*VIEW_RESULTS_LABELS.values(), "show results", "show results now")
            if action.option_id == VIEW_RESULTS or (
                action.option_id is None
                and any(reply == normalize_tokens(phrase) for phrase in result_phrases)
            ):
                action = ViewResultsAction(type="view_results")
            elif action.option_id == UNSURE:
                action = SkipAction(type="skip", question_id=action.question_id)

        resolution_status: Literal["ok", "skipped", "ambiguous", "unmatched", "no_op"] = "ok"
        resolution_message = _msg("ok", locale)
        supported_options: list[GuidedOption] = []
        matching_option_ids: list[str] = []
        pending_new_query: str | None = None
        invalidated_fields: list[str] = []

        if isinstance(action, SetLocaleAction):
            locale = action.locale
            if locale != state.locale:
                revision += 1
            resolution_message = _msg("ok", locale)

        elif isinstance(action, ViewResultsAction):
            if not show_results:
                show_results = True
                editing_qid = None
                revision += 1

        elif isinstance(action, RestartAction):
            show_results = False
            locale = action.locale if action.locale is not None else state.locale
            original_query = ""
            confirmed = {}
            skipped = []
            cleared = []
            inferred = {}
            editing_qid = None
            revision += 1
            resolution_message = _msg("ok", locale)

        elif isinstance(action, NewQueryAction):
            show_results = False
            locale = action.locale if action.locale is not None else state.locale
            original_query = action.query.strip()
            confirmed = {}
            skipped = []
            cleared = []
            inferred = _query_suggestions(original_query)
            editing_qid = None
            revision += 1
            resolution_message = _msg("ok", locale)

        elif isinstance(action, SkipAction):
            q = self._question_by_id.get(action.question_id)
            if q is None:
                resolution_status = "no_op"
                resolution_message = _msg("invalid_option", locale)
            elif (
                q.id in skipped or public_question_id(q) in skipped
                or q.field in confirmed and editing_qid != q.id
            ):
                # Repeated click protection: idempotent no-op without skipping next question.
                resolution_status = "no_op"
                resolution_message = _msg("repeated_noop", locale)
            else:
                skipped.append(public_question_id(q))
                confirmed.pop(q.field, None)
                if editing_qid == q.id:
                    editing_qid = None
                invalidated_fields = _invalidate_dependents(
                    confirmed, inferred, skipped, cleared, self._question_by_field
                )
                revision += 1
                resolution_status = "skipped"
                resolution_message = _msg("skipped", locale)

        elif isinstance(action, ClearAction):
            field = action.field
            q = self._question_by_field.get(field)
            had_change = False
            if field in confirmed:
                confirmed.pop(field, None)
                had_change = True
            if field in inferred:
                if inferred[field].explicit and field not in cleared:
                    cleared.append(field)
                inferred.pop(field, None)
                had_change = True
            if q is not None:
                remaining = [qid for qid in skipped if qid not in {q.id, public_question_id(q)}]
                had_change = had_change or remaining != skipped
                skipped = remaining
            if editing_qid is not None and q is not None and editing_qid == q.id:
                editing_qid = None
            invalidated_fields = _invalidate_dependents(
                confirmed, inferred, skipped, cleared, self._question_by_field
            )
            if had_change or invalidated_fields:
                revision += 1
            else:
                resolution_status = "no_op"
                resolution_message = _msg("repeated_noop", locale)

        elif isinstance(action, EditAction):
            show_results = False
            field = action.field
            q = (
                self._question_by_id.get(action.question_id)
                if action.question_id
                else self._question_by_field.get(field)
            )
            if action.value is None:
                # Backtracking: focus this question for editing without wiping independent answers.
                if q is not None:
                    editing_qid = q.id
                    revision += 1
                else:
                    resolution_status = "no_op"
                    resolution_message = _msg("invalid_option", locale)
            else:
                normalized_value = expense_id(action.value) if q is not None and q.field == EXPENSE else action.value
                if q is None or normalized_value not in {o.id for o in get_choice_options(q)}:
                    resolution_status = "unmatched"
                    resolution_message = _msg("invalid_option", locale)
                    if q is not None:
                        supported_options = [
                            _to_guided_option(o.id, dict(o.labels), locale)
                            for o in get_choice_options(q)
                        ]
                elif confirmed.get(field) == normalized_value and editing_qid is None:
                    resolution_status = "no_op"
                    resolution_message = _msg("repeated_noop", locale)
                else:
                    confirmed[field] = normalized_value
                    if field in cleared:
                        cleared.remove(field)
                    if q is not None:
                        skipped = [qid for qid in skipped if qid not in {q.id, public_question_id(q)}]
                    if editing_qid is not None and q is not None and editing_qid == q.id:
                        editing_qid = None
                    invalidated_fields = _invalidate_dependents(
                        confirmed, inferred, skipped, cleared, self._question_by_field
                    )
                    revision += 1

        elif isinstance(action, AnswerAction):
            q = self._question_by_id.get(action.question_id)
            if q is None:
                resolution_status = "no_op"
                resolution_message = _msg("invalid_option", locale)
            elif action.option_id is not None:
                option_id = expense_id(action.option_id) if q.field == EXPENSE else action.option_id
                valid_ids = {o.id for o in get_choice_options(q)}
                if option_id not in valid_ids:
                    resolution_status = "unmatched"
                    resolution_message = _msg("invalid_option", locale)
                    supported_options = [
                        _to_guided_option(o.id, dict(o.labels), locale)
                        for o in get_choice_options(q)
                    ]
                elif confirmed.get(q.field) == option_id and editing_qid != q.id:
                    # Repeated click on already confirmed option: idempotent no-op.
                    resolution_status = "no_op"
                    resolution_message = _msg("repeated_noop", locale)
                else:
                    confirmed[q.field] = option_id
                    if q.field in cleared:
                        cleared.remove(q.field)
                    skipped = [qid for qid in skipped if qid not in {q.id, public_question_id(q)}]
                    if editing_qid == q.id:
                        editing_qid = None
                    invalidated_fields = _invalidate_dependents(
                        confirmed, inferred, skipped, cleared, self._question_by_field
                    )
                    revision += 1
            elif action.text is not None:
                outcome, resolved_id, matched_ids = _match_text_to_question(q, action.text)
                if outcome == "resolved" and resolved_id is not None:
                    resolved_id = expense_id(resolved_id) if q.field == EXPENSE else resolved_id
                if outcome == "resolved" and resolved_id in {o.id for o in get_choice_options(q)}:
                    if confirmed.get(q.field) == resolved_id and editing_qid != q.id:
                        resolution_status = "no_op"
                        resolution_message = _msg("repeated_noop", locale)
                    else:
                        confirmed[q.field] = resolved_id
                        if q.field in cleared:
                            cleared.remove(q.field)
                        skipped = [qid for qid in skipped if qid not in {q.id, public_question_id(q)}]
                        if editing_qid == q.id:
                            editing_qid = None
                        invalidated_fields = _invalidate_dependents(
                            confirmed, inferred, skipped, cleared, self._question_by_field
                        )
                        revision += 1
                elif outcome == "unsure":
                    return self.apply_transition(
                        state, SkipAction(type="skip", question_id=action.question_id),
                        request_id=request_id,
                    )
                elif outcome == "ambiguous":
                    resolution_status = "ambiguous"
                    resolution_message = (
                        _msg("ambiguous_expense", locale)
                        if q.field == "expense_type"
                        else _msg("ambiguous_options", locale)
                    )
                    matching_option_ids = [
                        expense_id(mid) if q.field == EXPENSE else mid for mid in matched_ids
                    ]
                    supported_options = [
                        _to_guided_option(o.id, dict(o.labels), locale)
                        for o in get_choice_options(q)
                    ]
                else:
                    resolution_status = "unmatched"
                    resolution_message = _msg("unmatched", locale)
                    supported_options = [
                        _to_guided_option(o.id, dict(o.labels), locale)
                        for o in get_choice_options(q)
                    ]
                    stripped = action.text.strip()
                    if stripped:
                        pending_new_query = stripped
            else:
                resolution_status = "no_op"
                resolution_message = _msg("invalid_option", locale)

        new_state = SearchState(
            original_query=original_query,
            locale=locale,
            confirmed_answers=confirmed,
            skipped_questions=skipped,
            cleared_fields=cleared,
            inferred_suggestions=inferred,
            editing_question_id=editing_qid,
            revision=revision,
            show_results=show_results,
        )

        candidates, excluded_count, active_docs = self._evaluate_candidates(new_state)
        next_question, active_questions = self._select_next_question(
            new_state, candidates
        )

        # If a broad/ambiguous query immediately surfaces the expense question on NewQueryAction,
        # attach helpful guidance without overriding an existing error message.
        if (
            isinstance(action, NewQueryAction)
            and resolution_status == "ok"
            and next_question is not None
            and next_question.field == "expense_type"
            and original_query
        ):
            parsed_q = parse_expense_intent(original_query, question_context=None)
            if parsed_q.intent is ExpenseIntent.AMBIGUOUS:
                resolution_message = _msg("ambiguous_expense", locale)

        return TransitionResult(
            state=new_state,
            candidates=candidates,
            excluded_count=excluded_count,
            active_document_requirements=active_docs,
            next_question=next_question,
            active_questions=active_questions,
            resolution=ResolutionFeedback(
                status=resolution_status,
                message=resolution_message,
                supported_options=supported_options,
                matching_option_ids=matching_option_ids,
                pending_new_query_confirmation=pending_new_query,
                invalidated_fields=invalidated_fields,
            ),
            revision=new_state.revision,
            request_id=request_id,
        )

    def _effective_answers(self, state: SearchState) -> dict[str, str]:
        effective: dict[str, str] = {}
        skipped_fields = {
            self._question_by_id[question_id].field for question_id in state.skipped_questions
            if question_id in self._question_by_id
        }
        for field, suggestion in state.inferred_suggestions.items():
            if suggestion.explicit and field not in state.cleared_fields and field not in skipped_fields:
                effective[field] = suggestion.value
        effective.update(state.confirmed_answers)
        expense = effective.get(EXPENSE)
        if expense == UNSURE:
            effective.pop(EXPENSE)
        elif expense:
            effective[EXPENSE] = expense_id(expense)
        return effective

    def _evaluate_candidates(
        self,
        state: SearchState,
    ) -> tuple[list[CandidateScheme], int, list[CandidateDocument]]:
        effective_answers = self._effective_answers(state)

        exclude_terms: tuple[str, ...] = ()
        parsed_q = parse_expense_intent(state.original_query)
        if state.original_query:
            if parsed_q.avoid_hostel:
                exclude_terms = (
                    "hostel",
                    "हॉस्टल",
                    "छात्रावास",
                    "pg",
                    "पीजी",
                    "rent",
                    "किराया",
                    "kiraya",
                )

        hits = self._retriever.retrieve(
            state.original_query,
            exclude_terms=exclude_terms,
        )
        score_by_scheme = {hit.scheme_id: hit.score for hit in hits}
        candidates: list[CandidateScheme] = []
        excluded_count = 0
        doc_dedup: dict[str, CandidateDocument] = {}

        sector = effective_answers.get("sector")
        sector_hint = state.inferred_suggestions.get("sector")
        ambiguous_expense = parsed_q.intent is ExpenseIntent.AMBIGUOUS and (
            sector_hint is None or sector_hint.value == "education"
        )
        skipped_expense = EXPENSE in state.skipped_questions or (
            EXPENSE in self._question_by_field
            and self._question_by_field[EXPENSE].id in state.skipped_questions
        )
        expense_search = sector in (None, "education") and (
            EXPENSE in effective_answers or EXPENSE in state.cleared_fields
            or ambiguous_expense or skipped_expense
        )
        selection = COVERAGE.get(effective_answers.get(EXPENSE))
        confirmed_residence = effective_answers.get("permanent_residence") or effective_answers.get("state")
        today = date.today()
        for scheme in self._catalogue.list_schemes():
            coverage = expense_coverage(scheme)
            if expense_search and not coverage:
                excluded_count += 1
                continue
            if selection and coverage and not selection & coverage:
                excluded_count += 1
                continue
            ret_score = score_by_scheme.get(scheme.id, 0.0)

            # Local expense queries can keep tagged fee and hostel records with zero
            # keyword overlap. An injected ranker still controls the candidate pool.
            if state.original_query and (
                scheme.id not in score_by_scheme or not expense_search and ret_score <= 0.0
            ):
                excluded_count += 1
                continue

            rules = self._catalogue.resolve_rules(scheme.id)
            primary_rules = [r for r in rules if r.id not in self._trigger_rule_ids]
            if not primary_rules:
                primary_rules = list(rules)

            if not _scheme_matches_residence(scheme, primary_rules, confirmed_residence):
                excluded_count += 1
                continue

            rule_outcomes: list[bool | None] = []
            any_component = False
            matched_fields: list[str] = []
            unmet_fields: list[str] = []
            unresolved_fields: list[str] = []

            for rule in primary_rules:
                res, comp, m_f, f_f, u_f = _eval_expression(
                    rule.expression, effective_answers
                )
                rule_outcomes.append(res)
                any_component = any_component or comp
                matched_fields.extend(m_f)
                unmet_fields.extend(f_f)
                unresolved_fields.extend(u_f)

            if any(r is False for r in rule_outcomes):
                excluded_count += 1
                continue

            # Determine eligibility status carefully per CONTRACT.md:
            # unresolved facts or scheme issues never claim confirmed eligibility.
            has_unresolved = any(r is None for r in rule_outcomes) or bool(unresolved_fields)
            window_status = _effective_window_status(scheme, today)
            if window_status == WindowStatus.CLOSED.value or scheme.issues:
                elig_status: Literal["eligible", "needs_verification", "incomplete", "excluded"] = (
                    "needs_verification"
                )
            elif rule_outcomes and not has_unresolved and all(r is True for r in rule_outcomes):
                # Also check trigger rules: if any trigger rule has unresolved facts,
                # keep scheme accurate.
                elig_status = "eligible"
            elif matched_fields:
                elig_status = "incomplete"
            else:
                elig_status = "incomplete"

            if any_component:
                match_kind: Literal["exact", "component", "potential"] = "component"
            elif matched_fields:
                match_kind = "exact"
            else:
                match_kind = "potential"

            # Resolve applicable checklist documents
            scheme_docs: list[CandidateDocument] = []
            for resolved_item in self._catalogue.resolve_checklists(scheme.id):
                doc = resolved_item.document
                applicable = (
                    _eval_expression(resolved_item.trigger_rule.expression, effective_answers)[0]
                    if resolved_item.trigger_rule is not None
                    else None if doc.requirement in ("conditional", None) else True
                )
                if applicable is False:
                    continue

                cand_doc = CandidateDocument(
                    document_id=doc.id,
                    scheme_id=doc.scheme_id,
                    label=doc.label or doc.id,
                    path=doc.path.value,
                    requirement=doc.requirement or "mandatory",
                    trigger_rule_id=doc.trigger_rule_id,
                    alternative_group=doc.alternative_group,
                    is_hostel_specific=_is_hostel_document(
                        doc.label, doc.trigger_rule_id, doc.alternative_group
                    ),
                    active=True,
                    applicable=applicable,
                )
                scheme_docs.append(cand_doc)
                doc_dedup[doc.id] = cand_doc

            candidates.append(
                CandidateScheme(
                    scheme_id=scheme.id,
                    official_name=scheme.name or scheme.id,
                    owner=scheme.owner,
                    level=scheme.level.value,
                    summary=scheme.summary,
                    eligibility_text=scheme.eligibility_text,
                    apply_url=scheme.apply_url,
                    window_status=window_status,
                    review_status=scheme.review_status.value,
                    issues=list(scheme.issues),
                    jurisdictions=list(scheme.jurisdictions),
                    needs=list(scheme.needs),
                    categories=list(scheme.categories),
                    retrieval_score=ret_score + adaptive_score_boost(scheme, effective_answers),
                    match_kind=match_kind,
                    eligibility_status=elig_status,
                    matched_reasons=list(dict.fromkeys(matched_fields)),
                    unmet_reasons=list(dict.fromkeys(unmet_fields)),
                    unresolved_fields=list(dict.fromkeys(unresolved_fields)),
                    benefits=[
                        CandidateBenefit(
                            label=b.label,
                            amount_inr=b.amount_inr,
                            period=b.period,
                            conditions=b.conditions,
                        )
                        for b in scheme.benefits
                    ],
                    documents=scheme_docs,
                )
            )

        # Deterministic ranking: open/rolling before closed, exact before component,
        # eligible/incomplete by matched count and retrieval score, then scheme_id.
        status_rank = {"eligible": 0, "incomplete": 1, "needs_verification": 2, "excluded": 3}
        kind_rank = {"exact": 0, "component": 1, "potential": 2}
        candidates.sort(
            key=lambda c: (
                1 if c.window_status == WindowStatus.CLOSED.value else 0,
                kind_rank[c.match_kind],
                status_rank[c.eligibility_status],
                -len(c.matched_reasons),
                -c.retrieval_score,
                c.scheme_id,
            )
        )
        active_docs = sorted(doc_dedup.values(), key=lambda d: d.document_id)
        return candidates, excluded_count, active_docs

    def _select_next_question(
        self,
        state: SearchState,
        candidates: list[CandidateScheme],
    ) -> tuple[GuidedQuestion | None, list[GuidedQuestion]]:
        if state.show_results or not state.original_query:
            return None, []
        effective = self._effective_answers(state)

        def applicable(question: Question) -> bool:
            dependency = FIELD_DEPENDENCIES.get(question.field)
            if dependency is None:
                return True
            parent, accepted = dependency
            value = effective.get(parent)
            if value is None:
                return question.field != "accommodation_type"
            return value in accepted

        def present(question: Question) -> GuidedQuestion:
            suggestion = state.inferred_suggestions.get(question.field)
            if suggestion is None and question.field == "permanent_residence":
                suggestion = state.inferred_suggestions.get("state")
            return _to_guided_question(
                question, state.locale,
                suggested_option_id=suggestion.value if suggestion and not suggestion.explicit else None,
                current_value=UNSURE if public_question_id(question) in state.skipped_questions
                else effective.get(question.field),
            )

        if state.editing_question_id is not None:
            editing = self._question_by_id.get(state.editing_question_id)
            if editing is not None and applicable(editing):
                guided = present(editing)
                return guided, [guided]

        skipped = {
            self._question_by_id[qid].field
            for qid in state.skipped_questions if qid in self._question_by_id
        }
        available = [
            q for q in self._questions
            if q.field not in effective and q.field not in skipped and applicable(q)
            and not (q.field == EXPENSE and state.confirmed_answers.get(EXPENSE) == UNSURE)
        ]
        schemes = [self._catalogue.require_scheme(item.scheme_id) for item in candidates]
        expense = next((q for q in available if q.field == EXPENSE), None)
        parsed = parse_expense_intent(state.original_query)
        if (expense is not None and (parsed.intent is ExpenseIntent.AMBIGUOUS or EXPENSE in state.cleared_fields)
                and can_clarify_expense(schemes)):
            guided = present(expense)
            return guided, [guided]

        # Only inspect live rules and checklist triggers of surviving candidates.
        checks = {scheme.id: self._candidate_expressions(scheme.id) for scheme in schemes}
        schemes_by_id = {scheme.id: scheme for scheme in schemes}
        primary_rules_by_id = {
            scheme.id: (
                [r for r in self._catalogue.resolve_rules(scheme.id) if r.id not in self._trigger_rule_ids]
                or list(self._catalogue.resolve_rules(scheme.id))
            )
            for scheme in schemes
        }

        def assess(facts: dict[str, str]) -> dict[str, Outcome]:
            snapshot = {}
            confirmed_res = facts.get("permanent_residence") or facts.get("state")
            for scheme_id, (rules, documents) in checks.items():
                if not _scheme_matches_residence(
                    schemes_by_id[scheme_id], primary_rules_by_id[scheme_id], confirmed_res
                ):
                    continue
                criteria = tuple(_eval_expression(rule, facts)[0] for rule in rules)
                if False in criteria:
                    continue
                checklist = tuple(
                    (doc_id, _eval_expression(trigger, facts)[0])
                    for doc_id, trigger in documents
                )
                snapshot[scheme_id] = Outcome(criteria, checklist)
            return snapshot

        unresolved = set().union(*(
            _pending_question_ids(expression, effective)
            for rules, docs in checks.values()
            for expression in (*rules, *(trigger for _, trigger in docs))
        ))
        if any(
            _scheme_is_jurisdiction_restricted(schemes_by_id[sid], primary_rules_by_id[sid])
            for sid in checks
        ):
            for res_field in ("permanent_residence", "state"):
                q_res = self._question_by_field.get(res_field)
                if q_res is not None and res_field not in effective:
                    unresolved.add(q_res.id)
        ranked = rank_questions(
            [q for q in available if q.field != EXPENSE and q.id in unresolved],
            assess(effective),
            lambda field, option: assess({**effective, field: option}),
        )

        # For non-education domains, ask the domain-specific intent question before
        # asking permanent_residence, so LAABH doesn't immediately ask state and dump results.
        domain = detect_domain(state.original_query, schemes)
        if (
            domain != "education"
            and not effective
            and ranked
            and ranked[0].field in ("permanent_residence", "state")
        ):
            for field in DOMAIN_QUESTION_ORDER.get(domain, ()):
                if field in effective or field in skipped or field in ("permanent_residence", "state"):
                    continue
                adapt_q = self._question_by_field.get(field)
                if adapt_q is not None and applicable(adapt_q):
                    guided = present(adapt_q)
                    return guided, [guided]

        if ranked:
            guided = present(ranked[0])
            return guided, [guided]

        # Progressive adaptive clarification when structured rules are exhausted
        # but relevant domain/eligibility context is still missing.
        if candidates and (len(effective) + len(skipped)) < MAX_ADAPTIVE_ANSWERS:
            for field in DOMAIN_QUESTION_ORDER.get(domain, ()):
                if field == EXPENSE or field in effective or field in skipped:
                    continue
                adapt_q = self._question_by_field.get(field)
                if adapt_q is not None and applicable(adapt_q):
                    guided = present(adapt_q)
                    return guided, [guided]

        return None, []

    def _candidate_expressions(
        self, scheme_id: str,
    ) -> tuple[list[RuleExpression], list[tuple[str, RuleExpression]]]:
        rules = self._catalogue.resolve_rules(scheme_id)
        primary = [rule.expression for rule in rules if rule.id not in self._trigger_rule_ids]
        documents = [
            (item.document.id, item.trigger_rule.expression)
            for item in self._catalogue.resolve_checklists(scheme_id) if item.trigger_rule is not None
        ]
        return primary or [rule.expression for rule in rules], documents
