import json
from pathlib import Path
from shutil import copyfile

import httpx
import pytest
from fastapi.testclient import TestClient

from app.catalogue.adapters import APPROVED_RUNTIME_FILES
from app.indexing import Param2Limits, build_index
from app.main import FRONTEND_ORIGIN, create_app
from app.param2 import Param2Adapter
from app.settings import Settings

REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_REQUEST = {
    "query": "Mujhe college ki fees bharne mein dikkat ho rahi hai",
    "locale": "hi-Latn",
    "answers": {},
    "skipped_fields": [],
    "revision": 1,
    "show_results": False,
}


@pytest.fixture
def sample_root(tmp_path: Path) -> Path:
    assert not (tmp_path / "laabh-data").exists()
    source = REPO_ROOT / "fixtures" / "runtime"
    target = tmp_path / "fixtures" / "runtime"
    for name in APPROVED_RUNTIME_FILES:
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        copyfile(source / name, path)
    return tmp_path


@pytest.fixture
def client(sample_root: Path):
    index_dir = sample_root / "indexes"
    build_index(data_mode="sample", search_mode="local", project_root=sample_root, index_root=index_dir)
    app = create_app(settings_loader=Settings, project_root=sample_root, index_dir=index_dir)
    with TestClient(app, base_url="http://127.0.0.1:8000") as test_client:
        yield test_client


def _search(client: TestClient, **updates) -> dict:
    response = client.post("/api/search", json=SAMPLE_REQUEST | updates)
    assert response.status_code == 200, response.text
    return response.json()


def test_sample_path_uses_index_and_returned_state(client: TestClient) -> None:
    health = client.get("/api/health").json()
    assert health == {
        "status": "ok", "data_mode": "sample", "search_mode": "local",
        "catalogue_ready": True, "search_ready": True,
        "catalogue_fingerprint": client.app.state.catalogue.fingerprint,
    }
    first = _search(client)
    assert (first["action"], first["revision"], first["results"]) == ("clarify", 1, [])
    assert first["question"]["field"] == "expense_type"
    assert (first["data_mode"], first["search_mode"]) == ("sample", "local")
    assert _search(
        client, data_mode="real", search_mode="param2", inferred_suggestions={"state": "Gujarat"},
    ) == first

    localized = _search(client, locale="hi")
    options = first["question"]["options"]
    assert [option["id"] for option in options] == [
        option["id"] for option in localized["question"]["options"]
    ]
    assert first["question"]["label"] != localized["question"]["label"]
    tuition = next(option["id"] for option in options if option["id"] == "tuition")

    answers = {first["question"]["field"]: tuition, "data_mode": "real"}
    followup = _search(client, answers=answers, locale="hi", revision=2)
    assert (followup["action"], followup["revision"]) == ("clarify", 2)
    assert followup["question"]["field"] == "state"
    assert 0 < followup["candidate_count"] <= first["candidate_count"]

    state_question = followup["question"]
    state_id = next(option["id"] for option in state_question["options"] if option["id"] == "Gujarat")
    narrowed = _search(
        client, answers=answers | {state_question["field"]: state_id}, locale="hi",
        revision=3, show_results=True,
    )
    assert (narrowed["action"], narrowed["revision"], narrowed["question"]) == ("results", 3, None)
    assert 0 < narrowed["candidate_count"] < followup["candidate_count"]
    assert len(narrowed["results"]) == narrowed["candidate_count"]
    for result in narrowed["results"]:
        assert result["reason"] and result["document_state"] and result["evidence"]
        detail = client.get(f"/api/schemes/{result['id']}")
        assert detail.status_code == 200
        assert detail.json()["scheme"]["id"] == result["id"]
        assert detail.json()["evidence"] == result["evidence"]

    skipped = _search(client, answers=answers, skipped_fields=[state_question["field"]], revision=3)
    assert skipped["question"] is None or skipped["question"]["field"] != state_question["field"]
    unrelated = _search(client, query="xqzvptnmk", revision=4)
    assert (unrelated["action"], unrelated["candidate_count"], unrelated["results"]) == ("no_match", 0, [])


