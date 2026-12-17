from __future__ import annotations

import json
import shutil
from pathlib import Path

import httpx
import numpy as np
import pytest

from app import build_index as build_index_cli
from app.catalogue import Catalogue, CatalogueMode, SchemeLevel
from app.embeddings import EmbeddingError, EmbeddingRole
from app.indexing import (
    IndexBuildError,
    IndexCompatibilityError,
    Param2Limits,
    WorkloadEstimate,
    build_index,
    extract_approved_passages,
    load_index,
    resolve_index_dir,
)
from app.param2 import Param2Adapter
from app.search import (
    SchemeSearchEngine,
    SearchConfig,
    SearchScope,
    SearchValidationError,
    search_schemes,
)
from app.settings import load_settings
from tests.test_catalogue import FIXTURES_RUNTIME, REPO_ROOT, _copy_v1_sample_to_real


def _deterministic_vector(text: str, dim: int = 8) -> list[float]:
    """Produce a deterministic non-zero semantic-like vector for synthetic Param 2 tests."""
    lower = text.casefold()
    vec = [0.05] * dim
    keyword_dims = {
        0: ("tuition", "fee", "fees", "college", "विद्या", "ट्यूशन", "शुल्क"),
        1: ("hostel", "accommodation", "rent", "वास", "छात्रावास", "हॉस्टल", "किराया"),
        2: ("gujarat", "गुजरात", "surat", "सूरत"),
        3: ("rajasthan", "polytechnic", "राजस्थान", "पॉलिटेक्निक"),
        4: ("school", "pre-matric", "book", "बालिका", "स्कूली"),
        5: ("puducherry", "bursary", "merit", "पुडुचेरी", "मेरिट"),
        6: ("irrigation", "drip", "farm", "agriculture", "सिंचाई", "किसानों"),
        7: ("artisan", "toolkit", "mobility", "senior", "कारीगर", "वरिष्ठ"),
    }
    for idx, terms in keyword_dims.items():
        score = sum(1.0 for term in terms if term in lower)
        vec[idx] += score
    return vec


class SyntheticBatchProtocol:
    """Test-only documented Param 2 wire protocol supporting batched requests."""

    host = "synthetic.invalid"
    url = "https://synthetic.invalid/embed"

    def __init__(self, limits: Param2Limits | None = None) -> None:
        self.limits = limits

    def build_request(self, texts: list[str], role: EmbeddingRole) -> httpx.Request:
        return httpx.Request(
            "POST",
            self.url,
            json={"texts": texts, "role": role},
        )

    def read_vectors(self, response: httpx.Response) -> object:
        return response.json()["vectors"]


def _make_param2_adapter(
    *,
    limits: Param2Limits | None = None,
    vector_fn=None,
    fail_on_call: int | None = None,
    fail_status: int = 429,
) -> tuple[Param2Adapter, list[dict[str, object]]]:
    calls: list[dict[str, object]] = []
    compute_vec = vector_fn or _deterministic_vector

    def send(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode("utf-8"))
        calls.append(payload)
        if fail_on_call is not None and len(calls) == fail_on_call:
            return httpx.Response(fail_status, headers={"Retry-After": "15"})
        vectors = [compute_vec(text) for text in payload["texts"]]
        return httpx.Response(200, json={"vectors": vectors})

    protocol = SyntheticBatchProtocol(limits=limits)
    adapter = Param2Adapter(protocol, transport=httpx.MockTransport(send))
    return adapter, calls


