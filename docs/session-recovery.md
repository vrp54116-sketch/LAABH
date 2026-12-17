# Tab privacy and search recovery

Recent searches are off when a tab opens. Turn on **Remember recent searches
in this tab** to keep up to five completed search snapshots in memory. Resume
re-runs the phrase with its confirmed choices, skipped questions, and
results preference. It uses the current interface language. The history omits
typed replies, result records, document selections, and drafts.

Bookmarking is a separate opt-in action. A bookmark stores the scheme ID
and its display name. Opening it shows the scheme summary without evaluating
your current answers. Programme and source links shown in the app must use
validated official HTTPS destinations under `gov.in` or `nic.in`.

**New search** starts over and preserves the tab's recent searches and
bookmarks. **Clear history** removes recent searches. **Clear session**
cancels pending work, clears the current search and saved entries, turns
history off, and resets the anonymous search identifier. Refreshing or
closing the tab can clear everything. The app sends no history to analytics
and uses no browser storage for this feature. The backend can reuse a
query vector for up to five minutes, keyed by a random tab identifier and
a keyed digest. Profile answers travel in POST bodies for the browser flow.
Once the tab observes a new catalogue identity, it discards saved entries.

## Local recovery

Run these commands from the repository root.

| Symptom | Recovery |
| --- | --- |
| Backend stopped | Start it with `uv --directory backend run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000`. Check [API health](http://127.0.0.1:8000/api/health) and retry. |
| Real catalogue unavailable | Use the complete authorized team transfer at `laabh-data/runtime/` when supplied. Run `uv --directory backend run --locked python -m app.runtime_contract --release ../laabh-data/runtime`. Rebuild the index for that dataset and restart the backend. |
| Index missing or stale | Confirm the server modes with `uv --directory backend run --locked python -m app.check_config`. Rebuild with `uv --directory backend run --locked python -m app.build_index` and restart the backend. The build uses the configured catalogue and retrieval mode. |
| Invalid search | Edit the query or start a new search and reselect the answers. For direct API clients, check the request shape in [Search API](api.md). |
| Timeout or rate limit | Wait before retrying. If it persists, check provider availability and limits with the service operator. |
| Expired credentials | Have the service operator renew the credential privately, restart the backend, and retry. The UI keeps Param 2 selected. |
| Param 2 configuration unavailable | Check the backend configuration flags and [provider checklist](provider-check.md). The adapter blocks live calls while the official protocol and endpoint are pending. |

For a sample-only rehearsal on macOS, these commands bypass the private
settings file. Use separate terminals for the two services.

```sh
LAABH_ENV_FILE=/dev/null uv --directory backend run --locked python -m app.build_index --data-mode sample --search-mode local
LAABH_ENV_FILE=/dev/null LAABH_DATA_MODE=sample LAABH_SEARCH_MODE=local uv --directory backend run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run dev
```

Run the backend test suite with
`LAABH_ENV_FILE=/dev/null uv --directory backend run --locked pytest -q` and
the frontend regression tests with `node --test frontend/tests/*.test.ts`.