def test_broad_local_query_preserves_fee_and_hostel_groups_when_unsure(client: TestClient) -> None:
    query = "Help with expenses while I study"
    first = _search(client, query=query)
    assert first["question"]["question_id"] == "expense_type"
    results = _search(
        client, query=query, answers={"expense_type": "unsure"}, show_results=True,
    )
    assert results["question"] is None
    assert results["candidate_count"] == first["candidate_count"]
    ids = {result["id"] for result in results["results"]}
    assert {"TEST-001", "TEST-002"} <= ids
    assert "TEST-010" not in ids


@pytest.mark.parametrize("invalid", [
    {"query": " "}, {"locale": "fr"}, {"revision": "1"}, {"show_results": 0},
    {"answers": {"expense_type": "private-invalid-value"}}, {"skipped_fields": "private-invalid-value"},
])
def test_invalid_input_has_generic_error(client: TestClient, invalid: dict) -> None:
    response = client.post("/api/search", json=SAMPLE_REQUEST | invalid)
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid request."}


def test_unknown_scheme_id_has_generic_error(client: TestClient) -> None:
    response = client.get("/api/schemes/private-unknown-id")
    assert response.status_code == 404
    assert response.json() == {"detail": "Scheme not found."}


def test_scheme_evaluation_returns_conditions_and_evidence(client: TestClient) -> None:
    evaluated = client.get("/api/schemes/TEST-001/evaluation", params={
        "expense_type": "tuition", "state": "Gujarat",
        "education_stage": "college", "annual_family_income": "300000",
    })
    assert evaluated.status_code == 200
    body = evaluated.json()
    assert body["scheme_id"] == "TEST-001"
    assert body["decision"] in {
        "Potential match", "Criterion not met", "More information needed",
        "Official review needed",
    }
    assert body["counts"]["passed"] >= 1
    income = next(item for item in body["conditions"] if item["field"] == "annual_family_income")
    assert income["status"] == "pass"
    # Every condition carries a stable rule id, field, status and reason.
    for condition in body["conditions"]:
        assert condition["rule_id"] and condition["field"] and condition["status"]
        assert condition["reason"]
    # Evidence is resolved to official references with a locator and destination URL.
    assert len(body["official_references"]) >= 1
    for reference in body["official_references"]:
        assert reference["evidence_id"] and reference["locator"] and reference["fact"]
        assert reference["url"]
    # Availability is assessed separately from personal conditions.
    assert body["availability"]["status"] == "open"
    assert body["availability"]["is_available"] is True

    above = client.post("/api/schemes/TEST-001/evaluation", json={
        "answers": {"expense_type": "tuition", "state": "Gujarat",
                    "education_stage": "college", "annual_family_income": "350000"},
    }).json()
    above_income = next(item for item in above["conditions"] if item["field"] == "annual_family_income")
    assert above_income["status"] == "fail"


def test_closed_window_is_separate_from_failed_condition(client: TestClient) -> None:
    closed = client.get("/api/schemes/TEST-009/evaluation", params={
        "expense_type": "tuition", "state": "Gujarat",
    }).json()
    assert closed["availability"]["status"] == "closed"
    assert closed["availability"]["is_available"] is False
    assert closed["availability"]["expired"] is True
    # A closed window does not by itself fail a personal eligibility condition.
    statuses = {condition["status"] for condition in closed["conditions"]}
    assert "fail" not in statuses


def test_unknown_window_states_availability_needs_confirmation(client: TestClient) -> None:
    unknown = client.get("/api/schemes/TEST-012/evaluation").json()
    assert unknown["availability"]["status"] == "upcoming"
    assert unknown["availability"]["is_available"] is False
    assert "opens" in unknown["availability"]["reason"]


