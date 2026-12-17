from pathlib import Path

import pytest

from app.evaluation import ModeRun, Prediction, PredictionRun, run_mode, score
from app.evaluation_inputs import AnswerLabel, JsonlQueries, QueryCase


def test_offline_scores_have_hand_computable_denominators():
    languages = {
        "hit": "en", "rank_four": "en", "missing": "en",
        "right_question": "hi", "wrong_question": "hi",
        "no_match": "hi", "failed": "hi", "draft": "en", "unlabelled": "en",
    }
    cases = [
        QueryCase(case_id=key, language=language, query="Fictional", profile={}, test_group="test")
        for key, language in languages.items()
    ]

    def label(key, action, *, acceptable=(), forbidden=(), fields=(), status="reviewed"):
        return AnswerLabel(
            case_id=key, acceptable_ids=list(acceptable), forbidden_ids=list(forbidden),
            expected_action=action, acceptable_fields=list(fields), evidence_ids=[],
            rationale="Synthetic scorer check", review_status=status,
        )

    def prediction(key, action, ids=(), *, field=None, failure=None):
        return Prediction(
            case_id=key, mode="local", action=action, scheme_ids=list(ids),
            next_question_field=field, elapsed_ms=0, failure=failure,
        )

    labels = [
        label("hit", "results", acceptable=("A", "B"), forbidden=("X",)),
        label("rank_four", "results", acceptable=("D",), forbidden=("X",)),
        label("missing", "results", acceptable=("A",)),
        label("right_question", "clarify", fields=("expense_type", "education_stage")),
        label("wrong_question", "clarify", fields=("expense_type",)),
        label("no_match", "no_match"),
        label("failed", "no_match"),
        label("draft", "results", acceptable=("Z",), forbidden=("X",), status="draft"),
        label("orphan_label", "no_match"),
    ]
    predictions = [
        prediction("hit", "results", ("X", "X", "B", "A")),
        prediction("rank_four", "results", ("A", "A", "B", "C", "D", "X")),
        prediction("right_question", "clarify", field="education_stage"),
        prediction("wrong_question", "clarify", field="state"),
        prediction("no_match", "no_match"),
        prediction("failed", None, failure="search_unavailable"),
        prediction("draft", "results", ("X",)),
        prediction("unlabelled", "results", ("X",)),
        prediction("orphan_prediction", "no_match"),
    ]
    report = score(cases, labels, PredictionRun(
        data_mode="sample",
        local=ModeRun(mode="local", status="measured", predictions=predictions),
        param2=ModeRun(mode="param2", status="unmeasured", reason="index_unavailable"),
    ))
    local = report["modes"]["local"]
    overall = local["overall"]
    assert overall["top_three_hit_rate"] == {"numerator": 1, "denominator": 3, "value": 1 / 3}
    assert overall["clarification_accuracy"] == {"numerator": 1, "denominator": 2, "value": 0.5}
    assert overall["no_match_accuracy"] == {"numerator": 1, "denominator": 2, "value": 0.5}
    assert overall["known_ineligible_recommendations"] == {
        "numerator": 2, "denominator": 8, "value": 0.25,
    }
    assert overall["cases_with_known_ineligible_recommendations"] == {
        "numerator": 2, "denominator": 7, "value": 2 / 7,
    }
    assert overall["missing_predictions"] == ["missing"]
    assert overall["errors"] == {"failed": "search_unavailable"}
    assert overall["exclusions"] == {
        "missing_labels": ["unlabelled"], "unreviewed_by_status": {"draft": 1},
    }
    assert local["by_language"]["en"]["no_match_accuracy"] == {
        "numerator": 0, "denominator": 0, "value": "unavailable",
    }
    assert local["by_language"]["hi"]["clarification_accuracy"] == overall["clarification_accuracy"]
    assert report["labels_without_query"] == ["orphan_label"]
    assert local["predictions_without_query"] == ["orphan_prediction"]
    assert report["modes"]["param2"] == {"status": "unmeasured", "reason": "index_unavailable"}


def test_jsonl_query_adapter_rejects_duplicate_ids(tmp_path):
    path = tmp_path / "queries.jsonl"
    record = QueryCase(case_id="synthetic", language="en", query="Need help", profile={}, test_group="test")
    path.write_text((record.model_dump_json() + "\n") * 2, encoding="utf-8")
    with pytest.raises(ValueError, match=":2: duplicate case_id"):
        list(JsonlQueries(path).read_queries())


def test_runner_uses_real_route_and_keeps_provider_failure_distinct(tmp_path, monkeypatch):
    from app.embeddings import EmbeddingError, EmbeddingErrorCategory
    from app.indexing import Param2Limits, build_index
    from app.main import create_app
    from app.settings import Settings

    project = Path(__file__).resolve().parents[2]
    queries = list(JsonlQueries(project / "fixtures/evaluation/queries.jsonl").read_queries())
    cases = [queries[0], queries[6]]

    class FakeEmbedder:
        def __init__(self):
            self.query_texts = []

        def embed(self, texts, role):
            if role == "query":
                self.query_texts.extend(texts)
                if "telescope" in texts[0]:
                    raise EmbeddingError(EmbeddingErrorCategory.TIMEOUT)
            return [[1.0, 0.5] for _ in texts]

    embedder = FakeEmbedder()
    monkeypatch.setenv("BHARATGEN_MODEL_ID", "synthetic-param2")
    settings = Settings(bharatgen_model_id="synthetic-param2")
    build_index(settings=settings, data_mode="sample", search_mode="local",
                project_root=project, index_root=tmp_path)
    build_index(settings=settings, data_mode="sample", search_mode="param2", embedder=embedder,
                limits=Param2Limits(max_batch_size=100), project_root=project, index_root=tmp_path)

    def factory(**kwargs):
        return create_app(**kwargs, project_root=project, index_dir=tmp_path,
                          embedder_factory=lambda: embedder)

    local = run_mode(cases, "local", "sample", app_factory=factory)
    param2 = run_mode(cases, "param2", "sample", app_factory=factory)
    assert local.status == param2.status == "measured"
    assert [item.case_id for item in local.predictions] == [item.case_id for item in param2.predictions]
    assert local.predictions[1].action == "no_match"
    assert local.predictions[1].failure is None
    assert param2.predictions[1].action is None
    assert param2.predictions[1].failure == "search_unavailable"
    assert len(embedder.query_texts) == 2
    assert "telescope" in embedder.query_texts[1]
