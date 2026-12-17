# Local search API

Next.js at `http://127.0.0.1:3000` proxies the three paths below to
FastAPI at `http://127.0.0.1:8000` by default. Set `LAABH_BACKEND_URL` in
frontend settings to point the proxy at another backend. The guided page uses
these same-origin paths. For direct browser calls across ports, use
`credentials: "include"` so follow-ups send the Param 2 search cookie.

| Method and path | Response |
| --- | --- |
| `GET /api/health` | Liveness, configured modes, and catalogue and search readiness. |
| `POST /api/search` | Guided search action and candidate snapshot for the supplied revision. |
| `GET /api/schemes/{id}` | Catalogue record, document checklist, and evidence for a returned result ID. |

## Sample request and response

Send the following JSON to `POST /api/search` with `Content-Type: application/json`.

```json
{"query":"Mujhe college ki fees bharne mein dikkat ho rahi hai","locale":"hi-Latn","answers":{},"skipped_fields":[],"revision":1,"show_results":false}
```

The local sample index returned HTTP 200.

```json
{
  "data_mode": "sample",
  "search_mode": "local",
  "revision": 1,
  "action": "clarify",
  "question": {
    "question_id": "expense_type",
    "field": "expense_type",
    "label": "Aapko kis kharch ke liye sahayata chahiye?",
    "why": "Kuch yojanaen tuition ya exam fees mein madad karti hain, aur kuch hostel ya rehne ke kharch mein.",
    "options": [
      {
        "id": "tuition",
        "label": "Tuition aur exam fees"
      },
      {
        "id": "living",
        "label": "Hostel aur rehne ka kharch"
      },
      {
        "id": "both",
        "label": "Tuition aur hostel dono"
      },
      {
        "id": "unsure",
        "label": "Pata nahi"
      },
      {
        "id": "view_results",
        "label": "Abhi results dekhein"
      }
    ],
    "suggested_option_id": null
  },
  "candidate_count": 6,
  "results": [],
  "warnings": [
    "sample_data"
  ]
}
```

1. Copy the returned question's `field` and chosen option's `id` into
   `answers`. Send the same query with `answers: {"expense_type":"tuition"}`
   and `revision: 2`. With `locale: "hi"`, the response asks for `state`
   in Hindi and reports five candidates. Option IDs stay the same across locales.
2. Choose `Gujarat` from the returned options and send both answers with
   `revision: 3` and `show_results: true`. The recorded sample narrowed
   to three results. Use each result's `id` to fetch
   scheme details. Documents carry applicability and evidence IDs.
3. A new query of `xqzvptnmk` with empty answers and skips returns
   `no_match` and zero candidates in the local sample.

Use the `unsure` control to add the question's field to `skipped_fields`.
Use the `view_results` control to set `show_results` to `true`.
Send the current full snapshot on every request. The API echoes the client
revision so the frontend can discard stale responses. Unknown request
properties and answer fields are ignored. Recognized choice answers use
option IDs.

To reopen a confirmed or skipped question, include its field as
`edit_field`. The returned question includes `current_value` so the
interface can mark the selection. To save a choice, send the updated
snapshot without `edit_field`. The server returns localized
`confirmed_answers` (option IDs and labels) and `skipped_fields` after
removing answers and skips whose prerequisites no longer apply. Use those
values in the next snapshot.

For typed input, send the current snapshot with
`"typed_reply": {"question_id": "expense_type", "text": "only fees"}`.
The server interprets the reply against that active question. An unclear
reply returns the same question and a localized `clarification`. A reply
whose question ID is no longer active returns 422.

Search actions are `clarify`, `results`, `no_match`, `manual_review`
and `unavailable`. Each returns HTTP 200. Only `clarify` includes a
question. `candidate_count` includes surviving candidates even when
results are held for clarification. `manual_review` includes results
whose criteria or programme details need review. Invalid requests return
422, unknown detail IDs return 404, and detail is 503 when the catalogue
is unavailable.

## Repeat the checks

Run from the project root with the locked backend environment installed.

```sh
uv --directory backend run --locked pytest -q tests/test_search_api.py
```

The test builds an isolated local index from exactly the seven v1 fixture
data files, with no `laabh-data/` directory. It also exercises Param 2
query reuse with a fake embedder. For a local server, build and load the
sample index with these commands.

```sh
uv --directory backend run --locked python -m app.build_index --data-mode sample --search-mode local
uv --directory backend run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The server loads the configured catalogue and its compatible index at
startup. Restart it after replacing the index. A missing or incompatible
index yields `unavailable`. Sample keyword search, clarification, rule and
checklist evaluation, and detail lookup work without a provider. Live
Param 2 mode needs the official protocol and credentials, plus a
matching document embedding index. Param 2 receives only the search query
on the query path. Follow-ups with the same query in the same short-lived
session reuse its vector.
