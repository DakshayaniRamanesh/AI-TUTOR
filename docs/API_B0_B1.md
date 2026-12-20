# Kestrel local API milestone: B0/B1

Baseline: `a3d885c07904691a0cc9f4c4f2e873c0028eaebe` on
`codex/kestrel-step2-4-backend-foundation`. Its consolidated code is already
committed; there is no ZIP or patch application step. The legacy
`backend.local_server` reads dotenv and constructs media pipelines at import.
The new factory is independent. Desktop behavior and imports are unchanged.

## Run locally

From the repository root in a **new** virtual environment:

```text
python -m pip install -r backend/requirements-api.txt
python -m uvicorn backend.api.v1:create_app --factory --host 127.0.0.1 --port 8765 --no-proxy-headers
```

Use synthetic, trusted local input only. Do not bind to other interfaces,
forward the port, add CORS, or expose it via a proxy. The canonical SymPy
parser is not a sandbox for untrusted input. This milestone adds neither
authentication nor data stores, and both known mathematical limitations
remain. There are no providers, credentials or network probes. The OpenAPI
schema is at `/openapi.json`; interactive browser docs are disabled.

## Routes

| Route | Response |
| --- | --- |
| `GET /api/v1/health` | `{"status":"ok"}`. Process liveness only, not dependency readiness. |
| `GET /api/v1/capabilities` | `api_version: "v1"` and `reasoning_validation: "available_locally"`. Tutor, OCR, graph and media are `"not_exposed"`. Provider configuration is `"not_inspected"`, availability is `"not_checked"`. |
| `POST /api/v1/reasoning/validate` | Canonical verdict and normal domain explanation, with stable step ID and shared schema version. |

Send `Content-Type: application/json` with:

```json
{"previous_text":"2x=4","current_text":"x=2","step_id":"demo-step"}
```

Example response (200):

```json
{"schema_version":"1.0.0","step_id":"demo-step","verdict":"VALID","explanation":"Solution sets are identical."}
```

Omission uses the existing `dummy_id` default. Step IDs follow the shared
nonempty, whitespace-trimming ID rules; null and wrong types are rejected.
Empty strings are valid transport input and produce the domain's `UNKNOWN`
where appropriate. A mathematical `UNKNOWN` is still a 200. Invalid JSON,
missing fields, extra fields or field type errors return a generic 422;
unsupported media type returns 415. Disallowed origins get 403. An unexpected
failure returns a generic 500, including when the legacy validator's broad
exception catch embeds its diagnostic in an UNKNOWN result. Normal
mathematical explanations are passed through. The API does not return SymPy
objects, raw exception diagnostics, or invalid payload contents.

## Verify and roll back

In the disposable virtual environment, install `backend/requirements-api-test.txt`.
For the inherited reasoning compatibility tests, also install
`SQLAlchemy>=2,<3` and `qdrant-client` (neither is an API dependency). Then run:

```text
python -m pytest -q --confcutdir=tests/api tests/api
python -m pytest -q --confcutdir=tests/reasoning tests/reasoning tests/contracts
git diff --check a3d885c07904691a0cc9f4c4f2e873c0028eaebe HEAD
```

The API tests bypass the parent test fixture that initializes SQLite and start
the factory in a fresh process with service imports and outgoing connections
blocked. Tests in this milestone use synthetic expressions only. If removing
this slice after integrating it, revert the B0/B1 commit only. To stop using
it locally, stop the Uvicorn process and return to the baseline; there is
no database or runtime configuration to roll back.

Desktop HTTP transport, Kotlin/Compose, provider calls, and deployment are
out of scope.