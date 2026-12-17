from __future__ import annotations

import json
import shutil
from pathlib import Path

import jsonschema
import pytest

from app.catalogue import (
    Catalogue,
    CatalogueLoadError,
    CatalogueMode,
    CatalogueValidationError,
    ChecklistPath,
    ComparisonOp,
    RecordNotFoundError,
    ReviewStatus,
    RuleGroup,
    RulePredicate,
    SchemeLevel,
    UnsafePathError,
    WindowStatus,
    load_catalogue,
)
from app.catalogue.adapters import APPROVED_RUNTIME_FILES

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_RUNTIME = REPO_ROOT / "fixtures" / "runtime"


def _copy_v1_sample_to_real(target_root: Path) -> Path:
    """Copy only the seven CONTRACT.md v1 runtime files into tmp_path/laabh-data/runtime
    and rewrite TEST- IDs and review_status to verified real-mode records.
    """
    real_runtime = target_root / "laabh-data" / "runtime"
    for rel_path in APPROVED_RUNTIME_FILES:
        src = FIXTURES_RUNTIME / rel_path
        dst = real_runtime / rel_path
        dst.parent.mkdir(parents=True, exist_ok=True)
        content = src.read_text(encoding="utf-8")
        content = content.replace("TEST-", "REAL-").replace('"sample"', '"verified"')
        dst.write_text(content, encoding="utf-8")
    return real_runtime


def test_sample_fixtures_conform_to_all_json_schemas() -> None:
    json_pairs = [
        ("schemes.json", "schema.json"),
        ("eligibility/rules.json", "eligibility/rules.schema.json"),
        ("documents/checklists.json", "documents/checklists.schema.json"),
        ("questions/question-bank.json", "questions/question-bank.schema.json"),
    ]
    for data_rel, schema_rel in json_pairs:
        data = json.loads((FIXTURES_RUNTIME / data_rel).read_text(encoding="utf-8"))
        schema = json.loads((FIXTURES_RUNTIME / schema_rel).read_text(encoding="utf-8"))
        validator = jsonschema.Draft202012Validator(
            schema, format_checker=jsonschema.FormatChecker()
        )
        validator.validate(data)

    jsonl_pairs = [
        ("sources/evidence.jsonl", "sources/evidence.schema.json"),
        ("multilingual/retrieval.jsonl", "multilingual/retrieval.schema.json"),
    ]
    for data_rel, schema_rel in jsonl_pairs:
        schema = json.loads((FIXTURES_RUNTIME / schema_rel).read_text(encoding="utf-8"))
        validator = jsonschema.Draft202012Validator(
            schema, format_checker=jsonschema.FormatChecker()
        )
        lines = (FIXTURES_RUNTIME / data_rel).read_text(encoding="utf-8").splitlines()
        assert len(lines) > 0
        for line in lines:
            validator.validate(json.loads(line))


