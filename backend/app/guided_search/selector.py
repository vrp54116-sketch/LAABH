"""Stable controls, expense coverage and outcome scoring shared by guided search."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from fractions import Fraction
from math import inf

from app.catalogue import Question, QuestionOption, SchemeRecord

EXPENSE = "expense_type"
UNSURE = "unsure"
VIEW_RESULTS = "view_results"
VIEW_RESULTS_LABELS = {
    "en": "View results now", "hi": "अभी परिणाम देखें", "hi-Latn": "Abhi results dekhein",
}
CONTROLS = (
    QuestionOption(UNSURE, {"en": "Not sure", "hi": "पता नहीं", "hi-Latn": "Pata nahi"}),
    QuestionOption(VIEW_RESULTS, VIEW_RESULTS_LABELS),
)
CONTROL_IDS = {option.id for option in CONTROLS}
EXPENSE_ALIASES = {"accommodation": "living", "combined": "both"}
COVERAGE = {"tuition": {"tuition"}, "living": {"living"}, "both": {"tuition", "living"}}
TAGS = {
    "tuition": {"tuition", "exam-fees"},
    "living": {"living", "accommodation", "hostel", "hostel-fees", "rent-support"},
}
RANGES = {
    "age": {"16": (0, 16), "20": (17, 59), "60": (60, inf)},
    "annual_family_income": {
        "250000": (0, 250_000), "300000": (250_001, 300_000),
        "350000": (300_001, 350_000), "over_350000": (350_001, inf),
    },
    "family_annual_income": {
        "under_100000": (0, 100_000),
        "100001_to_800000": (100_001, 800_000),
        "above_800000": (800_001, inf),
    },
}
SENSITIVITY = {
    "education_stage": 0, "sector": 0,
    "state": 1, "permanent_residence": 1, "social_category": 1, "applicant_gender": 1,
    "accommodation_type": 1, "age": 2,
    "annual_family_income": 3, "family_annual_income": 3,
}


def expense_id(value: str) -> str:
    return EXPENSE_ALIASES.get(value, value)


def supported_options(question: Question) -> tuple[QuestionOption, ...]:
    options = {}
    for option in question.options:
        key = expense_id(option.id) if question.field == EXPENSE else option.id
        if key in CONTROL_IDS:
            continue
        if question.field in RANGES and key not in RANGES[question.field]:
            continue
        if question.field == EXPENSE and key not in COVERAGE:
            continue
        options[key] = QuestionOption(key, option.labels)
    return tuple(options.values())


def public_question_id(question: Question) -> str:
    return EXPENSE if question.field == EXPENSE else question.id


def expense_coverage(scheme: SchemeRecord) -> frozenset[str]:
    tags = set(scheme.categories) | set(scheme.needs)
    return frozenset(group for group, values in TAGS.items() if tags & values)


def can_clarify_expense(schemes: list[SchemeRecord]) -> bool:
    coverage = {expense_coverage(scheme) for scheme in schemes} - {frozenset()}
    return len(coverage) > 1 and {"tuition", "living"} <= set().union(*coverage)


def expense_match(choice: str, expected: tuple[object, ...]) -> bool | None:
    actual = COVERAGE.get(expense_id(choice))
    if actual is None:
        return None
    groups = [COVERAGE[expense_id(value)] for value in expected
              if isinstance(value, str) and expense_id(value) in COVERAGE]
    if any(group <= actual for group in groups):
        return True
    return False if len(groups) == len(expected) else None


@dataclass(frozen=True)
class Outcome:
    """A surviving candidate's recorded decisions before or after simulation."""

    criteria: tuple[bool | None, ...]
    checklist: tuple[tuple[str, bool | None], ...]


def rank_questions(
    questions: list[Question],
    before: Mapping[str, Outcome],
    simulate: Callable[[str, str], Mapping[str, Outcome]],
) -> list[Question]:
    scored = []
    for question in questions:
        options = supported_options(question)
        impact = resolved = 0
        for option in options:
            after = simulate(question.field, option.id)
            for scheme_id, original in before.items():
                followup = after.get(scheme_id)
                checklist_changed = followup is None or followup.checklist != original.checklist
                impact += checklist_changed
                resolved += checklist_changed or (
                    followup is not None and followup.criteria != original.criteria
                )
        if resolved:
            count = len(options)
            scored.append((
                -Fraction(impact, count), -Fraction(resolved, count),
                SENSITIVITY.get(question.field, 2), count, question.id, question,
            ))
    return [question for *_, question in sorted(scored, key=lambda item: item[:-1])]
