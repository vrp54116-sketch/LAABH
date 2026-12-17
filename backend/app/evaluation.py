"""Generate blind predictions, then score them in a separate local invocation."""

import argparse
import json
from collections import Counter
from pathlib import Path
from time import perf_counter
from typing import Literal

from pydantic import Field, ValidationError, model_validator

from app.evaluation_inputs import (
    Action, AnswerLabel, EvaluationRecord, JsonlQueries, QueryAdapter, QueryCase, Text, read_jsonl,
)

type Mode = Literal["local", "param2"]
type DataMode = Literal["sample", "real"]
MODES: tuple[Mode, ...] = ("local", "param2")


class Prediction(EvaluationRecord):
    case_id: Text
    scheme_ids: list[Text]
    action: Action | None
    next_question_field: Text | None
    elapsed_ms: float = Field(ge=0)
    mode: Mode
    failure: Text | None

    @model_validator(mode="after")
    def check_outcome(self):
        if (self.action is None) != (self.failure is not None):
            raise ValueError("Require either an action or a failure")
        if (self.action == "clarify") != (self.next_question_field is not None):
            raise ValueError("Only clarify should have a next question field")
        if self.action not in ("results", "manual_review") and self.scheme_ids:
            raise ValueError("Only results and manual_review should have scheme IDs")
        return self


class ModeRun(EvaluationRecord):
    mode: Mode
    status: Literal["measured", "unmeasured"]
    reason: Text | None = None
    predictions: list[Prediction] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_predictions(self):
        if self.status == "unmeasured" and self.predictions:
            raise ValueError("An unmeasured mode cannot contain predictions")
        ids = set()
        for item in self.predictions:
            if item.mode != self.mode or item.case_id in ids:
                raise ValueError("Wrong mode or duplicate prediction case_id")
            ids.add(item.case_id)
        return self


class PredictionRun(EvaluationRecord):
    data_mode: DataMode
    local: ModeRun
    param2: ModeRun

    @model_validator(mode="after")
    def check_modes(self):
        if self.local.mode != "local" or self.param2.mode != "param2":
            raise ValueError("Mode envelope does not match predictions")
        return self


def search_payload(case: QueryCase) -> dict:
    # Only scalar, confirmed form values can be sent to /api/search.
    answers = {
        key: str(value) for key, value in case.profile.items()
        if key != "held_document_ids" and type(value) in (str, int, float)
    }
    return {
        "query": case.query,
        "locale": case.language if case.language in ("en", "hi", "hi-Latn") else "en",
        "answers": answers,
        "skipped_fields": [],
        "revision": 1,
        "show_results": False,
    }


def run_mode(
    cases: list[QueryCase], mode: Mode, data_mode: DataMode, *, app_factory=None,
) -> ModeRun:
    from fastapi.testclient import TestClient

    from app.api_models import SearchResponse
    from app.main import create_app
    from app.settings import load_settings

    settings = load_settings().model_copy(update={
        "laabh_data_mode": data_mode, "laabh_search_mode": mode,
    })
    application = (app_factory or create_app)(settings_loader=lambda: settings)
    with TestClient(application, raise_server_exceptions=False) as client:
        if application.state.index is None:
            return ModeRun(mode=mode, status="unmeasured", reason=application.state.warning)
        predictions = []
        for case in cases:
            # An independent search session per case also avoids cross-case embedding cache hits.
            client.cookies.clear()
            started = perf_counter()
            response = client.post("/api/search", json=search_payload(case))
            elapsed = (perf_counter() - started) * 1000
            common = {"case_id": case.case_id, "mode": mode, "elapsed_ms": elapsed}
            if response.status_code != 200:
                predictions.append(Prediction(
                    **common, action=None, next_question_field=None,
                    scheme_ids=[], failure=f"http_{response.status_code}",
                ))
                continue
            try:
                reply = SearchResponse.model_validate_json(response.content)
            except ValidationError:
                predictions.append(Prediction(
                    **common, action=None, next_question_field=None,
                    scheme_ids=[], failure="invalid_search_response",
                ))
                continue
            predictions.append(Prediction(
                **common,
                action=None if reply.action == "unavailable" else reply.action,
                next_question_field=reply.question.field if reply.question else None,
                scheme_ids=list(dict.fromkeys(item.id for item in reply.results)),
                failure="search_unavailable" if reply.action == "unavailable" else None,
            ))
    return ModeRun(mode=mode, status="measured", predictions=predictions)


def predict(adapter: QueryAdapter, data_mode: DataMode, mode: str) -> PredictionRun:
    cases = list(adapter.read_queries())
    if not cases:
        raise ValueError("Query input is empty")
    if len({case.case_id for case in cases}) != len(cases):
        raise ValueError("Query input contains duplicate case IDs")
    runs = {
        name: run_mode(cases, name, data_mode) if mode in ("both", name)
        else ModeRun(mode=name, status="unmeasured", reason="not_requested")
        for name in MODES
    }
    return PredictionRun(data_mode=data_mode, **runs)


