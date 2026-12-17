# Offline evaluation

The runner submits each query once per selected mode to the in-process
`POST /api/search` route. It uses the indexed keyword baseline and the
production Param 2 path. Both receive the same prompt, locale and confirmed
profile choices. The keyword run and scoring work without network access.
Param 2 prediction uses the official embedding service when configured with a
compatible index.

## Reproduce the fictional exercise

From the repository root, with the locked backend environment installed:

```sh
mkdir -p generated/evaluation
evaluation_run=$(mktemp -d generated/evaluation/run.XXXXXX)
uv --directory backend run --locked --offline python -m app.build_index --data-mode sample --search-mode local
uv --directory backend run --locked --offline python -m app.evaluation predict \
  --queries ../fixtures/evaluation/queries.jsonl \
  --output "../$evaluation_run/predictions.json"
uv --directory backend run --locked --offline python -m app.evaluation score \
  --queries ../fixtures/evaluation/queries.jsonl \
  --predictions "../$evaluation_run/predictions.json" \
  --answers ../fixtures/evaluation/answers.jsonl
uv --directory backend run --locked --offline pytest tests/test_evaluation.py -q
```

Choose a new output filename on subsequent runs. If using an existing
virtual environment directly, run the Python commands from `backend/`
and replace `uv --directory backend run --locked --offline python` with
`.venv/bin/python`. For pytest use `.venv/bin/python -m pytest`.

`predict` defaults to both modes. Pass `--mode local` for a strictly offline
prediction run. A mode that cannot start, or was skipped, is reported as
`unmeasured` with a reason. An attempted search that fails has a null action
and a failure code. `no_match` is a successful search outcome.

## Input and output contract

- Query rows require `case_id`, `language`, `query`, `profile` and
  `test_group`. Use an empty object for an empty profile. Scalar confirmed
  choices in `profile` use the application's field and option IDs, such as
  `state: "Gujarat"` and `annual_family_income: "300000"`. The app uses
  supported income brackets. The above-boundary fixture describes INR 300001
  in the query and uses the next bracket in the confirmed profile.
  `held_document_ids` is accepted as context. The search endpoint does not
  evaluate it, so the missing-document case checks that missing proof does
  not preclude a recommendation. Document readiness is outside the scoring
  metrics. Locale codes `en`, `hi` and `hi-Latn` are passed through.
  Other codes use English UI copy while retaining the original language in
  the report.
- Answer rows require `case_id`, `acceptable_ids`, `forbidden_ids`,
  `expected_action`, `acceptable_fields`, `evidence_ids`, `rationale`
  and `review_status`. Use arrays for ID and field lists. Several IDs or
  fields may be correct. Evidence IDs and rationale document the label.
  Only `review_status: "reviewed"` enters the metrics.
- The shared action names are `clarify`, `results`, `no_match` and
  `manual_review`. Each prediction stores `case_id`, `scheme_ids` in
  first-seen response order without duplicates, `action`,
  `next_question_field`, `elapsed_ms`, `mode` and `failure`. IDs are the
  schemes returned to the user. A clarification has no returned schemes.
  Elapsed time measures the request, including retrieval, and excludes
  app startup and index loading.
- `QueryAdapter.read_queries()` is the replaceable input interface. The CLI
  uses the UTF-8 JSONL adapter. Duplicate IDs are errors within each input
  file and each mode's predictions.

## Scoring rules

| Metric | Numerator | Denominator |
| --- | --- | --- |
| Top-three hit rate | Cases with any acceptable ID in their first three distinct recommendations | Reviewed cases with at least one acceptable ID |
| Clarification accuracy | Cases returning `clarify` with an acceptable next field | Reviewed cases expecting `clarify` |
| No-match accuracy | Cases returning `no_match` | Reviewed cases expecting `no_match` |
| Known-ineligible recommendations | Distinct case and recommended ID pairs listed in `forbidden_ids` | All distinct case and recommended ID pairs from reviewed cases |
| Cases with a known-ineligible recommendation | Reviewed cases with at least one forbidden recommendation | All reviewed cases |

Missing or failed predictions earn no hit and stay in applicable accuracy
denominators. The report shows missing predictions, errors, missing labels,
unreviewed counts by status, and orphan rows. It repeats metrics and
denominators per language in each measured mode. A zero denominator produces
`unavailable`. Known-ineligible counts only cover recorded forbidden IDs.

## Handoff

Keep `evaluation/queries.jsonl` and `evaluation/answers.jsonl` at the project
root outside `laabh-data/runtime/`, or use the equivalent separate paths
in the team transfer. The runtime loader and index builder read only approved
catalogue inputs. The area `evaluation/` and generated outputs are
Git-ignored. Only fictional input examples are stored under
`fixtures/evaluation/`.

After the handoff is authorized, build the real keyword index with
`app.build_index --data-mode real --search-mode local`. To measure Param 2,
configure the official protocol and credentials, then build the compatible
real Param 2 index per the [provider instructions](provider-check.md). Repeat
`predict` with `--data-mode real --queries ../evaluation/queries.jsonl`
and a new output file. Preserve that prediction artifact and the same query
file, then run `score` using the saved predictions and
`--answers ../evaluation/answers.jsonl`. Use the same data mode and query
set for both backends.

The fictional exercise is a development smoke test. Competition results require the reviewed handoff set.