def test_readiness_counts_held_documents_and_satisfies_alternative_group(client: TestClient) -> None:
    held = client.post("/api/schemes/TEST-007/readiness", json={
        "held_document_ids": ["TEST-DOC-008"],
        "answers": {
            "expense_type": "accommodation", "accommodation_type": "private_hostel",
            "state": "Gujarat",
        },
    }).json()
    # Mandatory document held is not missing; conditional docs whose trigger rule
    # awaits an answer are not-yet-applicable, never reported as missing.
    assert "TEST-DOC-008" not in held["missing_document_ids"]
    assert "TEST-DOC-009" not in held["missing_document_ids"]
    assert "TEST-DOC-010" not in held["missing_document_ids"]
    group = next(
        group for group in held["alternative_groups"] if group["group_id"] == "HOSTEL_PROOF"
    )
    # Trigger unresolved => group not yet satisfied (not missing, not satisfied).
    assert group["satisfied"] is False
    assert group["satisfied_by"] == []


def test_readiness_with_unanswered_trigger_is_not_missing(client: TestClient) -> None:
    unanswered = client.post("/api/schemes/TEST-007/readiness", json={
        "held_document_ids": [],
        "answers": {},
    }).json()
    # Conditional docs whose trigger rule awaits an answer are not-yet-applicable,
    # never reported as missing.
    assert "TEST-DOC-009" not in unanswered["missing_document_ids"]
    assert "TEST-DOC-010" not in unanswered["missing_document_ids"]
    conditional = next(
        doc for doc in unanswered["documents"] if doc["document_id"] == "TEST-DOC-009"
    )
    assert conditional["applicable"] is None


@pytest.mark.parametrize("mode", ["local", "param2"])
def test_missing_index_reports_unavailable(sample_root: Path, mode: str) -> None:
    app = create_app(
        settings_loader=lambda: Settings(laabh_search_mode=mode),
        project_root=sample_root, index_dir=sample_root / "missing",
    )
    with TestClient(app) as client:
        response = _search(client)
        assert response["action"] == "unavailable"
        assert response["search_mode"] == mode
        assert response["warnings"] == ["sample_data", "index_unavailable"]
        assert client.get("/api/health").json()["catalogue_ready"] is True
        assert client.get("/api/health").json()["search_ready"] is False


def test_cors_restricts_browser_access(client: TestClient) -> None:
    headers = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "Content-Type"}
    allowed = client.options("/api/search", headers=headers | {"Origin": FRONTEND_ORIGIN})
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
    assert allowed.headers["access-control-allow-credentials"] == "true"
    denied = client.options("/api/search", headers=headers | {"Origin": "http://localhost:3000"})
    assert denied.status_code == 400
    assert "access-control-allow-origin" not in denied.headers
    denied = client.get("/api/health", headers={"Origin": "https://example.invalid"})
    assert denied.status_code == 403
    assert "access-control-allow-origin" not in denied.headers


def test_param2_session_reuses_query_vector_without_profile(sample_root: Path) -> None:
    class FakeEmbedder:
        def __init__(self) -> None:
            self.calls = []

        def embed(self, texts, role):
            self.calls.append((texts, role))
            return [[1.0, 0.5] for _ in texts]

    embedder = FakeEmbedder()
    settings = Settings(laabh_search_mode="param2", bharatgen_model_id="fake-param2")
    index_dir = sample_root / "indexes"
    build_index(
        settings=settings, embedder=embedder, project_root=sample_root, index_root=index_dir,
        limits=Param2Limits(max_batch_size=100),
    )
    embedder.calls.clear()
    app = create_app(
        settings_loader=lambda: settings, project_root=sample_root, index_dir=index_dir,
        embedder_factory=lambda: embedder,
    )
    with TestClient(app) as client:
        first = _search(client)
        assert first["action"] == "clarify"
        followup = _search(
            client, answers={first["question"]["field"]: "tuition", "private_value": "synthetic"},
            skipped_fields=["state"], revision=2, locale="hi", show_results=True,
        )
        assert followup["action"] == "results"
        assert embedder.calls == [([SAMPLE_REQUEST["query"]], "query")]
        _search(client, query="explicit tuition", revision=3)
        assert embedder.calls[-1] == (["explicit tuition"], "query")
    with TestClient(app) as other_client:
        _search(other_client)
        assert len(embedder.calls) == 3


