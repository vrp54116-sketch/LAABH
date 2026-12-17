import json
from pathlib import Path
from shutil import copyfile, copytree

import pytest

from app.runtime_contract import DEFAULT_RUNTIME, validate_runtime


def test_loads_local_v1_fixture() -> None:
    assert validate_runtime() == []


def test_rejects_broken_v1_retrieval_reference(tmp_path: Path) -> None:
    runtime = tmp_path / "runtime"
    copytree(DEFAULT_RUNTIME, runtime)
    broken = Path(__file__).with_name("fixtures") / "broken-retrieval.jsonl"
    copyfile(broken, runtime / "multilingual/retrieval.jsonl")

    errors = validate_runtime(runtime)
    assert len(errors) == 1
    assert "unknown scheme_id 'TEST-missing-scheme'" in errors[0]


def test_release_validation_rejects_synthetic_v1_records() -> None:
    errors = validate_runtime(release=True)
    assert any("release IDs cannot start with TEST-" in error for error in errors)
    assert any("review_status must be 'verified'" in error for error in errors)


@pytest.mark.parametrize(
    ("field", "value", "diagnostic"),
    [
        ("checked_at", "2026-02-30", "$[0].checked_at"),
        ("benefits", [{"label": "Sample", "amount_inr": "2500", "period": None, "conditions": None}],
         "$[0].benefits[0].amount_inr"),
        ("documents", ["TEST-missing"], "unknown document_id"),
        ("jurisdictions", ["IN-ALL"], "requires jurisdictions evidence"),
    ],
)
def test_invalid_scheme_field(tmp_path, field, value, diagnostic):
    runtime = copytree(DEFAULT_RUNTIME, tmp_path / "runtime")
    target = runtime / "schemes.json"
    schemes = json.loads(target.read_text(encoding="utf-8"))
    schemes[0][field] = value
    target.write_text(json.dumps(schemes), encoding="utf-8")

    assert any(diagnostic in error for error in validate_runtime(runtime))


def test_schemes_must_be_sorted(tmp_path):
    runtime = copytree(DEFAULT_RUNTIME, tmp_path / "runtime")
    target = runtime / "schemes.json"
    schemes = json.loads(target.read_text(encoding="utf-8"))
    target.write_text(json.dumps(schemes[::-1]), encoding="utf-8")

    assert "schemes.json: schemes must be sorted by scheme_id" in validate_runtime(runtime)


def test_unsupported_rule_reports_manual_review(tmp_path):
    runtime = copytree(DEFAULT_RUNTIME, tmp_path / "runtime")
    target = runtime / "eligibility/rules.json"
    rules = json.loads(target.read_text(encoding="utf-8"))
    rules[0]["expression"]["op"] = "custom"
    target.write_text(json.dumps(rules), encoding="utf-8")

    assert any("manual review required" in error for error in validate_runtime(runtime))


def test_registry_requires_final_url_column(tmp_path):
    runtime = copytree(DEFAULT_RUNTIME, tmp_path / "runtime")
    (runtime / "sources/registry.csv").write_text("source_id\n", encoding="utf-8")

    assert any("missing required source_id or final_url header" in error
               for error in validate_runtime(runtime))


def test_release_accepts_verified_records(tmp_path):
    runtime = copytree(DEFAULT_RUNTIME, tmp_path / "runtime")
    for path in runtime.rglob("*"):
        if path.suffix in {".json", ".jsonl", ".csv"} and not path.name.endswith("schema.json"):
            text = path.read_text(encoding="utf-8")
            path.write_text(text.replace("TEST-", "release-"), encoding="utf-8")
    target = runtime / "schemes.json"
    schemes = json.loads(target.read_text(encoding="utf-8"))
    for scheme in schemes:
        scheme["review_status"] = "verified"
    target.write_text(json.dumps(schemes), encoding="utf-8")

    assert validate_runtime(runtime, release=True) == []
