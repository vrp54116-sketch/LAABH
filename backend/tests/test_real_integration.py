"""Integration tests verifying the real `laabh-data` catalogue and end-to-end flows."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.catalogue import (
    Catalogue,
    CatalogueLoadError,
    CatalogueMode,
    CatalogueValidationError,
    ReviewStatus,
    load_catalogue,
)
from app.catalogue.real_normalizer import prepare_real_runtime
from app.indexing import build_index
from app.main import create_app
from app.settings import Settings

REPO_ROOT = Path(__file__).resolve().parents[2]
REAL_RUNTIME = REPO_ROOT / "generated" / "real-runtime"


@pytest.fixture(scope="module")
def real_client(tmp_path_factory: pytest.TempPathFactory):
    if not (REPO_ROOT / "laabh-data").is_dir():
        pytest.skip("laabh-data directory not present")
    if not REAL_RUNTIME.is_dir():
        prepare_real_runtime(REPO_ROOT)

    index_root = tmp_path_factory.mktemp("real_indexes")
    build_index(
        data_mode="real",
        search_mode="local",
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    app = create_app(
        settings_loader=lambda: Settings(laabh_data_mode="real", laabh_search_mode="local"),
        project_root=REPO_ROOT,
        index_dir=index_root,
    )
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        yield client


def test_real_catalogue_counts_and_no_sample_leakage() -> None:
    if not (REPO_ROOT / "laabh-data").is_dir():
        pytest.skip("laabh-data directory not present")
    if not REAL_RUNTIME.is_dir():
        prepare_real_runtime(REPO_ROOT)

    cat = load_catalogue(CatalogueMode.REAL, project_root=REPO_ROOT)
    assert cat.mode is CatalogueMode.REAL
    schemes = cat.list_schemes()
    assert len(schemes) == 47
    assert all(not s.id.startswith("TEST-") for s in schemes)
    assert all(s.review_status is ReviewStatus.PENDING for s in schemes)


def test_five_plus_real_records_with_rules_docs_sources_and_multilingual(real_client: TestClient) -> None:
    health = real_client.get("/api/health").json()
    assert health["data_mode"] == "real"
    assert health["search_mode"] == "local"
    assert health["catalogue_ready"] is True
    assert health["search_ready"] is True

    # 1. MH-DTE-RAJARSHI-001: rules + 3 docs + 2 evidence + source + multilingual + apply_url
    rajarshi = real_client.get("/api/schemes/MH-DTE-RAJARSHI-001")
    assert rajarshi.status_code == 200
    r_body = rajarshi.json()
    assert r_body["data_mode"] == "real"
    assert r_body["scheme"]["apply_url"] == "https://mahadbt.maharashtra.gov.in/"
    assert len(r_body["documents"]) >= 2
    assert len(r_body["evidence"]) == 2
    assert any(e["source_url"].startswith("https://") for e in r_body["evidence"])

    eval_pass = real_client.get(
        "/api/schemes/MH-DTE-RAJARSHI-001/evaluation",
        params={
            "permanent_residence": "Maharashtra",
            "social_category": "EBC",
            "family_annual_income": "under_100000",
        },
    ).json()
    assert eval_pass["decision"] == "Potential match"
    assert eval_pass["counts"]["passed"] == 3
    assert eval_pass["counts"]["failed"] == 0

    eval_fail = real_client.post(
        "/api/schemes/MH-DTE-RAJARSHI-001/evaluation",
        json={
            "answers": {
                "permanent_residence": "Maharashtra",
                "social_category": "EBC",
                "family_annual_income": "above_800000",
            }
        },
    ).json()
    assert eval_fail["decision"] == "Criterion not met"
    assert eval_fail["counts"]["failed"] == 1

    # 2. MH-DTE-PANJBARAO-001: alternative accommodation proof group + readiness
    panjbarao = real_client.get("/api/schemes/MH-DTE-PANJBARAO-001")
    assert panjbarao.status_code == 200
    p_body = panjbarao.json()
    assert p_body["scheme"]["apply_url"] == "https://mahadbt.maharashtra.gov.in/"
    assert len(p_body["evidence"]) == 2
    readiness = real_client.post(
        "/api/schemes/MH-DTE-PANJBARAO-001/readiness",
        json={"held_document_ids": ["DOC-MH-HOSTEL-CERT"], "answers": {}, "path": "fresh"},
    ).json()
    assert readiness["status"] == "ready"
    assert readiness["alternative_groups"][0]["group_id"] == "ACCOMMODATION_PROOF"
    assert readiness["alternative_groups"][0]["satisfied"] is True

    # 3. AS-ORUNODOI-001: rule RULE-AS-ORUNODOI-001 + evidence + source
    orunodoi_eval = real_client.get(
        "/api/schemes/AS-ORUNODOI-001/evaluation",
        params={"permanent_residence": "Assam", "applicant_gender": "female"},
    ).json()
    assert orunodoi_eval["decision"] == "Potential match"
    assert orunodoi_eval["official_references"][0]["url"] == "https://assam.gov.in/scheme-page/154"

    # 4. CG-PMS-001: rule RULE-CG-PMS-001 + evidence + source
    cg_eval = real_client.get(
        "/api/schemes/CG-PMS-001/evaluation",
        params={"permanent_residence": "Chhattisgarh", "social_category": "SC"},
    ).json()
    assert cg_eval["decision"] == "Potential match"
    assert cg_eval["official_references"][0]["url"] == "https://postmatric-scholarship.cg.nic.in/"

    # 5. CENT-PMKISAN-001: central IN-ALL scheme + 4 evidence items + apply_url
    pmkisan = real_client.get("/api/schemes/CENT-PMKISAN-001").json()
    assert pmkisan["scheme"]["level"] == "central"
    assert pmkisan["scheme"]["jurisdictions"] == ["IN-ALL"]
    assert pmkisan["scheme"]["apply_url"] == "https://pmkisan.gov.in/"
    assert len(pmkisan["evidence"]) == 4

    # 6. UT-PY-PMAJAY-001: UT Puducherry scheme with unknown window & missing optional fields
    py_scheme = real_client.get("/api/schemes/UT-PY-PMAJAY-001").json()
    assert py_scheme["scheme"]["level"] == "ut"
    assert py_scheme["scheme"]["window"]["status"] == "unknown"


def test_real_guided_search_multilingual_and_empty_results(real_client: TestClient) -> None:
    # Broad college fees triggers expense_type clarification over real schemes
    first = real_client.post(
        "/api/search",
        json={
            "query": "Mujhe college ki fees bharne mein dikkat ho rahi hai",
            "locale": "hi-Latn",
            "answers": {},
            "skipped_fields": [],
            "revision": 1,
            "show_results": False,
        },
    ).json()
    assert first["data_mode"] == "real"
    assert first["action"] == "clarify"
    assert first["question"]["field"] == "expense_type"
    assert first["candidate_count"] > 0

    # Tuition + Maharashtra + EBC + income <= 1 lakh returns MH-DTE-RAJARSHI-001
    results = real_client.post(
        "/api/search",
        json={
            "query": "Rajarshi Shahu scholarship Maharashtra",
            "locale": "en",
            "answers": {
                "permanent_residence": "Maharashtra",
                "social_category": "EBC",
                "family_annual_income": "under_100000",
            },
            "skipped_fields": [],
            "revision": 2,
            "show_results": True,
        },
    ).json()
    assert results["data_mode"] == "real"
    assert any(item["id"] == "MH-DTE-RAJARSHI-001" for item in results["results"])

    # Devanagari Hindi retrieval matches Mahtari Vandan Yojana (ML-CG-MVY-HI)
    hindi = real_client.post(
        "/api/search",
        json={
            "query": "महतारी वंदन योजना",
            "locale": "hi",
            "answers": {},
            "skipped_fields": [],
            "revision": 3,
            "show_results": True,
        },
    ).json()
    assert hindi["candidate_count"] >= 1
    assert any(item["id"] == "CG-WCD-MVY-001" for item in hindi["results"])

    # Empty results on unrelated query
    empty = real_client.post(
        "/api/search",
        json={
            "query": "How do I repair a telescope?",
            "locale": "en",
            "answers": {},
            "skipped_fields": [],
            "revision": 4,
            "show_results": False,
        },
    ).json()
    assert empty["action"] == "no_match"
    assert empty["candidate_count"] == 0
    assert empty["results"] == []


def test_real_mode_rejects_broken_refs_invalid_records_and_never_falls_back(tmp_path: Path) -> None:
    if not REAL_RUNTIME.is_dir():
        pytest.skip("generated/real-runtime not present")

    # Missing real runtime fails loudly, never falls back to sample
    with pytest.raises(CatalogueLoadError):
        Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)

    # Copy real runtime into tmp_path/laabh-data/runtime and test negative cases
    rt = tmp_path / "laabh-data" / "runtime"
    shutil.copytree(REAL_RUNTIME, rt)

    # 1. Broken question_id reference
    rules_path = rt / "eligibility" / "rules.json"
    orig_rules = rules_path.read_text(encoding="utf-8")
    rules = json.loads(orig_rules)
    rules[0]["expression"]["children"][0]["question_id"] = "Q-DOES-NOT-EXIST"
    rules_path.write_text(json.dumps(rules), encoding="utf-8")
    with pytest.raises(CatalogueValidationError, match="unknown question_id"):
        Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)
    rules_path.write_text(orig_rules, encoding="utf-8")

    # 2. Broken document_id reference on scheme
    schemes_path = rt / "schemes.json"
    orig_schemes = schemes_path.read_text(encoding="utf-8")
    schemes = json.loads(orig_schemes)
    schemes[0]["documents"] = ["DOC-MISSING-999"]
    schemes_path.write_text(json.dumps(schemes), encoding="utf-8")
    with pytest.raises(CatalogueValidationError, match="unknown document"):
        Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)

    # 3. Missing optional fields (e.g. needs, aliases, apply_steps omitted) still loads cleanly
    schemes = json.loads(orig_schemes)
    for opt in ("aliases", "needs", "apply_steps"):
        schemes[0].pop(opt, None)
    schemes_path.write_text(json.dumps(schemes), encoding="utf-8")
    loaded = Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)
    assert len(loaded.list_schemes()) == 47

    # 4. Invalid checked_at date rejected
    schemes = json.loads(orig_schemes)
    schemes[0]["checked_at"] = "2026-02-30"
    schemes_path.write_text(json.dumps(schemes), encoding="utf-8")
    with pytest.raises(CatalogueValidationError, match="invalid ISO date"):
        Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)

    # 5. Sample review_status rejected in real mode
    schemes = json.loads(orig_schemes)
    schemes[0]["review_status"] = "sample"
    schemes_path.write_text(json.dumps(schemes), encoding="utf-8")
    with pytest.raises(CatalogueValidationError, match="prohibited in real mode"):
        Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)


def test_real_college_fees_clarification_edit_and_answer_preservation(
    real_client: TestClient,
) -> None:
    query = "Mujhe college ki fees bharne mein dikkat ho rahi hai."

    # 1. Initial ambiguous query asks expense_type with localized choices
    step1 = real_client.post(
        "/api/search",
        json={
            "query": query,
            "locale": "hi-Latn",
            "answers": {},
            "skipped_fields": [],
            "revision": 1,
            "show_results": False,
        },
    )
    assert step1.status_code == 200
    d1 = step1.json()
    assert d1["action"] == "clarify"
    assert d1["question"]["field"] == "expense_type"
    option_ids = [opt["id"] for opt in d1["question"]["options"]]
    assert {"tuition", "living", "both", "unsure"}.issubset(set(option_ids))

    # 2. Choosing tuition asks permanent_residence
    step2 = real_client.post(
        "/api/search",
        json={
            "query": query,
            "locale": "hi-Latn",
            "answers": {"expense_type": "tuition"},
            "skipped_fields": [],
            "revision": 2,
            "show_results": False,
        },
    ).json()
    assert step2["action"] == "clarify"
    assert step2["question"]["field"] == "permanent_residence"

    # 3. Answering Maharashtra asks social_category
    step3 = real_client.post(
        "/api/search",
        json={
            "query": query,
            "locale": "hi-Latn",
            "answers": {"expense_type": "tuition", "permanent_residence": "Maharashtra"},
            "skipped_fields": [],
            "revision": 3,
            "show_results": False,
        },
    ).json()
    assert step3["action"] == "clarify"
    assert step3["question"]["field"] == "social_category"

    # 4. Changing expense_type to 'both' preserves permanent_residence without restarting
    step4 = real_client.post(
        "/api/search",
        json={
            "query": query,
            "locale": "hi-Latn",
            "answers": {"expense_type": "both", "permanent_residence": "Maharashtra"},
            "skipped_fields": [],
            "revision": 4,
            "show_results": False,
        },
    ).json()
    assert step4["action"] == "clarify"
    assert set(step4["confirmed_answers"].keys()) == {"expense_type", "permanent_residence"}
    assert step4["confirmed_answers"]["expense_type"]["id"] == "both"
    assert step4["confirmed_answers"]["permanent_residence"]["id"] == "Maharashtra"

    # 5. Completing remaining answers returns verified/pending matching schemes
    step5 = real_client.post(
        "/api/search",
        json={
            "query": query,
            "locale": "hi-Latn",
            "answers": {
                "expense_type": "tuition",
                "permanent_residence": "Maharashtra",
                "social_category": "EBC",
                "family_annual_income": "under_100000",
            },
            "skipped_fields": [],
            "revision": 5,
            "show_results": False,
        },
    ).json()
    assert step5["action"] in ("results", "manual_review")
    assert any(r["id"] == "MH-DTE-RAJARSHI-001" for r in step5["results"])


def test_real_param2_failure_modes_and_no_silent_fallback(
    real_client: TestClient,
) -> None:
    from app.embeddings import EmbeddingError, EmbeddingErrorCategory
    from app.indexing import IndexManifest, LoadedIndex, extract_approved_passages
    from app.query_cache import QueryEmbeddingCache
    import numpy as np

    app_state = real_client.app.state  # type: ignore[attr-defined]
    orig_index = app_state.index
    orig_search_mode = app_state.search_mode
    orig_embeddings = app_state.embeddings
    orig_warning = app_state.warning

    try:
        # 1. Missing index -> unavailable, never falls back silently
        app_state.index = None
        app_state.warning = "index_missing"
        health = real_client.get("/api/health").json()
        assert health["search_ready"] is False
        missing = real_client.post(
            "/api/search",
            json={
                "query": "college scholarship",
                "locale": "en",
                "answers": {},
                "skipped_fields": [],
                "revision": 1,
                "show_results": False,
            },
        ).json()
        assert missing["action"] == "unavailable"
        assert "index_missing" in missing["warnings"]

        # 2. Malformed input -> HTTP 422 (with index present)
        app_state.index = orig_index
        app_state.warning = orig_warning
        bad_answer = real_client.post(
            "/api/search",
            json={
                "query": "college scholarship",
                "locale": "en",
                "answers": {"expense_type": "invalid_option_xyz"},
                "skipped_fields": [],
                "revision": 1,
                "show_results": False,
            },
        )
        assert bad_answer.status_code == 422

        empty_query = real_client.post(
            "/api/search",
            json={
                "query": "   ",
                "locale": "en",
                "answers": {},
                "skipped_fields": [],
                "revision": 1,
                "show_results": False,
            },
        )
        assert empty_query.status_code == 422

        # 3. Param 2 index with failing embedders (auth failure & timeout) -> unavailable, no fallback
        catalogue = app_state.catalogue
        passages = extract_approved_passages(catalogue)
        vectors = np.ones((len(passages), 4), dtype=np.float64)
        param2_manifest = IndexManifest(
            schema_version=1,
            data_mode="real",
            search_mode="param2",
            label="param2",
            data_fingerprint=catalogue.fingerprint,
            model="param2-test",
            text_version="laabh-passage-v1",
            dimensions=4,
            passage_count=len(passages),
            scheme_count=47,
            snapshot_id="test-snap",
            built_at="2026-12-17T00:00:00Z",
        )
        app_state.index = LoadedIndex(
            manifest=param2_manifest,
            passages=passages,
            vectors=vectors,
        )
        app_state.search_mode = "param2"

        class _FailingEmbedder:
            def __init__(self, category: EmbeddingErrorCategory) -> None:
                self.category = category
                self.calls = 0

            def embed(self, texts: list[str], role: str) -> list[list[float]]:
                self.calls += 1
                raise EmbeddingError(self.category)

        # Auth failure
        app_state.embeddings = QueryEmbeddingCache(
            _FailingEmbedder(EmbeddingErrorCategory.AUTHORIZATION_FAILURE)
        )
        auth_fail = real_client.post(
            "/api/search",
            json={
                "query": "college scholarship",
                "locale": "en",
                "answers": {},
                "skipped_fields": [],
                "revision": 1,
                "show_results": False,
            },
        ).json()
        assert auth_fail["action"] == "unavailable"
        assert auth_fail["search_mode"] == "param2"
        assert "authorization_failure" in auth_fail["warnings"]

        # Timeout / slow response
        app_state.embeddings = QueryEmbeddingCache(
            _FailingEmbedder(EmbeddingErrorCategory.TIMEOUT)
        )
        timeout_fail = real_client.post(
            "/api/search",
            json={
                "query": "college scholarship",
                "locale": "en",
                "answers": {},
                "skipped_fields": [],
                "revision": 1,
                "show_results": False,
            },
        ).json()
        assert timeout_fail["action"] == "unavailable"
        assert "timeout" in timeout_fail["warnings"]

        # 4. Duplicate requests reuse session query cache without re-calling embedder
        class _CountingEmbedder:
            def __init__(self) -> None:
                self.calls = 0

            def embed(self, texts: list[str], role: str) -> list[list[float]]:
                self.calls += 1
                return [[1.0, 0.0, 0.0, 0.0] for _ in texts]

        counter = _CountingEmbedder()
        app_state.embeddings = QueryEmbeddingCache(counter)
        r_dup1 = real_client.post(
            "/api/search",
            json={
                "query": "college scholarship",
                "locale": "en",
                "answers": {},
                "skipped_fields": [],
                "revision": 1,
                "show_results": False,
                "session_id": "a" * 32,
            },
        )
        r_dup2 = real_client.post(
            "/api/search",
            json={
                "query": "college scholarship",
                "locale": "en",
                "answers": {"expense_type": "tuition"},
                "skipped_fields": [],
                "revision": 2,
                "show_results": False,
                "session_id": "a" * 32,
            },
        )
        assert r_dup1.status_code == 200 and r_dup2.status_code == 200
        assert counter.calls == 1
    finally:
        app_state.index = orig_index
        app_state.search_mode = orig_search_mode
        app_state.embeddings = orig_embeddings
        app_state.warning = orig_warning


def test_real_eligibility_intelligence_and_citizen_regressions(
    real_client: TestClient,
) -> None:
    # 1. "Hostel ka kharcha afford nahi kar sakta." must keep hostel intent, not negate hostel.
    hostel_q = real_client.post(
        "/api/search",
        json={
            "query": "Hostel ka kharcha afford nahi kar sakta.",
            "locale": "hi-Latn",
            "answers": {},
            "skipped_fields": [],
            "revision": 1,
            "show_results": True,
        },
    ).json()
    hostel_ids = {item["id"] for item in hostel_q["results"]}
    assert "MH-DTE-PANJBARAO-001" in hostel_ids
    assert "MH-DTE-RAJARSHI-001" not in hostel_ids

    # 2. Hindi Devanagari education query retrieves education schemes (cross-script local retrieval).
    hi_edu = real_client.post(
        "/api/search",
        json={
            "query": "मुझे पढ़ाई के लिए आर्थिक सहायता चाहिए।",
            "locale": "hi",
            "answers": {},
            "skipped_fields": [],
            "revision": 1,
            "show_results": False,
        },
    ).json()
    assert hi_edu["action"] == "clarify"
    assert hi_edu["candidate_count"] > 0

    # 3. Domicile vs place of study stay separate and non-matching state schemes are excluded.
    dom_q = real_client.post(
        "/api/search",
        json={
            "query": "Main Rajasthan se hoon lekin Maharashtra mein padh raha hoon.",
            "locale": "hi-Latn",
            "answers": {},
            "skipped_fields": [],
            "revision": 1,
            "show_results": False,
        },
    ).json()
    assert dom_q["question"]["field"] == "permanent_residence"
    assert dom_q["question"]["suggested_option_id"] == "Rajasthan"

    dom_confirmed = real_client.post(
        "/api/search",
        json={
            "query": "Main Rajasthan se hoon lekin Maharashtra mein padh raha hoon.",
            "locale": "hi-Latn",
            "answers": {"permanent_residence": "Rajasthan"},
            "skipped_fields": [],
            "revision": 2,
            "show_results": True,
        },
    ).json()
    dom_ids = {item["id"] for item in dom_confirmed["results"]}
    assert {"RJ-SCHOLARSHIP-CMHES-001", "RJ-SCHOLARSHIP-PMS-001"} <= dom_ids
    assert "MH-DTE-RAJARSHI-001" not in dom_ids
    assert "MH-DTE-PANJBARAO-001" not in dom_ids

    # 4. Missing income does not disqualify; numeric income respects <= 800,000 exact operator.
    skipped_income = real_client.post(
        "/api/search",
        json={
            "query": "College tuition fees",
            "locale": "en",
            "answers": {"permanent_residence": "Maharashtra", "social_category": "EBC"},
            "skipped_fields": ["family_annual_income"],
            "revision": 1,
            "show_results": True,
        },
    ).json()
    assert any(item["id"] == "MH-DTE-RAJARSHI-001" for item in skipped_income["results"])

    within_income = real_client.post(
        "/api/search",
        json={
            "query": "Engineering tuition fee support in Maharashtra for EBC student",
            "locale": "en",
            "answers": {
                "permanent_residence": "Maharashtra",
                "social_category": "EBC",
                "family_annual_income": "400000",
            },
            "skipped_fields": [],
            "revision": 1,
            "show_results": False,
        },
    ).json()
    assert any(item["id"] == "MH-DTE-RAJARSHI-001" for item in within_income["results"])

    over_income = real_client.post(
        "/api/search",
        json={
            "query": "Engineering tuition fee support in Maharashtra for EBC student",
            "locale": "en",
            "answers": {
                "permanent_residence": "Maharashtra",
                "social_category": "EBC",
                "family_annual_income": "900000",
            },
            "skipped_fields": [],
            "revision": 1,
            "show_results": True,
        },
    ).json()
    assert all(item["id"] != "MH-DTE-RAJARSHI-001" for item in over_income["results"])

    # 5. Expired window (end=2026-12-15 < 2026-12-17) is clearly labelled closed/expired.
    goa_eval = real_client.get("/api/schemes/GOA-CMS-DISABILITY-001/evaluation").json()
    assert goa_eval["availability"]["status"] == "closed"
    assert goa_eval["availability"]["expired"] is True
    assert goa_eval["availability"]["is_available"] is False

    # 6. Out-of-scope queries return honest no_match.
    for out_q in (
        "What is the capital of France?",
        "How do I apply for a US student visa?",
        "How do I repair a telescope?",
    ):
        res = real_client.post(
            "/api/search",
            json={
                "query": out_q,
                "locale": "en",
                "answers": {},
                "skipped_fields": [],
                "revision": 1,
                "show_results": False,
            },
        ).json()
        assert res["action"] == "no_match", (out_q, res)
