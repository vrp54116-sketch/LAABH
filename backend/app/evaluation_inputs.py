"""Evaluation input contract. These records are independent of the catalogue."""

from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError

type Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
type Action = Literal["clarify", "results", "no_match", "manual_review"]


class EvaluationRecord(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class CaseRecord(EvaluationRecord):
    case_id: Text


class QueryCase(CaseRecord):
    language: Text
    query: Text
    profile: dict[Text, object]
    test_group: Text


class AnswerLabel(CaseRecord):
    acceptable_ids: list[Text]
    forbidden_ids: list[Text]
    expected_action: Action
    acceptable_fields: list[Text]
    evidence_ids: list[Text]
    rationale: str
    review_status: Text


class QueryAdapter(Protocol):
    def read_queries(self) -> Iterator[QueryCase]: ...


class JsonlQueries:
    def __init__(self, path: Path):
        self.path = path

    def read_queries(self) -> Iterator[QueryCase]:
        return read_jsonl(self.path, QueryCase)


def read_jsonl[T: CaseRecord](path: Path, model: type[T]) -> Iterator[T]:
    ids = set()
    with path.open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                row = model.model_validate_json(line)
            except ValidationError:
                raise ValueError(f"{path}:{line_number}: invalid {model.__name__} record") from None
            if row.case_id in ids:
                raise ValueError(f"{path}:{line_number}: duplicate case_id")
            ids.add(row.case_id)
            yield row