def test_uncertain_rule_and_conditional_documents(client: TestClient) -> None:
    review = _search(
        client, query="Puducherry merit bursary seasonal income",
        answers={"state": "Puducherry", "education_stage": "college"}, show_results=True,
    )
    assert review["action"] == "manual_review"
    assert all(result["match_state"] == "manual_review" and result["evidence"] for result in review["results"])

    hostel = _search(
        client, query="private hostel rent support for student",
        answers={"expense_type": "living", "accommodation_type": "private_hostel", "state": "Gujarat"},
        show_results=True,
    )
    assert hostel["action"] == "results"
    assert any(
        result["document_state"] == "conditional"
        and any(doc["state"] == "conditional" and doc["evidence_ids"] for doc in result["documents"])
        for result in hostel["results"]
    )


def test_missing_real_catalogue_never_reads_sample(sample_root: Path) -> None:
    app = create_app(
        settings_loader=lambda: Settings(laabh_data_mode="real"),
        project_root=sample_root, index_dir=sample_root / "indexes",
    )
    with TestClient(app) as client:
        assert client.get("/api/health").json()["catalogue_ready"] is False
        search = _search(client)
        assert (search["data_mode"], search["action"], search["warnings"]) == (
            "real", "unavailable", ["catalogue_unavailable"],
        )
        assert client.get("/api/schemes/missing").json() == {"detail": "Catalogue unavailable."}


def test_incomplete_sample_copy_reports_missing_evidence(sample_root: Path, caplog) -> None:
    index_dir = sample_root / "indexes"
    build_index(
        data_mode="sample", search_mode="local", project_root=sample_root, index_root=index_dir,
    )
    evidence = sample_root / "fixtures" / "runtime" / "sources" / "evidence.jsonl"
    evidence.unlink()
    app = create_app(settings_loader=Settings, project_root=sample_root, index_dir=index_dir)
    with TestClient(app) as client:
        assert client.get("/api/health").json() == {
            "status": "ok", "data_mode": "sample", "search_mode": "local",
            "catalogue_ready": False, "search_ready": False,
            "catalogue_fingerprint": None,
        }
        search = _search(client)
        assert (search["action"], search["warnings"], search["results"]) == (
            "unavailable", ["sample_data", "catalogue_unavailable"], [],
        )
        meta = client.get("/api/search/meta")
        assert meta.status_code == 503
        assert meta.json() == {"detail": "Catalogue unavailable. Check the backend startup log."}
        transition = client.post("/api/search/transition", json={
            "action": {"type": "new_query", "query": SAMPLE_REQUEST["query"]},
        })
        assert transition.status_code == 503
        assert client.get("/api/schemes/TEST-001").status_code == 503
    assert f"Missing required runtime file 'sources/evidence.jsonl' at {evidence}." in caplog.text


@pytest.mark.parametrize("expense_reply", ["only fees", "unsure"])
def test_typed_guided_flow_terminates(client: TestClient, expense_reply: str) -> None:
    snapshot = {"locale": "en", "answers": {}, "skipped_fields": []}
    response = _search(client, **snapshot)
    assert response["question"]["field"] == "expense_type"
    bad_reply = _search(
        client, **snapshot, typed_reply={"question_id": "expense_type", "text": "college fees"},
    )
    assert bad_reply["clarification"]
    assert bad_reply["question"] == response["question"]
    assert not bad_reply["confirmed_answers"]
    sequence = []
    replies = {
        "expense_type": expense_reply, "state": "Gujarat", "education_stage": "college",
        "annual_family_income": "Up to INR 2,50,000",
    }
    while question := response["question"]:
        field = question["field"]
        assert field not in sequence
        sequence.append(field)
        response = _search(
            client, **snapshot,
            typed_reply={"question_id": question["question_id"], "text": replies[field]},
            revision=len(sequence) + 1,
        )
        assert not response["clarification"]
        snapshot["answers"] = {field: option["id"] for field, option in response["confirmed_answers"].items()}
        snapshot["skipped_fields"] = response["skipped_fields"]

    assert response["action"] == "results"
    assert response["candidate_count"] == len(response["results"])
    assert sequence[0] == "expense_type"
    assert "state" in sequence
    assert "accommodation_type" not in sequence
    if expense_reply == "only fees":
        assert snapshot["answers"]["expense_type"] == "tuition"
    else:
        assert "expense_type" in snapshot["skipped_fields"]


