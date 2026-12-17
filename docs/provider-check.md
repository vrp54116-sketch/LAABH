# Param 2 connection check

From `backend/`, with the backend virtual environment active, run
`python -m app.check_embedding`. The check runs independently of search
and data modes and uses only the fixed phrase “A blue square.” with the
query role. It requires a confirmed event protocol and server-side settings.
Keep the API key private when supplying the official instructions.

The current [provider specification](provider-spec.md) contains placeholders.
The adapter is gated until the event confirms:

- The HTTPS host, exact endpoint path, and HTTP method.
- The authentication header, credential format, and other required headers.
- The model identifier, content type, request fields, and query and document
  role encodings.
- Input and batch limits, rate limits, and timeout and retry rules.
- The response fields, vector ordering, dimensions, and error mapping.

The command prints `pass` and exits 0 when it receives one valid vector.
It prints `untested` and exits 1 when configuration blocks the call.
Other errors print `fail` and exit 1. The line includes elapsed milliseconds,
vector dimension (0 without a valid vector), and a category. The check
never opens the catalogue or logs the key, headers, provider body, or
vector. Each manual invocation can make at most one request, and redirects
are disabled.

| Category | Meaning |
| --- | --- |
| `none` | One valid vector was returned. |
| `missing_configuration` | The confirmed protocol or required settings are unavailable. |
| `authorization_failure` | The server returned HTTP 401 or 403. |
| `endpoint_mismatch` | The target failed HTTPS host validation or the server returned a redirect or endpoint error. |
| `rate_limit` | The server returned HTTP 429. |
| `timeout` | The HTTP transport timed out. |
| `malformed_response` | The response could not be mapped to valid vectors. |
| `connection_failure` | The HTTP transport could not complete the connection. |
| `provider_error` | The server returned another HTTP error. |
| `internal_error` | The check encountered an unexpected local error. |

The adapter exposes a valid `Retry-After` delay to backend callers. The manual
check exits immediately on failure and never retries. For any later manual
attempt after a rate limit, observe the provider's retry window.

HTTP tests use a fabricated wire format and an in-process mock transport.
The current CLI was verified to exit with `missing_configuration` without a
network request. Live verification is pending.
