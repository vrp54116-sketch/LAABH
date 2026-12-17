# LAABH Sample Runtime Contract & Assumptions

This document supplements [CONTRACT.md](../CONTRACT.md) with notes specific to the synthetic development fixtures in `fixtures/runtime/` and the replaceable catalogue loader in `backend/app/catalogue/`.

## 1. Runtime Directory Roots

- **Sample mode (`sample`)**: `<project_root>/fixtures/runtime/`
- **Real mode (`real`)**: `<project_root>/laabh-data/runtime/`

Mode resolution never mixes sources and never falls back from `real` to `sample`.

## 2. Approved Runtime Files (`CONTRACT.md` v1)

All seven structured runtime files defined in `CONTRACT.md` are required under the active runtime root:

| # | Relative Path | Format | Schema |
| --- | --- | --- | --- |
| 1 | `schemes.json` | JSON array | `fixtures/runtime/schema.json` (`LAABH v1 schemes`) |
| 2 | `eligibility/rules.json` | JSON array | `fixtures/runtime/eligibility/rules.schema.json` (`LAABH v1 rules`) |
| 3 | `questions/question-bank.json` | JSON array | `fixtures/runtime/questions/question-bank.schema.json` (`LAABH v1 questions`) |
| 4 | `documents/checklists.json` | JSON array | `fixtures/runtime/documents/checklists.schema.json` (`LAABH v1 document checklist`) |
| 5 | `sources/registry.csv` | CSV (UTF-8, explicit header) | `fixtures/runtime/sources/registry.schema.json` per row (`source_id`, `final_url`) |
| 6 | `sources/evidence.jsonl` | JSONL (1 JSON object/line) | `fixtures/runtime/sources/evidence.schema.json` (`LAABH v1 evidence row`) |
| 7 | `multilingual/retrieval.jsonl` | JSONL (1 JSON object/line) | `fixtures/runtime/multilingual/retrieval.schema.json` (`LAABH v1 retrieval row`) |

`fixtures/runtime/utf8.txt` remains in `fixtures/runtime/` as the Step 01 UTF-8 smoke fixture (bringing the total fixture data/text files under `fixtures/runtime/` to eight alongside the schemas and README).

## 3. ID, Safety, and Sample-Isolation Rules

- **Sample records**: Use `TEST-` prefixed primary IDs (`TEST-001`..`TEST-012`, `TEST-RULE-*`, `TEST-DOC-*`, `TEST-Q-*`, `TEST-SRC-*`, `TEST-EVID-*`, `TEST-RET-*`), clearly fictional programme names with `[SAMPLE]`, `review_status: "sample"`, and non-working RFC 6761 `.invalid` URLs (`https://sample-portal.laabh.invalid/...`) or `null`.
- **Real mode isolation**: `real` mode rejects any record ID beginning with `TEST-` (case-insensitive) and rejects `review_status == "sample"`.
- **Unsafe paths**: Relative paths or symlinks escaping the resolved runtime root, `..` traversal segments, and null bytes are rejected.
- **Uniqueness & ordering**: `schemes.json` must be sorted in ascending lexicographic order by `scheme_id`. Duplicate `scheme_id`, `rule_id`, `document_id`, `question_id`, option `id` (within a question), `source_id`, `evidence_id`, and `entry_id` are rejected.
- **Referential integrity**: All cross-file references (`rule_ids`, `documents`, `source_ids`, `scheme_id`, `question_id` + matching `field`, `trigger_rule_id`, `evidence_ids`, `source_id`, and `IN-ALL` jurisdiction evidence) are validated; dangling or cross-scheme references are rejected.
- **Non-empty requirement**: In both modes, all seven approved v1 files must exist and contain at least one valid record.

## 4. Multilingual & Script Coverage

- `questions/question-bank.json` provides `en`, `hi` (Devanagari script), and `hi-Latn` (Latin script) in `labels`, `options[].labels`, and `why`.
- `multilingual/retrieval.jsonl` provides searchable rows in both Latin (`en`, `hi-Latn`) and Devanagari (`hi`) scripts.
- Development queries are stored separately in `docs/dev-queries.json` so they are never mixed into searchable runtime files.

## 5. Deterministic Fingerprint & Exclusions

The catalogue fingerprint is a SHA-256 hex digest computed deterministically from **only** the seven approved v1 runtime files in canonical sorted path order:

- Relative POSIX path
- SHA-256 hex digest of the file's raw bytes (read-only)
- Parsed record count

All other files and directories—including `test_answers*`, reports, `.zip` archives, `*.schema.json`, `README.md`, `utf8.txt`, and unrelated directories—are excluded from loading and fingerprint calculation. Original input files are opened strictly read-only.