def test_only_approved_fields_and_multilingual_entries_indexed(tmp_path: Path) -> None:
    real_runtime = _copy_v1_sample_to_real(tmp_path)

    # Inject forbidden extra files and extra unapproved fields inside JSON records.
    (real_runtime / "test-answers.json").write_text(
        json.dumps({"secret_test_label": "FORBIDDEN_TEST_LABEL_XYZ"}), encoding="utf-8"
    )
    (real_runtime / "user-answers.json").write_text(
        json.dumps({"user_answer": "FORBIDDEN_USER_ANSWER_XYZ"}), encoding="utf-8"
    )

    schemes_path = real_runtime / "schemes.json"
    schemes_raw = json.loads(schemes_path.read_text(encoding="utf-8"))
    schemes_raw[0]["test_label"] = "FORBIDDEN_INLINE_LABEL"
    schemes_raw[0]["user_answer"] = "FORBIDDEN_INLINE_ANSWER"
    schemes_raw[0]["contact_email"] = "helpline@forbidden.invalid"
    schemes_raw[0]["contact_phone"] = "+91 9876543210"
    schemes_raw[0]["summary"] = (
        f"{schemes_raw[0]['summary']} Reach leak@forbidden.invalid or +91 9876543210."
    )
    schemes_path.write_text(json.dumps(schemes_raw, ensure_ascii=False), encoding="utf-8")

    catalogue = Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)
    passages = extract_approved_passages(catalogue)

    assert len(passages) > 0
    fields_seen = {p.field for p in passages}
    assert {"name", "alias", "problem_description", "benefit", "retrieval"}.issubset(fields_seen)

    # Identifiable by scheme_id, language, and field
    real_001 = [p for p in passages if p.scheme_id == "REAL-001"]
    assert any(p.field == "name" and p.language == "en" for p in real_001)
    assert any(p.field == "problem_description" and p.language == "en" for p in real_001)
    assert any(p.field == "benefit" and p.language == "en" for p in real_001)
    assert any(p.field == "retrieval" and p.language == "hi" for p in real_001)

    all_text = "\n".join(p.text for p in passages)
    for forbidden in (
        "FORBIDDEN_TEST_LABEL_XYZ",
        "FORBIDDEN_USER_ANSWER_XYZ",
        "FORBIDDEN_INLINE_LABEL",
        "FORBIDDEN_INLINE_ANSWER",
        "helpline@forbidden.invalid",
        "leak@forbidden.invalid",
        "9876543210",
        "sample-portal.laabh.invalid",
        "Which expense do you need support for",
        "Near-duplicate overlap with",
    ):
        assert forbidden not in all_text

    result = build_index(
        data_mode="real",
        search_mode="local",
        project_root=tmp_path,
        index_root=tmp_path / "indexes",
    )
    assert result.manifest is not None
    loaded = load_index(
        data_mode="real",
        search_mode="local",
        catalogue=catalogue,
        index_root=tmp_path / "indexes",
    )
    assert loaded.vocab is not None
    assert "forbidden_test_label_xyz" not in loaded.vocab
    assert "forbidden_user_answer_xyz" not in loaded.vocab