def test_valid_sample_catalogue_interface_and_coverage() -> None:
    catalogue = load_catalogue(CatalogueMode.SAMPLE, project_root=REPO_ROOT)

    assert catalogue.mode is CatalogueMode.SAMPLE
    schemes = catalogue.list_schemes()
    assert len(schemes) == 12
    assert all(s.id.startswith("TEST-") for s in schemes)
    assert all(s.review_status is ReviewStatus.SAMPLE for s in schemes)
    assert all(
        s.apply_url is None or ".invalid/" in s.apply_url for s in schemes
    )

    # Filtering & listing
    assert len(catalogue.list_schemes(window_status=WindowStatus.CLOSED)) == 1
    assert catalogue.list_schemes(jurisdiction="Rajasthan")[0].id == "TEST-008"
    assert len(catalogue.list_schemes(level=SchemeLevel.CENTRAL)) == 2
    assert catalogue.list_schemes(category="agriculture")[0].id == "TEST-010"

    # Lookup by ID
    tuition = catalogue.require_scheme("TEST-001")
    assert tuition.name is not None and "[SAMPLE]" in tuition.name
    assert catalogue.get_scheme("NON-EXISTENT") is None
    with pytest.raises(RecordNotFoundError):
        catalogue.require_scheme("NON-EXISTENT")

    # Expense choices linked to different programmes via TEST-Q-EXPENSE
    choices = catalogue.resolve_question_choices("TEST-Q-EXPENSE")
    assert [c.id for c in choices] == ["tuition", "accommodation", "combined"]

    def _expense_predicates(scheme_id: str) -> list[RulePredicate]:
        preds: list[RulePredicate] = []
        for rule in catalogue.resolve_rules(scheme_id):
            expr = rule.expression
            children = expr.children if isinstance(expr, RuleGroup) else (expr,)
            for child in children:
                if isinstance(child, RulePredicate) and child.question_id == "TEST-Q-EXPENSE":
                    preds.append(child)
        return preds

    assert _expense_predicates("TEST-001")[0].value == "tuition"
    assert _expense_predicates("TEST-002")[0].value == "accommodation"
    assert _expense_predicates("TEST-003")[0].value == "combined"

    # Uncertain eligibility clause (TEST-005)
    uncertain = catalogue.require_scheme("TEST-005")
    assert uncertain.issues
    assert "Clause 4(b)" in uncertain.issues[0]
    assert "Clause 4(b)" in catalogue.resolve_evidence("TEST-005")[0].fact

    # School-age near-match (TEST-006)
    school_rules = catalogue.resolve_rules("TEST-006")
    assert isinstance(school_rules[0].expression, RuleGroup)
    age_preds = [
        c for c in school_rules[0].expression.children
        if isinstance(c, RulePredicate) and c.field == "age"
    ]
    assert age_preds[0].op is ComparisonOp.LTE and age_preds[0].value == 16

    # Private hostel with conditional evidence (TEST-007)
    checklists = catalogue.resolve_checklists("TEST-007")
    conditional_items = [c for c in checklists if c.document.trigger_rule_id is not None]
    assert len(conditional_items) == 2
    assert all(c.document.path is ChecklistPath.FRESH for c in conditional_items)
    assert all(c.document.alternative_group == "HOSTEL_PROOF" for c in conditional_items)
    assert all(c.trigger_rule is not None and c.trigger_rule.id == "TEST-RULE-008" for c in conditional_items)
    assert all("Conditional evidence" in c.evidence[0].fact for c in conditional_items)

    # Full bundle resolution
    detail = catalogue.resolve_scheme_detail("TEST-007")
    assert detail.scheme.id == "TEST-007"
    assert {q.id for q in detail.questions} == {"TEST-Q-EXPENSE", "TEST-Q-HOSTEL", "TEST-Q-STATE"}
    assert len(detail.sources) == 1
    assert len(detail.retrieval_entries) == 2

    # Development queries are outside searchable retrieval entries
    dev_queries = json.loads((REPO_ROOT / "docs" / "dev-queries.json").read_text(encoding="utf-8"))
    retrieval_texts = {entry.text for entry in catalogue.list_retrieval_entries()}
    for q in dev_queries["queries"]:
        assert q["text"] not in retrieval_texts


def test_sample_loader_rejects_verified_status(tmp_path: Path) -> None:
    runtime = tmp_path / "fixtures" / "runtime"
    shutil.copytree(FIXTURES_RUNTIME, runtime)
    path = runtime / "schemes.json"
    schemes = json.loads(path.read_text(encoding="utf-8"))
    schemes[0]["review_status"] = "verified"
    path.write_text(json.dumps(schemes), encoding="utf-8")
    with pytest.raises(CatalogueValidationError, match="must have review_status='sample'"):
        Catalogue.load(CatalogueMode.SAMPLE, project_root=tmp_path)