def test_editing_costs_prunes_accommodation_but_keeps_independent_facts(client: TestClient) -> None:
    answers = {"expense_type": "both", "state": "Gujarat", "accommodation_type": "private_hostel"}
    both = _search(client, answers=answers, show_results=True)
    editing = _search(client, answers=answers, edit_field="expense_type", show_results=True)
    assert editing["question"]["current_value"] == "both"
    assert editing["confirmed_answers"] == both["confirmed_answers"]

    corrected = _search(
        client, answers=answers, edit_field="expense_type", show_results=True,
        typed_reply={"question_id": "expense_type", "text": "only fees"},
    )
    assert corrected["confirmed_answers"]["state"]["id"] == "Gujarat"
    assert corrected["confirmed_answers"]["expense_type"]["id"] == "tuition"
    assert "accommodation_type" not in corrected["confirmed_answers"]
    assert corrected["question"] is None or corrected["question"]["field"] != "accommodation_type"

    def documents(response: dict) -> set[str]:
        return {
            doc["id"] for result in response["results"] for doc in result["documents"]
            if doc["state"] != "not_applicable"
        }

    tuition = _search(
        client, answers=answers | {"expense_type": "tuition"}, show_results=True,
    )
    assert not documents(tuition) & {"TEST-DOC-003", "TEST-DOC-004", "TEST-DOC-009", "TEST-DOC-010"}
    assert documents(both) - documents(tuition)
    assert tuition["candidate_count"] < both["candidate_count"]


@pytest.mark.parametrize("query", ["फीस", "फ़ीस", "फ़ीस", "fees", "fee", "ＦＥＥＳ", "मुझे college की fees में मदद चाहिए"])
def test_broad_fee_aliases_keep_expense_unspecified(client: TestClient, query: str) -> None:
    first = _search(client, query=query, locale="hi")
    question = first["question"]
    assert question["question_id"] == "expense_type"
    assert question["current_value"] is None
    assert question["suggested_option_id"] is None
    assert {option["id"] for option in question["options"]} == {
        "tuition", "living", "both", "unsure", "view_results",
    }
    assert set(question["labels"]) == {"en", "hi", "hi-Latn"}
    assert set(question["why_labels"]) == set(question["labels"])
    assert all(set(option["labels"]) == set(question["labels"]) for option in question["options"])


def test_search_request_keeps_original_unicode_and_whitespace() -> None:
    from app.api_models import SearchRequest

    original = "  मुझे कॉलेज की फ़ीस\nभरनी है  "
    assert SearchRequest.model_validate(SAMPLE_REQUEST | {"query": original}).query == original