def test_local_keyword_index_manifest_and_normalization(tmp_path: Path) -> None:
    catalogue = Catalogue.load(CatalogueMode.SAMPLE, project_root=REPO_ROOT)
    index_root = tmp_path / "indexes"

    res1 = build_index(
        data_mode="sample",
        search_mode="local",
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    assert res1.manifest is not None
    assert res1.manifest.label == "local keyword search"
    assert res1.manifest.data_mode == "sample"
    assert res1.manifest.search_mode == "local"
    assert res1.manifest.data_fingerprint == catalogue.fingerprint
    assert res1.manifest.model == "local-keyword-v1"
    assert res1.manifest.text_version == "laabh-passage-v1"
    assert res1.manifest.dimensions > 0
    assert res1.manifest.scheme_count == 12

    loaded1 = load_index(
        data_mode="sample",
        search_mode="local",
        catalogue=catalogue,
        index_root=index_root,
    )
    assert loaded1.vocab is not None
    # Devanagari matras preserved intact & numeric comma normalized
    assert "विद्या" in loaded1.vocab
    assert "छात्रावास" in loaded1.vocab
    assert "18000" in loaded1.vocab

    # Deterministic rebuild produces identical vocab and matrix
    res2 = build_index(
        data_mode="sample",
        search_mode="local",
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    loaded2 = load_index(
        data_mode="sample",
        search_mode="local",
        catalogue=catalogue,
        index_root=index_root,
    )
    assert res2.estimate.cached_passages == res1.estimate.total_passages
    assert loaded1.vocab == loaded2.vocab
    assert np.allclose(loaded1.vectors, loaded2.vectors)


def test_param2_build_estimates_batches_and_resumes_safely(tmp_path: Path) -> None:
    index_root = tmp_path / "indexes"
    limits = Param2Limits(max_batch_size=10, max_chars_per_input=500)

    # Build batch 0,1 then fail on call 3 (rate limit)
    adapter_fail, calls_fail = _make_param2_adapter(limits=limits, fail_on_call=3, fail_status=429)
    estimates: list[WorkloadEstimate] = []

    with pytest.raises(EmbeddingError, match="^rate_limit$"):
        build_index(
            data_mode="sample",
            search_mode="param2",
            model_id="param2-test-model",
            embedder=adapter_fail,
            limits=limits,
            project_root=REPO_ROOT,
            index_root=index_root,
            on_estimate=estimates.append,
        )

    assert len(estimates) == 1
    est1 = estimates[0]
    assert est1.cached_passages == 0
    assert est1.uncached_passages == est1.total_passages
    assert est1.max_batch_size == 10
    assert est1.planned_batches >= 3
    assert len(calls_fail) == 3
    assert all(c["role"] == "document" for c in calls_fail)
    assert all(len(c["texts"]) <= 10 for c in calls_fail)

    # No committed manifest yet since initial build failed
    manifest_path = resolve_index_dir("sample", "param2", index_root=index_root) / "manifest.json"
    assert not manifest_path.exists()

    # Resume with healthy adapter: batches 0 and 1 (20 unique texts) are already saved!
    adapter_ok, calls_ok = _make_param2_adapter(limits=limits)
    res_ok = build_index(
        data_mode="sample",
        search_mode="param2",
        model_id="param2-test-model",
        embedder=adapter_ok,
        limits=limits,
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    assert res_ok.manifest is not None
    assert res_ok.estimate.cached_passages >= 20
    assert res_ok.estimate.uncached_passages < est1.uncached_passages
    assert len(calls_ok) == res_ok.estimate.planned_batches

    # Subsequent rebuild with zero changes makes 0 live calls
    adapter_zero, calls_zero = _make_param2_adapter(limits=limits)
    res_cached = build_index(
        data_mode="sample",
        search_mode="param2",
        model_id="param2-test-model",
        embedder=adapter_zero,
        limits=limits,
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    assert res_cached.manifest is not None
    assert res_cached.estimate.uncached_passages == 0
    assert calls_zero == []


def test_param2_respects_max_chars_limit_before_sending(tmp_path: Path) -> None:
    limits = Param2Limits(max_batch_size=4, max_chars_per_input=20)
    adapter, calls = _make_param2_adapter(limits=limits)
    with pytest.raises(IndexBuildError, match="max_chars_per_input"):
        build_index(
            data_mode="sample",
            search_mode="param2",
            model_id="param2-test-model",
            embedder=adapter,
            limits=limits,
            project_root=REPO_ROOT,
            index_root=tmp_path / "indexes",
        )
    assert calls == []


def test_additions_edits_removals_and_failed_rebuild_preserves_valid_index(
    tmp_path: Path,
) -> None:
    real_runtime = _copy_v1_sample_to_real(tmp_path)
    index_root = tmp_path / "indexes"
    limits = Param2Limits(max_batch_size=25)

    # 1. Initial valid Param 2 build
    adapter1, calls1 = _make_param2_adapter(limits=limits)
    res1 = build_index(
        data_mode="real",
        search_mode="param2",
        model_id="param2-test-model",
        embedder=adapter1,
        limits=limits,
        project_root=tmp_path,
        index_root=index_root,
    )
    assert res1.manifest is not None
    fp1 = res1.manifest.data_fingerprint
    assert len(calls1) > 0

    # 2. Addition: add REAL-013 scheme
    schemes_path = real_runtime / "schemes.json"
    schemes = json.loads(schemes_path.read_text(encoding="utf-8"))
    new_scheme = json.loads(json.dumps(schemes[0]))
    new_scheme["scheme_id"] = "REAL-013"
    new_scheme["official_name"] = "Solar Rooftop Micro-Subsidy [VERIFIED]"
    new_scheme["summary"] = "Unique solar panel rooftop grant for households in Gujarat."
    new_scheme["rule_ids"] = []
    new_scheme["documents"] = []
    new_scheme["benefits"] = [
        {
            "label": "Solar panel grant",
            "amount_inr": 30000,
            "period": "one-time",
            "conditions": "For residential rooftops.",
        }
    ]
    schemes.append(new_scheme)
    schemes_path.write_text(json.dumps(schemes, ensure_ascii=False), encoding="utf-8")

    adapter_add, calls_add = _make_param2_adapter(limits=limits)
    res_add = build_index(
        data_mode="real",
        search_mode="param2",
        model_id="param2-test-model",
        embedder=adapter_add,
        limits=limits,
        project_root=tmp_path,
        index_root=index_root,
    )
    assert res_add.manifest is not None
    assert res_add.manifest.scheme_count == 13
    assert res_add.manifest.data_fingerprint != fp1
    # Only the 3 new passages (name, problem_description, benefit) were embedded!
    embedded_texts_add = [t for c in calls_add for t in c["texts"]]
    assert len(embedded_texts_add) == 3
    assert any("Solar Rooftop Micro-Subsidy" in t for t in embedded_texts_add)

    # 3. Edit: modify REAL-013 summary -> only that 1 edited passage is embedded
    schemes = json.loads(schemes_path.read_text(encoding="utf-8"))
    schemes[-1]["summary"] = "Updated solar energy rooftop battery grant for Gujarat homes."
    schemes_path.write_text(json.dumps(schemes, ensure_ascii=False), encoding="utf-8")

    adapter_edit, calls_edit = _make_param2_adapter(limits=limits)
    res_edit = build_index(
        data_mode="real",
        search_mode="param2",
        model_id="param2-test-model",
        embedder=adapter_edit,
        limits=limits,
        project_root=tmp_path,
        index_root=index_root,
    )
    assert res_edit.manifest is not None
    embedded_texts_edit = [t for c in calls_edit for t in c["texts"]]
    assert embedded_texts_edit == ["Updated solar energy rooftop battery grant for Gujarat homes."]

    # 4. Removal: remove REAL-013 -> 0 API calls needed, REAL-013 removed from index
    schemes = json.loads(schemes_path.read_text(encoding="utf-8"))
    schemes = [s for s in schemes if s["scheme_id"] != "REAL-013"]
    schemes_path.write_text(json.dumps(schemes, ensure_ascii=False), encoding="utf-8")

    adapter_rem, calls_rem = _make_param2_adapter(limits=limits)
    res_rem = build_index(
        data_mode="real",
        search_mode="param2",
        model_id="param2-test-model",
        embedder=adapter_rem,
        limits=limits,
        project_root=tmp_path,
        index_root=index_root,
    )
    assert res_rem.manifest is not None
    assert res_rem.manifest.scheme_count == 12
    assert calls_rem == []
    cat_after_rem = Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)
    loaded_after_rem = load_index(
        data_mode="real",
        search_mode="param2",
        catalogue=cat_after_rem,
        index_root=index_root,
    )
    assert all(p.scheme_id != "REAL-013" for p in loaded_after_rem.passages)

    # 5. Failed rebuild before replacing a valid index preserves the committed index
    # Add unseen REAL-014 so uncached calls are triggered, then fail before commit
    unseen_scheme = json.loads(json.dumps(new_scheme))
    unseen_scheme["scheme_id"] = "REAL-014"
    unseen_scheme["official_name"] = "Wind Energy Micro-Loan [VERIFIED]"
    unseen_scheme["summary"] = "Brand new wind turbine subsidy never seen before."
    schemes.append(unseen_scheme)
    schemes_path.write_text(json.dumps(schemes, ensure_ascii=False), encoding="utf-8")
    adapter_broken, _ = _make_param2_adapter(limits=limits, fail_on_call=1, fail_status=503)

    with pytest.raises(EmbeddingError, match="^provider_error$"):
        build_index(
            data_mode="real",
            search_mode="param2",
            model_id="param2-test-model",
            embedder=adapter_broken,
            limits=limits,
            project_root=tmp_path,
            index_root=index_root,
        )

    # Also test failure right before manifest swap
    def _abort_commit(_snapshot_dir: Path) -> None:
        raise RuntimeError("simulated crash before atomic manifest commit")

    adapter_ok2, _ = _make_param2_adapter(limits=limits)
    with pytest.raises(RuntimeError, match="simulated crash"):
        build_index(
            data_mode="real",
            search_mode="param2",
            model_id="param2-test-model",
            embedder=adapter_ok2,
            limits=limits,
            project_root=tmp_path,
            index_root=index_root,
            before_commit=_abort_commit,
        )

    # Existing valid index is completely intact and loads cleanly against its dataset
    still_valid = load_index(
        data_mode="real",
        search_mode="param2",
        catalogue=cat_after_rem,
        index_root=index_root,
    )
    assert still_valid.manifest.data_fingerprint == res_rem.manifest.data_fingerprint
    assert still_valid.manifest.scheme_count == 12


def test_never_mixes_modes_or_datasets(tmp_path: Path) -> None:
    real_runtime = _copy_v1_sample_to_real(tmp_path)
    index_root = tmp_path / "indexes"

    build_index(
        data_mode="real",
        search_mode="local",
        project_root=tmp_path,
        index_root=index_root,
    )
    sample_cat = Catalogue.load(CatalogueMode.SAMPLE, project_root=REPO_ROOT)

    # Sample local index was never built -> cannot load real index in sample mode
    with pytest.raises(IndexCompatibilityError):
        load_index(
            data_mode="sample",
            search_mode="local",
            catalogue=sample_cat,
            index_root=index_root,
        )

    # Param2 index was never built -> cannot load local index in param2 mode
    real_cat = Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)
    with pytest.raises(IndexCompatibilityError):
        load_index(
            data_mode="real",
            search_mode="param2",
            catalogue=real_cat,
            index_root=index_root,
        )

    # Dataset mutation invalidates stale index until rebuilt
    ret_path = real_runtime / "multilingual" / "retrieval.jsonl"
    ret_path.write_text(
        ret_path.read_text(encoding="utf-8")
        + '{"entry_id":"REAL-RET-NEW","scheme_id":"REAL-001","language":"en","text":"New Gujarat scholarship text"}\n',
        encoding="utf-8",
    )
    mutated_cat = Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)
    with pytest.raises(IndexCompatibilityError, match="data_fingerprint"):
        load_index(
            data_mode="real",
            search_mode="local",
            catalogue=mutated_cat,
            index_root=index_root,
        )


def test_cli_build_index_local_and_param2_missing_config(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    index_root = tmp_path / "indexes"
    code_local = build_index_cli.main(
        [
            "--data-mode",
            "sample",
            "--search-mode",
            "local",
            "--index-root",
            str(index_root),
        ]
    )
    out_local = capsys.readouterr()
    assert code_local == 0
    assert "estimate data_mode=sample search_mode=local" in out_local.out
    assert "label='local keyword search'" in out_local.out
    assert out_local.err == ""

    # Param2 CLI fails safely with missing_configuration when unconfigured
    monkeypatch.delenv("BHARATGEN_API_KEY", raising=False)
    monkeypatch.delenv("BHARATGEN_EMBEDDING_URL", raising=False)
    monkeypatch.setenv("BHARATGEN_MODEL_ID", "param2-placeholder")
    code_param2 = build_index_cli.main(
        [
            "--data-mode",
            "sample",
            "--search-mode",
            "param2",
            "--index-root",
            str(index_root),
        ]
    )
    out_param2 = capsys.readouterr()
    assert code_param2 == 1
    assert "estimate data_mode=sample search_mode=param2" in out_param2.out
    assert "category=missing_configuration" in out_param2.err


def test_shared_search_interface_local_and_param2_cosine(tmp_path: Path) -> None:
    index_root = tmp_path / "indexes"
    limits = Param2Limits(max_batch_size=30)

    # Local build + search
    build_index(
        data_mode="sample",
        search_mode="local",
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    local_res = search_schemes(
        "college tuition fee grant in Gujarat",
        data_mode="sample",
        search_mode="local",
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    assert local_res.search_label == "local keyword search"
    assert local_res.similarity_is_eligibility_probability is False
    assert len(local_res.candidates) > 0
    assert local_res.candidates[0].score_kind == "local_keyword_cosine"
    assert local_res.candidates[0].scheme_id in ("TEST-001", "TEST-004")

    # Param 2 build + search (embed user search ONCE with query role)
    adapter, calls = _make_param2_adapter(limits=limits)
    build_index(
        data_mode="sample",
        search_mode="param2",
        model_id="param2-test-model",
        embedder=adapter,
        limits=limits,
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    calls.clear()

    p2_res = search_schemes(
        "college tuition fee grant in Gujarat",
        data_mode="sample",
        search_mode="param2",
        model_id="param2-test-model",
        embedder=adapter,
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    assert len(calls) == 1
    assert calls[0] == {"texts": ["college tuition fee grant in Gujarat"], "role": "query"}
    assert p2_res.search_label == "param2"
    assert p2_res.similarity_is_eligibility_probability is False
    assert p2_res.candidates[0].score_kind == "param2_cosine"
    assert p2_res.candidates[0].scheme_id in ("TEST-001", "TEST-004")


def test_param2_rejects_inconsistent_dimensions_zero_and_non_finite(tmp_path: Path) -> None:
    index_root = tmp_path / "indexes"
    limits = Param2Limits(max_batch_size=30)
    adapter, _ = _make_param2_adapter(limits=limits)
    build_index(
        data_mode="sample",
        search_mode="param2",
        model_id="param2-test-model",
        embedder=adapter,
        limits=limits,
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    catalogue = Catalogue.load(CatalogueMode.SAMPLE, project_root=REPO_ROOT)
    loaded = load_index(
        data_mode="sample",
        search_mode="param2",
        catalogue=catalogue,
        index_root=index_root,
    )

    # 1. Inconsistent query dimension
    wrong_dim_adapter, _ = _make_param2_adapter(vector_fn=lambda _: [1.0, 2.0, 3.0])
    engine_wrong_dim = SchemeSearchEngine(
        catalogue=catalogue, loaded_index=loaded, embedder=wrong_dim_adapter
    )
    with pytest.raises(SearchValidationError, match="dimension mismatch"):
        engine_wrong_dim.search("tuition")

    # 2. Zero query vector rejected by adapter/search
    zero_adapter, _ = _make_param2_adapter(vector_fn=lambda _: [0.0] * 8)
    engine_zero = SchemeSearchEngine(
        catalogue=catalogue, loaded_index=loaded, embedder=zero_adapter
    )
    with pytest.raises((EmbeddingError, SearchValidationError)):
        engine_zero.search("tuition")

    # 3. Non-finite query vector rejected
    class NanEmbedder:
        def embed(self, texts: list[str], role: EmbeddingRole) -> list[list[float]]:
            return [[float("nan")] + [1.0] * 7]

    engine_nan = SchemeSearchEngine(
        catalogue=catalogue, loaded_index=loaded, embedder=NanEmbedder()
    )
    with pytest.raises(SearchValidationError, match="non-finite"):
        engine_nan.search("tuition")

    # 4. Corrupted indexed matrix (zero row or NaN) rejected on load
    snap_dir = resolve_index_dir("sample", "param2", index_root=index_root) / "snapshots" / loaded.manifest.snapshot_id
    vecs = np.load(snap_dir / "vectors.npy")
    vecs_zero = vecs.copy()
    vecs_zero[0] = 0.0
    np.save(snap_dir / "vectors.npy", vecs_zero)
    with pytest.raises(IndexCompatibilityError, match="zero vector"):
        load_index(
            data_mode="sample",
            search_mode="param2",
            catalogue=catalogue,
            index_root=index_root,
        )

    vecs_nan = vecs.copy()
    vecs_nan[0, 0] = np.nan
    np.save(snap_dir / "vectors.npy", vecs_nan)
    with pytest.raises(IndexCompatibilityError, match="NaN or infinite"):
        load_index(
            data_mode="sample",
            search_mode="param2",
            catalogue=catalogue,
            index_root=index_root,
        )


def test_collapses_repeated_passages_and_deterministic_ties(tmp_path: Path) -> None:
    index_root = tmp_path / "indexes"
    build_index(
        data_mode="sample",
        search_mode="local",
        project_root=REPO_ROOT,
        index_root=index_root,
    )

    # Devanagari query should collapse TEST-003 passages and pick the Hindi supporting passage
    hi_res = search_schemes(
        "कॉलेज की फीस और हॉस्टल दोनों के लिए सहायता",
        data_mode="sample",
        search_mode="local",
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    scheme_ids = [c.scheme_id for c in hi_res.candidates]
    assert len(scheme_ids) == len(set(scheme_ids))
    assert hi_res.candidates[0].scheme_id == "TEST-003"
    assert hi_res.candidates[0].supporting_passage.language == "hi"

    # Deterministic ordering on exact ties in Param 2 cosine similarity
    limits = Param2Limits(max_batch_size=30)
    # Give every text an identical vector to force exact similarity=1.0 ties across all 12 schemes
    tie_adapter, _ = _make_param2_adapter(
        limits=limits, vector_fn=lambda _: [1.0, 0.0, 0.0, 0.0]
    )
    build_index(
        data_mode="sample",
        search_mode="param2",
        model_id="param2-tie-model",
        embedder=tie_adapter,
        limits=limits,
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    tie_res1 = search_schemes(
        "any query",
        data_mode="sample",
        search_mode="param2",
        model_id="param2-tie-model",
        embedder=tie_adapter,
        top_k=12,
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    tie_res2 = search_schemes(
        "any query",
        data_mode="sample",
        search_mode="param2",
        model_id="param2-tie-model",
        embedder=tie_adapter,
        top_k=12,
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    assert [c.scheme_id for c in tie_res1.candidates] == [f"TEST-{i:03d}" for i in range(1, 13)]
    assert tie_res1.candidates == tie_res2.candidates


def test_explicit_scope_and_place_of_study_vs_confirmed_domicile(tmp_path: Path) -> None:
    index_root = tmp_path / "indexes"
    build_index(
        data_mode="sample",
        search_mode="local",
        project_root=REPO_ROOT,
        index_root=index_root,
    )

    # 1. State named in query + place_of_study="Rajasthan" WITHOUT confirmed_domicile:
    # must NOT treat Rajasthan as confirmed domicile or exclude non-Rajasthan schemes.
    unconfirmed = search_schemes(
        "Rajasthan polytechnic hostel scholarship",
        data_mode="sample",
        search_mode="local",
        scope=SearchScope(place_of_study="Rajasthan", confirmed_domicile=None),
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    ids_unconfirmed = [c.scheme_id for c in unconfirmed.candidates]
    assert "TEST-008" in ids_unconfirmed
    assert "TEST-002" in ids_unconfirmed  # Gujarat hostel not wrongly excluded by place_of_study
    assert "TEST-003" in ids_unconfirmed  # All-India scheme remains included
    t8 = next(c for c in unconfirmed.candidates if c.scheme_id == "TEST-008")
    assert t8.domicile_requirements == ("Rajasthan",)
    assert t8.domicile_confirmed is False

    # 2. place_of_study="Rajasthan" WITH confirmed_domicile="Gujarat":
    # Rajasthan domicile scheme TEST-008 MUST be excluded; Gujarat and All-India schemes remain!
    gujarat_domicile = search_schemes(
        "Rajasthan polytechnic hostel scholarship",
        data_mode="sample",
        search_mode="local",
        scope=SearchScope(place_of_study="Rajasthan", confirmed_domicile="Gujarat"),
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    ids_guj = [c.scheme_id for c in gujarat_domicile.candidates]
    assert "TEST-008" not in ids_guj
    assert "TEST-002" in ids_guj
    assert "TEST-003" in ids_guj
    t2 = next(c for c in gujarat_domicile.candidates if c.scheme_id == "TEST-002")
    assert t2.domicile_confirmed is True

    # 3. Explicit closed-window exclusion
    with_closed = search_schemes(
        "coaching stipend Surat 2025",
        data_mode="sample",
        search_mode="local",
        scope=SearchScope(exclude_closed_windows=False),
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    assert any(c.scheme_id == "TEST-009" for c in with_closed.candidates)

    without_closed = search_schemes(
        "coaching stipend Surat 2025",
        data_mode="sample",
        search_mode="local",
        scope=SearchScope(exclude_closed_windows=True),
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    assert all(c.scheme_id != "TEST-009" for c in without_closed.candidates)


def test_weak_matches_duplicates_irrelevant_and_configurable_thresholds(tmp_path: Path) -> None:
    index_root = tmp_path / "indexes"
    build_index(
        data_mode="sample",
        search_mode="local",
        project_root=REPO_ROOT,
        index_root=index_root,
    )

    # Duplicates / near-duplicates: TEST-001 and TEST-004 returned distinctly, collapsed once each
    dup_res = search_schemes(
        "college tuition fee grant in Gujarat",
        data_mode="sample",
        search_mode="local",
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    dup_ids = [c.scheme_id for c in dup_res.candidates]
    assert "TEST-001" in dup_ids
    assert "TEST-004" in dup_ids
    assert len(dup_ids) == len(set(dup_ids))

    # Weak matches controlled by configurable similarity threshold
    weak_low_thresh = search_schemes(
        "registered course expenses year",
        data_mode="sample",
        search_mode="local",
        config=SearchConfig(local_min_similarity=0.01),
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    assert len(weak_low_thresh.candidates) > 0

    weak_high_thresh = search_schemes(
        "registered course expenses year",
        data_mode="sample",
        search_mode="local",
        config=SearchConfig(local_min_similarity=0.60),
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    assert len(weak_high_thresh.candidates) == 0

    # Irrelevant request returns 0 matches in local mode
    irrelevant_local = search_schemes(
        "quantum spacecraft warp propulsion astronaut",
        data_mode="sample",
        search_mode="local",
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    assert irrelevant_local.candidates == ()

    # Irrelevant request in Param 2 mode (orthogonal vector -> similarity 0.0 -> filtered out)
    limits = Param2Limits(max_batch_size=30)

    def _irrelevant_aware_vec(text: str) -> list[float]:
        if "spacecraft" in text.casefold():
            return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0]
        return _deterministic_vector(text, dim=8) + [0.0]

    p2_adapter, _ = _make_param2_adapter(limits=limits, vector_fn=_irrelevant_aware_vec)
    build_index(
        data_mode="sample",
        search_mode="param2",
        model_id="param2-irrelevant-test",
        embedder=p2_adapter,
        limits=limits,
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    irrelevant_p2 = search_schemes(
        "quantum spacecraft warp propulsion",
        data_mode="sample",
        search_mode="param2",
        model_id="param2-irrelevant-test",
        embedder=p2_adapter,
        config=SearchConfig(param2_min_similarity=0.25),
        project_root=REPO_ROOT,
        index_root=index_root,
    )
    assert irrelevant_p2.candidates == ()
