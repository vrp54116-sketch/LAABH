"""Validate a LAABH v1 directory against the schemas bundled with the app."""

import argparse
import csv
import json
from pathlib import Path
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator, FormatChecker

DEFAULT_RUNTIME = Path(__file__).resolve().parents[2] / "fixtures" / "runtime"

SCHEMAS = {
    "schemes.json": "schema.json",
    "eligibility/rules.json": "eligibility/rules.schema.json",
    "questions/question-bank.json": "questions/question-bank.schema.json",
    "documents/checklists.json": "documents/checklists.schema.json",
    "sources/registry.csv": "sources/registry.schema.json",
    "sources/evidence.jsonl": "sources/evidence.schema.json",
    "multilingual/retrieval.jsonl": "multilingual/retrieval.schema.json",
}
FORMATS = FormatChecker()


@FORMATS.checks("uri", raises=ValueError)
def is_http_url(value):
    if not isinstance(value, str):
        return True
    if any(character.isspace() or ord(character) < 32 for character in value):
        return False
    url = urlsplit(value)
    port = url.port
    return url.scheme in {"http", "https"} and bool(url.hostname) and (
        port is None or 0 <= port <= 65535
    )


def reject_constant(value):
    raise ValueError(f"{value} is not a JSON number")


def read_inputs(root, errors, *, allow_pending=False):
    inputs = {}
    for filename, schema_path in SCHEMAS.items():
        schema = json.loads((DEFAULT_RUNTIME / schema_path).read_text(encoding="utf-8"))
        if allow_pending and filename == "schemes.json":
            enum_vals = schema["items"]["properties"]["review_status"]["enum"]
            if "pending" not in enum_vals:
                enum_vals.append("pending")
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema, format_checker=FORMATS)
        try:
            with (root / filename).open(encoding="utf-8", newline="") as stream:
                if filename.endswith(".csv"):
                    reader = csv.DictReader(stream, strict=True)
                    columns = reader.fieldnames or []
                    if not set(schema["required"]) <= set(columns):
                        raise ValueError("missing required source_id or final_url header")
                    if len(columns) != len(set(columns)):
                        raise ValueError("duplicate CSV header")
                    rows = []
                    for row in reader:
                        if None in row or None in row.values():
                            raise ValueError(f"line {reader.line_num} does not match the CSV header")
                        rows.append((f":{reader.line_num}", row))
                elif filename.endswith(".jsonl"):
                    rows = []
                    for line_number, line in enumerate(stream, 1):
                        try:
                            row = json.loads(line, parse_constant=reject_constant)
                        except ValueError as exc:
                            raise ValueError(f"line {line_number}: {exc}") from exc
                        rows.append((f":{line_number}", row))
                else:
                    rows = [("", json.load(stream, parse_constant=reject_constant))]
        except (OSError, ValueError, csv.Error) as exc:
            errors.append(f"{filename}: {exc}")
            continue

        for location, value in rows:
            for error in validator.iter_errors(value):
                suffix = f" {error.json_path}" if error.absolute_path else ""
                manual = ""
                if filename == "eligibility/rules.json" and "expression" in error.absolute_path:
                    manual = "manual review required for invalid or unsupported expression: "
                errors.append(f"{filename}{location}{suffix}: {manual}{error.message}")

        inputs[filename] = rows[0][1] if filename.endswith(".json") else [
            row for _, row in rows
        ]
    return inputs