def test_corrupt_json_jsonl_and_bad_csv_header(tmp_path: Path) -> None:
    real_runtime = _copy_v1_sample_to_real(tmp_path)
    # Corrupt JSON
    (real_runtime / "schemes.json").write_text("{not valid json", encoding="utf-8")
    with pytest.raises(CatalogueValidationError, match="Corrupt JSON"):
        Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)

    # Restore and test corrupt JSONL line
    shutil.rmtree(real_runtime)
    real_runtime = _copy_v1_sample_to_real(tmp_path)
    lines = (real_runtime / "sources" / "evidence.jsonl").read_text(encoding="utf-8").splitlines()
    lines[2] = "{broken jsonl"
    (real_runtime / "sources" / "evidence.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(CatalogueValidationError, match="line 3"):
        Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)

    # Restore and test missing CSV header column in sources/registry.csv
    shutil.rmtree(real_runtime)
    real_runtime = _copy_v1_sample_to_real(tmp_path)
    (real_runtime / "sources" / "registry.csv").write_text("source_id\nREAL-SRC-001\n", encoding="utf-8")
    with pytest.raises(CatalogueValidationError, match="missing required columns: final_url"):
        Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)


def test_non_latin_text_preserved(tmp_path: Path) -> None:
    sample = Catalogue.load(CatalogueMode.SAMPLE, project_root=REPO_ROOT)
    hi_entries = sample.list_retrieval_entries(language="hi")
    assert len(hi_entries) >= 8
    assert any("छात्रावास" in entry.text for entry in hi_entries)

    q_expense = sample.get_question("TEST-Q-EXPENSE")
    assert q_expense is not None
    assert "आपको किस खर्च" in q_expense.labels["hi"]
    assert q_expense.labels["hi-Latn"].startswith("Aapko")

    # Also test loading non-Latin Devanagari + Gujarati text in a clean 7-file real-mode runtime
    real_runtime = _copy_v1_sample_to_real(tmp_path)
    ret_path = real_runtime / "multilingual" / "retrieval.jsonl"
    ret_lines = ret_path.read_text(encoding="utf-8").splitlines()
    guj_row = json.dumps(
        {
            "entry_id": "REAL-RET-GUJ-1",
            "scheme_id": "REAL-001",
            "language": "gu",
            "text": "નવ વિદ્યા કોલેજ ટ્યુશન સહાય: ગુજરાતી ઉદાહરણ",
        },
        ensure_ascii=False,
    )
    ret_path.write_text("\n".join([*ret_lines, guj_row]) + "\n", encoding="utf-8")

    real_cat = Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)
    guj_entries = real_cat.list_retrieval_entries(language="gu")
    assert len(guj_entries) == 1
    assert guj_entries[0].text == "નવ વિદ્યા કોલેજ ટ્યુશન સહાય: ગુજરાતી ઉદાહરણ"


def test_missing_and_empty_real_data_fails_without_fallback(tmp_path: Path) -> None:
    # Missing laabh-data/runtime entirely -> must fail, never fall back to fixtures
    with pytest.raises(CatalogueLoadError, match="real mode does not exist"):
        Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)

    # Missing single required file
    real_runtime = _copy_v1_sample_to_real(tmp_path)
    (real_runtime / "questions" / "question-bank.json").unlink()
    with pytest.raises(CatalogueLoadError, match="question-bank.json"):
        Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)

    # Empty JSON array
    shutil.rmtree(real_runtime)
    real_runtime = _copy_v1_sample_to_real(tmp_path)
    (real_runtime / "schemes.json").write_text("[]", encoding="utf-8")
    with pytest.raises(CatalogueValidationError, match="empty"):
        Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)

    # Header-only CSV
    shutil.rmtree(real_runtime)
    real_runtime = _copy_v1_sample_to_real(tmp_path)
    (real_runtime / "sources" / "registry.csv").write_text("source_id,final_url\n", encoding="utf-8")
    with pytest.raises(CatalogueValidationError, match="0 data rows"):
        Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)


def test_fixture_id_rejected_in_real_mode(tmp_path: Path) -> None:
    real_runtime = _copy_v1_sample_to_real(tmp_path)
    schemes_path = real_runtime / "schemes.json"
    schemes = json.loads(schemes_path.read_text(encoding="utf-8"))
    schemes[0]["scheme_id"] = "TEST-001"
    schemes_path.write_text(json.dumps(schemes), encoding="utf-8")

    with pytest.raises(CatalogueValidationError, match="Fixture ID 'TEST-001'.*prohibited in real mode"):
        Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)

    # Also verify a valid real-mode catalogue never exposes fixture IDs
    shutil.rmtree(real_runtime)
    _copy_v1_sample_to_real(tmp_path)
    real_cat = Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)
    assert real_cat.get_scheme("TEST-001") is None
    assert real_cat.get_scheme("REAL-001") is not None


