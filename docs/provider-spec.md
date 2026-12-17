# BharatGen Param 2 Embedding Provider Specification

> [!NOTE]
> Placeholders only. Never write an actual API key, secret token, or private credential in this document. All undocumented settings are marked `unknown` until official event instructions are provided. Local backend startup (`LAABH_DATA_MODE=sample`, `LAABH_SEARCH_MODE=local`) does **not** require these instructions.

## Configuration placeholders

- `BHARATGEN_API_KEY`: `<BHARATGEN_API_KEY>` (status: `unknown` — stored privately in `backend/.env` only)
- `BHARATGEN_EMBEDDING_URL`: `<BHARATGEN_EMBEDDING_URL>` (status: `unknown`)
- `BHARATGEN_MODEL_ID`: `<BHARATGEN_MODEL_ID>` (status: `unknown`)

## Official service host

- Status: `unknown`
- Host placeholder: `<OFFICIAL_SERVICE_HOST>` (for example, `https://<OFFICIAL_SERVICE_HOST>`)
- TLS / base path requirements: `unknown`

## Endpoint

- Status: `unknown`
- Path placeholder: `<EMBEDDING_ENDPOINT_PATH>`
- Full target URL placeholder (`BHARATGEN_EMBEDDING_URL`): `<OFFICIAL_SERVICE_HOST><EMBEDDING_ENDPOINT_PATH>`

## Method

- Status: `unknown`
- HTTP method placeholder: `<HTTP_METHOD>`

## Authorization format

- Status: `unknown`
- Header name placeholder: `<AUTH_HEADER_NAME>`
- Scheme / prefix placeholder: `<AUTH_SCHEME_OR_PREFIX>`
- Value placeholder: `<AUTH_HEADER_NAME>: <AUTH_SCHEME_OR_PREFIX> <BHARATGEN_API_KEY>`
- Additional required headers (if any): `unknown`

## Request and response examples

### Request example

- Status: `unknown`
- Content-Type: `unknown`
- Body schema / fields (`model`, `input`, encoding, options): `unknown`

```json
{
  "model": "<BHARATGEN_MODEL_ID>",
  "input": "<PLACEHOLDER_TEXT_OR_ITEMS>"
}
```

### Response example

- Status: `unknown`
- Status codes and error payload schema: `unknown`
- Embedding vector shape / dtype / usage fields: `unknown`

```json
{
  "data": "<UNKNOWN_EMBEDDING_RESPONSE_SCHEMA>"
}
```

## Role handling

- Status: `unknown`
- Input role / task-type / instruction-prefix handling (e.g., query vs document embedding roles): `unknown`
- Browser/client boundary: browser calls the LAABH backend only; credentials and provider calls stay server-side.

## Limits

- Status: `unknown`
- Requests per minute / day: `unknown`
- Max batch size per request: `unknown`
- Max tokens / characters per input: `unknown`
- Timeout / retry policy: `unknown`
- Expected embedding dimensions: `unknown`
