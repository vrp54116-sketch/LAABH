# LAABH evaluation draft

## Verified data measurements — pending transfer

Fill these fields after the authorized transfer and catalogue validation.
Use the same reviewed query set and catalogue snapshot for both modes. Save
predictions before opening the answer labels. Record unavailable modes and
errors separately from successful no-match responses.
[Evaluation protocol and metric definitions](docs/evaluation.md)

| Run detail | Actual value |
| --- | --- |
| Run date and app revision | Pending |
| Verified catalogue release, fingerprint and scheme count | Pending |
| Reviewed query set version and reviewer | Pending |
| Case count, language and test-group breakdown | Pending |
| Index manifests, Param 2 model identifier and environment | Pending |
| Prediction and scoring artifact references | Pending |

| Measurement | Local keyword | Param 2 |
| --- | --- | --- |
| Attempted and reviewed cases | Pending | Pending |
| Missing predictions, failures, exclusions and reasons | Pending | Pending |
| Top-three hits / reviewed cases with acceptable IDs | Pending | Pending |
| Correct clarifications / expected clarifications | Pending | Pending |
| Correct no-match / expected no-match | Pending | Pending |
| Known-ineligible case–scheme pairs / recommended pairs | Pending | Pending |
| Cases with known-ineligible recommendations / reviewed cases | Pending | Pending |
| Request latency and measurement method | Pending | Pending |
| Per-language counts, denominators and observed failures | Pending | Pending |

Add reviewed case IDs and evidence references for observed errors. Record
any out-of-scope or unmeasured groups. If document readiness is assessed,
record the separate method and results here. **Readiness measurements:** Pending.

## Development only — fictional sample smoke test

The local keyword run used eight reviewed fictional cases. It recorded
5/5 top-three hits, 2/2 correct clarifications, 1/1 correct no-match and
0/10 known-ineligible recommended pairs under the fixture labels.
There were zero missing predictions, errors or exclusions. Case `DEV-06`
returned `manual_review` where its label expected `results`. Its acceptable
scheme still counted in the separate top-three metric. The shortlist
flags TEST-004's recorded non-stacking issue and TEST-009's closed window
for review. Sample Param 2 was unmeasured. Verified-data coverage and
accuracy remain unmeasured.
