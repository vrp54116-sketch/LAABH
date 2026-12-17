# LAABH v1 runtime contract

Develop against `fixtures/runtime/`. The data team supplies `runtime/` for the
final release. Every data and schema path below is relative to the runtime
directory. Both laptops use the same Draft 2020-12 schemas checked into this
repository under `fixtures/runtime/`.

| Data file | Format | Schema |
| --- | --- | --- |
| `schemes.json` | JSON array | `schema.json` |
| `eligibility/rules.json` | JSON array | `eligibility/rules.schema.json` |
| `questions/question-bank.json` | JSON array | `questions/question-bank.schema.json` |
| `documents/checklists.json` | JSON array | `documents/checklists.schema.json` |
| `sources/registry.csv` | CSV with a header | `sources/registry.schema.json` per row |
| `sources/evidence.jsonl` | One JSON object per line | `sources/evidence.schema.json` per row |
| `multilingual/retrieval.jsonl` | One JSON object per line | `multilingual/retrieval.schema.json` per row |

All files use UTF-8. Additional fields are allowed. Use plain text for
descriptions and labels, and string IDs throughout. Plural ID fields contain
arrays of strings. Use `null` for unknown nullable scalar facts and ISO calendar
dates (`YYYY-MM-DD`) for known dates. Use numbers for known rupee amounts. Empty
lists never establish eligibility.

## Schemes

Sort `schemes.json` in ascending lexicographic order by immutable `scheme_id`.
Once assigned, preserve an ID across revisions. Every scheme requires
`scheme_id`, `official_name`, `owner`, `level`, `summary`,
`eligibility_text`, `apply_url`, `checked_at`, `review_status`, and `issues`.
`level` is `central`, `state`, `ut`, or `district`. Known application links
use absolute HTTP(S) URLs.

`aliases`, `jurisdictions`, `categories`, `needs`, `rule_ids`, `documents`,
`apply_steps`, `source_ids`, and `issues` are string arrays. Use official
jurisdiction names. `IN-ALL` is reserved for evidenced nationwide coverage.
Supply a `jurisdictions` evidence row for the scheme from one of its listed
sources. Confirm the cited fact actually establishes nationwide coverage
during review.

`benefits` is an array of objects with `label`, `amount_inr`, `period`, and
`conditions`. `window` is an object with `cycle`, `status`, `start`, and
`end`. Its status is `open`, `closed`, `upcoming`, `rolling`, or `unknown`.

Fixtures use `review_status: "sample"` and `TEST-` primary record IDs.
Releases use `review_status: "verified"` and primary record IDs outside the
`TEST-` namespace. Option IDs and alternative group IDs are scoped to their
question or to their scheme and checklist path.

## Rules, questions, and checklists

- Each rule has `rule_id`, `scheme_id`, `expression`, and `evidence_ids`.
  A group has `op` (`all`, `any`, or `none`) and at least one child
  expression in `children`. A leaf has `field`, `op`, `value`, `unit`,
  `period`, and `question_id`. Leaf operators are `eq`, `in`, `lt`,
  `lte`, `gt`, and `gte`. The value is a JSON scalar, or a nonempty
  array of scalars for `in`. Use `null` for `unit`, `period`, or
  `question_id` when unavailable or inapplicable. A linked question must
  use the leaf's `field`. Unsupported rules require manual review.
  Record the source text in `eligibility_text` and flag manual review
  in `issues`. An unresolved fact must never be taken as proof of eligibility.
- Each question has `question_id`, `field`, `labels`, `options`, and `why`.
  `labels` and `why` are language maps with string values for `en`, `hi`,
  and `hi-Latn`. Each option has an `id` and a `labels` language map.
  Option IDs are unique within a question.
- Each checklist entry has `document_id`, `scheme_id`, `label`, `path`,
  `requirement`, `trigger_rule_id`, `alternative_group`, and `evidence_ids`.
  `path` is `fresh` or `renewal`. Use `null` for an absent trigger or
  alternative group. Entries in the same scheme and path can share an
  `alternative_group` ID to indicate alternatives. The scheme's `documents`
  array holds `document_id` values.

## Sources and retrieval

- `sources/registry.csv` requires `source_id` and `final_url`. The final URL
  is an absolute HTTP(S) URL.
- Evidence rows require `evidence_id`, `scheme_id`, `source_id`, `field`,
  `locator`, and `fact`. Use `field` for the fact being supported,
  `locator` for the location in the source, and `fact` for the plain-text
  fact supported there.
- Retrieval rows require `entry_id`, `scheme_id`, `language`, and `text`.

Each file's primary ID must be unique. All references must resolve.
Scheme rule and document links, checklist trigger rules, and rule and checklist
evidence links must point to records for the same scheme.

## Validation

From the project root, validate the fixture data and run the backend tests.

```sh
uv --directory backend run --locked python -m app.runtime_contract
uv --directory backend run --locked pytest
```

When the data team prepares the final release, validate the supplied directory
against the same bundled schemas using its absolute path.

```sh
uv --directory backend run --locked python -m app.runtime_contract --release /absolute/path/to/runtime
```

Validation checks structure, calendar dates, ID namespaces, ordering, and
references. Verification of source facts, official jurisdiction names, and the
immutability of previously published IDs is part of data review.