def rate(numerator: int, denominator: int) -> dict:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "value": numerator / denominator if denominator else "unavailable",
    }


def score_cases(
    cases: list[QueryCase], labels: dict[str, AnswerLabel], predictions: dict[str, Prediction],
) -> dict:
    missing_labels = []
    unreviewed = Counter()
    missing_predictions = []
    errors = {}
    reviewed = answerable = hits = clarifications = clarify_hits = no_matches = no_match_hits = 0
    recommendations = forbidden = affected = 0
    for case in cases:
        case_id = case.case_id
        prediction = predictions.get(case_id)
        if prediction is None:
            missing_predictions.append(case_id)
        elif prediction.failure:
            errors[case_id] = prediction.failure
        label = labels.get(case_id)
        if label is None:
            missing_labels.append(case_id)
            continue
        if label.review_status != "reviewed":
            unreviewed[label.review_status] += 1
            continue

        reviewed += 1
        ids = list(dict.fromkeys(prediction.scheme_ids)) if prediction and not prediction.failure else []
        action = prediction.action if prediction and not prediction.failure else None
        if label.acceptable_ids:
            answerable += 1
            hits += bool(set(ids[:3]).intersection(label.acceptable_ids))
        if label.expected_action == "clarify":
            clarifications += 1
            clarify_hits += (
                prediction is not None and action == "clarify"
                and prediction.next_question_field in label.acceptable_fields
            )
        if label.expected_action == "no_match":
            no_matches += 1
            no_match_hits += action == "no_match"
        count = len(set(ids).intersection(label.forbidden_ids))
        recommendations += len(ids)
        forbidden += count
        affected += count > 0

    return {
        "query_cases": len(cases),
        "reviewed_cases": reviewed,
        "exclusions": {"missing_labels": missing_labels, "unreviewed_by_status": dict(unreviewed)},
        "missing_predictions": missing_predictions,
        "errors": errors,
        "top_three_hit_rate": rate(hits, answerable),
        "clarification_accuracy": rate(clarify_hits, clarifications),
        "no_match_accuracy": rate(no_match_hits, no_matches),
        "known_ineligible_recommendations": rate(forbidden, recommendations),
        "cases_with_known_ineligible_recommendations": rate(affected, reviewed),
    }


def score(cases: list[QueryCase], labels: list[AnswerLabel], run: PredictionRun) -> dict:
    case_ids = {case.case_id for case in cases}
    by_id = {label.case_id: label for label in labels}
    languages: dict[str, list[QueryCase]] = {}
    for case in cases:
        languages.setdefault(case.language, []).append(case)
    modes = {}
    for item in (run.local, run.param2):
        if item.status == "unmeasured":
            modes[item.mode] = {"status": item.status, "reason": item.reason}
            continue
        predictions = {prediction.case_id: prediction for prediction in item.predictions}
        modes[item.mode] = {
            "status": item.status,
            "predictions_without_query": sorted(predictions.keys() - case_ids),
            "overall": score_cases(cases, by_id, predictions),
            "by_language": {
                lang: score_cases(group, by_id, predictions) for lang, group in languages.items()
            },
        }
    return {
        "dataset": "synthetic_development" if run.data_mode == "sample" else "team_handoff",
        "labels_without_query": sorted(by_id.keys() - case_ids),
        "modes": modes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    generate = commands.add_parser("predict")
    scoring = commands.add_parser("score")
    for command in (generate, scoring):
        command.add_argument("--queries", type=Path, required=True)
    generate.add_argument("--output", type=Path, required=True)
    generate.add_argument("--mode", choices=(*MODES, "both"), default="both")
    generate.add_argument("--data-mode", choices=("sample", "real"), default="sample")
    scoring.add_argument("--answers", type=Path, required=True)
    scoring.add_argument("--predictions", type=Path, required=True)
    args = parser.parse_args()
    adapter = JsonlQueries(args.queries)
    try:
        if args.command == "predict":
            if args.output.exists():
                raise ValueError("Prediction output already exists. Choose a new file.")
            run = predict(adapter, args.data_mode, args.mode)
            with args.output.open("x", encoding="utf-8") as output:
                output.write(run.model_dump_json(indent=2) + "\n")
        else:
            # Load saved predictions before opening the separate label file.
            try:
                run = PredictionRun.model_validate_json(args.predictions.read_bytes())
            except ValidationError:
                raise ValueError("Invalid prediction artifact") from None
            cases = list(adapter.read_queries())
            labels = list(read_jsonl(args.answers, AnswerLabel))
            print(json.dumps(score(cases, labels, run), indent=2, ensure_ascii=False))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Evaluation error: {exc}\n")


if __name__ == "__main__":
    main()