def validate_runtime(root=DEFAULT_RUNTIME, *, release=False, allow_pending=False) -> list[str]:
    """Return diagnostics for schema and cross-file violations."""
    errors = []
    inputs = read_inputs(Path(root), errors, allow_pending=allow_pending)
    if errors:
        return errors

    def check_id(identifier, location):
        if release and identifier.startswith("TEST-"):
            errors.append(f"{location}: release IDs cannot start with TEST-")
        if not release and not identifier.startswith("TEST-"):
            errors.append(f"{location}: fixture IDs must start with TEST-")

    def index(filename, key):
        result = {}
        for row in inputs[filename]:
            identifier = row[key]
            check_id(identifier, f"{filename} {identifier}")
            if identifier in result:
                errors.append(f"{filename}: duplicate {key} {identifier!r}")
            result[identifier] = row
        return result

    def reference(target, identifier, location, key, scheme_id=None):
        row = target.get(identifier)
        if row is None:
            errors.append(f"{location}: unknown {key} {identifier!r}")
        elif scheme_id is not None and row["scheme_id"] != scheme_id:
            errors.append(f"{location}: {key} {identifier!r} belongs to another scheme")
        return row

    schemes = index("schemes.json", "scheme_id")
    rules = index("eligibility/rules.json", "rule_id")
    questions = index("questions/question-bank.json", "question_id")
    documents = index("documents/checklists.json", "document_id")
    sources = index("sources/registry.csv", "source_id")
    evidence = index("sources/evidence.jsonl", "evidence_id")
    retrieval = index("multilingual/retrieval.jsonl", "entry_id")

    scheme_ids = [scheme["scheme_id"] for scheme in inputs["schemes.json"]]
    if scheme_ids != sorted(scheme_ids):
        errors.append("schemes.json: schemes must be sorted by scheme_id")

    evidence_sources = {}
    for evidence_id, row in evidence.items():
        scheme_id = row["scheme_id"]
        location = f"sources/evidence.jsonl {evidence_id}"
        reference(schemes, scheme_id, location, "scheme_id")
        reference(sources, row["source_id"], location, "source_id")
        evidence_sources.setdefault((scheme_id, row["field"]), set()).add(row["source_id"])

    expected_status = "verified" if release else "sample"
    allowed_statuses = {"verified", "pending"} if (release and allow_pending) else {expected_status}
    for scheme_id, scheme in schemes.items():
        location = f"schemes.json {scheme_id}"
        if scheme["review_status"] not in allowed_statuses:
            errors.append(f"{location}: review_status must be {expected_status!r}")
        for rule_id in scheme.get("rule_ids", []):
            reference(rules, rule_id, location, "rule_id", scheme_id)
        for document_id in scheme.get("documents", []):
            reference(documents, document_id, location, "document_id", scheme_id)
        source_ids = scheme.get("source_ids", [])
        for source_id in source_ids:
            reference(sources, source_id, location, "source_id")
        if "IN-ALL" in scheme.get("jurisdictions", []) and scheme["review_status"] != "pending":
            if not evidence_sources.get((scheme_id, "jurisdictions"), set()).intersection(source_ids):
                errors.append(f"{location}: IN-ALL requires jurisdictions evidence from a listed source")

    for question_id, question in questions.items():
        location = f"questions/question-bank.json {question_id}"
        option_ids = set()
        for option in question["options"]:
            option_id = option["id"]
            if option_id in option_ids:
                errors.append(f"{location}: duplicate option id {option_id!r}")
            option_ids.add(option_id)

    for rule_id, rule in rules.items():
        location = f"eligibility/rules.json {rule_id}"
        scheme_id = rule["scheme_id"]
        reference(schemes, scheme_id, location, "scheme_id")
        for evidence_id in rule["evidence_ids"]:
            reference(evidence, evidence_id, location, "evidence_id", scheme_id)

        expressions = [rule["expression"]]
        while expressions:
            expression = expressions.pop()
            if expression["op"] in {"all", "any", "none"}:
                expressions.extend(reversed(expression["children"]))
                continue
            question_id = expression["question_id"]
            if question_id is not None:
                question = reference(questions, question_id, location, "question_id")
                if question is not None and question["field"] != expression["field"]:
                    errors.append(f"{location}: field does not match question {question_id!r}")

    for document_id, document in documents.items():
        location = f"documents/checklists.json {document_id}"
        scheme_id = document["scheme_id"]
        reference(schemes, scheme_id, location, "scheme_id")
        for evidence_id in document["evidence_ids"]:
            reference(evidence, evidence_id, location, "evidence_id", scheme_id)
        if document["trigger_rule_id"] is not None:
            reference(rules, document["trigger_rule_id"], location, "trigger_rule_id", scheme_id)

    for entry_id, row in retrieval.items():
        reference(schemes, row["scheme_id"], f"multilingual/retrieval.jsonl {entry_id}", "scheme_id")

    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=DEFAULT_RUNTIME)
    parser.add_argument("--release", action="store_true", help="require verified release records")
    parser.add_argument("--allow-pending", action="store_true", help="allow pending review_status in release validation")
    args = parser.parse_args()
    errors = validate_runtime(args.root, release=args.release, allow_pending=args.allow_pending)
    if errors:
        parser.exit(1, "\n".join(errors) + "\n")
    print(f"LAABH v1 contract passed for {args.root}")


if __name__ == "__main__":
    main()
