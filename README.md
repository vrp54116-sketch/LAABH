# LAABH

LAABH is a multilingual guided search tool for Indian government benefits.
The pre-transfer app runs in sample mode with local keyword retrieval. See the
[developer handoff](APP_READY.md) for startup and checks, the [v1 runtime
contract](CONTRACT.md) for file formats, and the [evaluation draft](EVALUATION.md)
for measurement status.

## BharatGen Param 2 embedding call sites

The current sample/local app makes zero provider calls. The live adapter is
gated pending the official event protocol. The calls below describe the
implemented backend paths and the data they would send once enabled.

| Path | When it would call Param 2 | Text sent |
| --- | --- | --- |
| Provider diagnostic, `python -m app.check_embedding` | Once per manual invocation, independent of app mode and catalogue | The fixed phrase “A blue square.” with the query role |
| Scheme indexing, `python -m app.build_index` | During an explicit Param 2 build, in batches of uncached passages. A local build or estimate-only run sends nothing. | Approved passages from scheme names, aliases, summaries, benefit descriptions and multilingual retrieval rows, with the document role. The extractor strips matching email and phone patterns. Evaluation labels, user answers, checklists, evidence rows and URL fields are outside the index inputs. |
| Search, `POST /api/search` | In Param 2 search mode with a compatible index and embedder, on a query-vector cache miss. The short-lived in-memory session cache can reuse a vector across guided steps. | The trimmed original search phrase with the query role. Confirmed answers, typed clarification replies, locale and selected IDs are processed in the app. The browser flags common identifiers before submission. |
| Offline evaluation, `python -m app.evaluation predict` | In the selected Param 2 run, through the same search endpoint with an independent session per case | Each evaluation query's text with the query role. Profiles stay in the app. The separate scoring command reads answer labels after predictions and makes zero provider calls. |
| Per-scheme eligibility and document readiness | Evaluated locally by deterministic rules | No provider payload |

The live diagnostic currently reports `untested` with category
`missing_configuration` and exits 1. A valid provider vector is required
for `pass` and exit 0. Service liveness and catalogue/index readiness are
reported by separate endpoints. [Provider diagnostic details](docs/provider-check.md)

Provider settings belong in the ignored backend environment file or the
backend process environment. The example file leaves provider settings blank.
The key is held in a server-side `SecretStr`. The browser uses same-origin
app APIs and receives no provider credentials. The adapter checks the
protocol's HTTPS host, disables redirects and reports safe error categories.
The authentication header and payload encoding await the event specification.
[Provider specification](docs/provider-spec.md)