def test_rejects_repeated_ids_dangling_refs_and_unsafe_paths(tmp_path: Path) -> None:
    # Repeated ID
    real_runtime = _copy_v1_sample_to_real(tmp_path)
    rules_path = real_runtime / "eligibility" / "rules.json"
    rules = json.loads(rules_path.read_text(encoding="utf-8"))
    rules[1]["rule_id"] = rules[0]["rule_id"]
    rules_path.write_text(json.dumps(rules), encoding="utf-8")
    with pytest.raises(CatalogueValidationError, match="Repeated rule ID"):
        Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)

    # Dangling reference
    shutil.rmtree(real_runtime)
    real_runtime = _copy_v1_sample_to_real(tmp_path)
    rules_path = real_runtime / "eligibility" / "rules.json"
    rules = json.loads(rules_path.read_text(encoding="utf-8"))
    rules[0]["evidence_ids"] = ["REAL-EVID-DOES-NOT-EXIST"]
    rules_path.write_text(json.dumps(rules), encoding="utf-8")
    with pytest.raises(CatalogueValidationError, match="Dangling reference"):
        Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)

    # Unsafe symlink escaping runtime directory
    shutil.rmtree(real_runtime)
    real_runtime = _copy_v1_sample_to_real(tmp_path)
    outside_file = tmp_path / "outside.json"
    outside_file.write_text("[]", encoding="utf-8")
    schemes_file = real_runtime / "schemes.json"
    schemes_file.unlink()
    schemes_file.symlink_to(outside_file)
    with pytest.raises(UnsafePathError, match="outside approved boundary"):
        Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)


def test_deterministic_fingerprint_excludes_non_runtime_files(tmp_path: Path) -> None:
    real_runtime = _copy_v1_sample_to_real(tmp_path)
    cat_before = Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)

    # Add excluded artifacts: test answers, reports, ZIP files, unrelated directories
    (real_runtime / "test-answers.json").write_text('{"answer": 42}', encoding="utf-8")
    (real_runtime / "report.md").write_text("# Report\n", encoding="utf-8")
    (real_runtime / "bundle.zip").write_bytes(b"PK\x03\x04dummyzip")
    unrelated = real_runtime / "unrelated_dir"
    unrelated.mkdir()
    (unrelated / "notes.txt").write_text("ignore me", encoding="utf-8")

    cat_after = Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)
    assert cat_before.fingerprint == cat_after.fingerprint
    assert cat_before.record_counts == cat_after.record_counts
    assert cat_after.record_counts["schemes.json"] == 12
    assert cat_after.record_counts["sources/registry.csv"] == 12

    # Modifying an approved runtime file changes the fingerprint
    ret_path = real_runtime / "multilingual" / "retrieval.jsonl"
    ret_path.write_text(
        ret_path.read_text(encoding="utf-8")
        + '{"entry_id": "REAL-RET-EXTRA", "scheme_id": "REAL-001", "language": "en", "text": "extra"}\n',
        encoding="utf-8",
    )
    cat_modified = Catalogue.load(CatalogueMode.REAL, project_root=tmp_path)
    assert cat_modified.fingerprint != cat_before.fingerprint
    assert cat_modified.record_counts["multilingual/retrieval.jsonl"] == 25


@pytest.mark.parametrize(("url", "expected"), [
    ("https://education.gov.in/apply", "https://education.gov.in/apply"),
    ("https://service.nic.in/apply", "https://service.nic.in/apply"),
    ("http://education.gov.in/apply", None),
    ("https://education.gov.in.invalid/apply", None),
    ("https://user@education.gov.in/apply", None),
    ("https://education.gov.in:8080/apply", None),
])
def test_real_application_destination_requires_official_https(url, expected):
    from app.catalogue.adapters import _application_url

    assert _application_url(url, "apply_url", CatalogueMode.REAL) == expected
