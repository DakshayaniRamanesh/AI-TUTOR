# B2 local tutor API checkpoint

Base: rashad2 `19acb1e2fabd48658464a8e266ffd2566f131299`. This checkpoint is maintained on `rashad2`; the temporary implementation branch has been retired. Stage 4 is not complete. The desktop design remains unchanged; see the guidance and transport checkpoints below.

## Composition

The default `backend.api.v1:create_app` stays stateless. The opt-in `backend.api.local_tutor:create_local_tutor_app` requires existing KESTREL_DATA_ROOT, KESTREL_API_ACTOR_ID and SQLite database under that root. A pre-imported engine with a different path is refused. No automatic migrations, seed data, live vector client or live provider. Startup checks the API tables and tutor abandonment columns through additive migration `b3c4d5e6f7a8`. Migrations were tested only on temporary synthetic stores and copied synthetic older stores.

Developer launch example after explicit disposable fixture preparation:

```text
python -m uvicorn backend.api.local_tutor:create_local_tutor_app --factory --host 127.0.0.1 --port 8765 --workers 1 --no-proxy-headers
```

This is documentation, not TCP-server verification. Actor binding is a trusted local context, not remote authentication. Keep one worker, synthetic inputs and loopback exposure. Parser behavior is not established as a sandbox for hostile input. Tutor capability reports route exposure, not provider readiness.

## Routes and identity

- POST `/api/v1/boards/snapshots/current`: current server-accepted snapshot under owned context.
- POST `/api/v1/boards/snapshots`: publish a descriptor with unique request_id and expected_snapshot_id (null initially). Returns snapshot_id and canvas_revision. Identical publication retries return the original token; different payload or stale expected head conflicts. Replaying an older publication cannot reset the head.
- POST `/api/v1/tutor`: strict ContextRequest extension requiring actor/notebook/session/attempt, nonnegative canvas_revision and snapshot_id. Returns canonical TutorResponse plus snapshot_id. The developer factory requires snapshots; isolated tests can explicitly disable this requirement.

Subject/notebook/session/attempt relationships must match the configured actor. Missing and foreign context receive the same generic 403. Inactive sessions/attempts conflict. Descriptor board/revision/active block must agree with request identity. Semantic block/group revision are paired; new stale group submissions conflict.

Snapshots bind server-accepted actor/notebook/session/attempt, canvas_revision and canvas_context. They are not a full notebook save format. The server cannot detect unpublished client edits; client-side stale-result guards remain necessary. Completed receipt replay can return an older accepted response after a head advances. Publication and orchestration serialize within one service; no distributed transaction guarantee.

## Modes and receipts

CHECK_STEP, AUTO_CHECK and HINT use canonical services and lexical retrieval. Hints do not append reasoning steps. EXPLAIN and ASK return offline guidance by default; an explicitly injected provider is optional. SUMMARIZE/other unsupported modes return 422. Providers were tested only with deterministic doubles. When no matching evidence exists, canonical local explanation behavior is preserved; injection does not imply every request calls a provider.

The API reserves (actor_id, request_id) durably before orchestration using a normalized full-payload fingerprint excluding top-level created_at. Identical completed requests replay the stored canonical response and original timestamp across service reconstruction. Changed text, mode, selection or snapshot conflicts. Ownership/active-context checks still precede replay.

New requests reserve QUEUED then claim RUNNING before domain work (PENDING is legacy). Success stores the response; failure stores a safe terminal code. PENDING/FAILED requests never automatically execute again. A crash between domain commits and receipt completion can leave an unresolved operation with partial effects. This prevents automatic duplicate execution; it is not a single transaction covering domain writes/providers or an exactly-once billing guarantee. Read-only status and explicit abandonment are documented in [the recovery checkpoint](API_TUTOR_RECOVERY.md). No command cancels active provider work. Never silently assign a new ID after an ambiguous failure.

## Errors

Typed errors include code, detail, request_id and retryable=false, without raw exception/query diagnostics:

- Mathematical UNKNOWN: 200, retaining domain behavior.
- Invalid transport/context combination: 422.
- Origin/media/host boundary: existing 403/415/400 responses.
- Missing/foreign owned context: 403 CONTEXT_FORBIDDEN.
- Revision/snapshot/request identity conflict: 409 CONTEXT_CONFLICT.
- Unresolved operation: 409 REQUEST_PENDING.
- Missing/failed provider: 503 PROVIDER_NOT_CONFIGURED / PROVIDER_FAILED. Swallowed provider exceptions are surfaced here, not disguised as successful fallback.
- Unexpected operation error: 500 TUTOR_INTERNAL_ERROR, not a fabricated math verdict.

## Evidence and limits

Exact commands/counts/logs: workspace outputs/API_CONTINUATION/STATUS.md. Tests use ASGI clients, synthetic SQLite, injected providers, stripped credentials, disabled dotenv and a Python connection guard. Only the stdlib Windows internal socket-pair connection is permitted; other connect/connect_ex/create_connection calls are blocked. This is not an OS firewall.

Executed before publication: 57 API tests passed (545 warnings, 23.54s); eight persistence/import/migration checks passed (21 warnings, 15.04s); 96 provider/service/reasoning/contract regression tests passed with two known strict expected failures (74 warnings, 23.25s). These results are local execution evidence, not GitHub CI results. Logs remain in the local workspace; no user data or environment files are included in this commit.

No live provider, TCP serving, authenticated remote access, GUI/API cutover, physical device, real-data migration, deployment or Kotlin client was verified. Remaining Stage 4 gates include desktop transport, owned resource/search/graph/history APIs and durable media jobs. Known math limitations remain separate expected failures.

Rollback this API slice as a unit. Migration is additive; downgrade deletes API snapshots/receipts. Source reversion does not roll back domain writes. No real-data migration/downgrade is authorized here.

See [the opt-in desktop Check Step pilot](API_DESKTOP_CHECK_STEP.md) for the first transport checkpoint.

See [desktop Ask/Explain and recovery](API_DESKTOP_GUIDANCE.md) for the current transport behavior.