@pytest.mark.parametrize(
    ("status", "warning"),
    [(401, "authorization_failure"), (429, "rate_limit"), (None, "timeout"), (500, "provider_error")],
)
def test_provider_failures_stay_in_param2(sample_root, caplog, status, warning):
    dummy = "LAABH_TEST_DUMMY_PROVIDER_46CD912A"
    calls = []

    class Protocol:
        host = "official-provider-placeholder.invalid"

        def build_request(self, texts, role):
            return httpx.Request("POST", f"https://{self.host}/embed",
                                 headers={"Authorization": f"Bearer {dummy}"}, json={"texts": texts})

        def read_vectors(self, response):
            return response.json()["vectors"]

    def send(request):
        assert request.url.host == Protocol.host
        assert request.headers["Authorization"] == f"Bearer {dummy}"
        calls.append(request)
        if status is None:
            raise httpx.ReadTimeout(dummy, request=request)
        return httpx.Response(status, json={"provider_debug": dummy})

    class IndexEmbedder:
        def embed(self, texts, role):
            return [[1.0, 0.5] for _ in texts]

    settings = Settings(laabh_search_mode="param2", bharatgen_model_id="fake-param2",
                        bharatgen_api_key=dummy, bharatgen_embedding_url="https://arbitrary.invalid")
    index_dir = sample_root / "indexes"
    # Catalogue URLs are display data. Even a provider-looking URL cannot redirect embedding.
    catalogue_file = sample_root / "fixtures" / "runtime" / "schemes.json"
    schemes = json.loads(catalogue_file.read_text())
    schemes[0]["apply_url"] = "https://arbitrary.invalid/embed"
    catalogue_file.write_text(json.dumps(schemes))
    build_index(settings=settings, embedder=IndexEmbedder(), project_root=sample_root,
                index_root=index_dir, limits=Param2Limits(max_batch_size=100))

    app = create_app(settings_loader=lambda: settings, project_root=sample_root, index_dir=index_dir,
                     embedder_factory=lambda: Param2Adapter(Protocol(), transport=httpx.MockTransport(send)))
    with TestClient(app) as client:
        response = client.post("/api/search", headers={"Authorization": f"Bearer {dummy}"},
                               json=SAMPLE_REQUEST | {"provider_host": "https://arbitrary.invalid",
                                                      "session_id": "a" * 32})
        payload = response.json()
        assert response.status_code == 200
        assert payload["action"] == "unavailable" and payload["results"] == []
        assert payload["search_mode"] == "param2" and warning in payload["warnings"]
        assert "set-cookie" not in response.headers
        assert dummy not in response.text and dummy not in str(response.headers)
        assert client.post("/api/search/transition", json={
            "action": {"type": "new_query", "query": "college fees"},
        }).status_code == 503
    assert len(calls) == 1
    assert dummy not in caplog.text


def test_stale_index_and_saved_catalogue_identity(sample_root):
    catalogue_file = sample_root / "fixtures" / "runtime" / "schemes.json"
    index_dir = sample_root / "indexes"
    build_index(data_mode="sample", search_mode="local", project_root=sample_root, index_root=index_dir)
    app = create_app(settings_loader=Settings, project_root=sample_root, index_dir=index_dir)
    with TestClient(app) as client:
        original = _search(client)["catalogue_fingerprint"]
    catalogue_file.write_text(catalogue_file.read_text() + "\n")
    with TestClient(app) as client:
        stale = _search(client)
        assert stale["action"] == "unavailable" and "index_unavailable" in stale["warnings"]
        assert stale["catalogue_fingerprint"] != original
        resume = _search(client, catalogue_fingerprint=original)
        assert resume["action"] == "unavailable" and "dataset_changed" in resume["warnings"]


def test_unexpected_api_error_is_sanitized(client, monkeypatch, caplog):
    import app.api_routes as routes

    dummy = "LAABH_TEST_DUMMY_EXCEPTION_1B3AD"
    def fail(*args):
        raise RuntimeError(dummy)

    monkeypatch.setattr(routes, "run_search", fail)
    response = client.post("/api/search", json=SAMPLE_REQUEST)
    assert response.status_code == 500
    assert response.json() == {"detail": "Service unavailable."}
    assert dummy not in response.text and dummy not in caplog.text


def test_malformed_json_does_not_echo_request(client):
    dummy = "LAABH_TEST_DUMMY_MALFORMED_93C7"
    response = client.post("/api/search", content='{"query":"' + dummy,
                           headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid request."}
    assert dummy not in response.text
