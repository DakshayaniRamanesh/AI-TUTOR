# Native client bindings, document scope and graph layout recovery

Implementation checkpoint only: **no tests, application launches, migrations or paid
calls were run during authoring**. Verify this companion change before accepting
KestrelOS K5/K6. The existing default stateless composition and desktop design are
unchanged. No real user database was opened by this work.

## Added trusted-local workspace routes

`POST /api/v1/client-notebooks/bind` accepts strict JSON:

```json
{"request_id":"stable-original-id","client_instance_id":"canonical-installation-uuid","client_notebook_id":"canonical-local-notebook-uuid","title":"Notebook title","subject_id":null}
```

It uses only the configured existing actor; a client cannot supply `user_id` or a
server primary key. Subject binding must be owned/non-archived. It creates one
server notebook, ACTIVE learning session and IN_PROGRESS initial attempt in one
SQL transaction, with an existing WorkspaceRequest mutation receipt. Notebook IDs
are partitioned by actor, installation and local notebook; session/attempt IDs are
server-generated. No new table, user seeding or migration is introduced.

The response contains `user_id`, `notebook_id`, `session_id`, `attempt_id`,
`subject_id`. Repeating the exact original request returns the same identities.
Changing its payload conflicts. Another binding request for an already bound
installation/notebook conflicts instead of spawning a replacement attempt. Keep
the original client binding file across restart and lost replies. Existing eligible
tutor continuation remains the route for recovering an abandoned attempt.

`GET /api/v1/workspace/identity` returns the configured authorized `actor_id`.
This is not authentication. Subject graph layout PUT optionally accepts
`X-Kestrel-Actor`; a mismatch returns 403 before writing. It is an optimistic
context check so persisted native intents cannot silently cross a changed local
actor. Existing desktop clients without this header keep their prior behavior.

## Document-aware tutor requests

ContextRequest adds optional `material_id`. Active tutor/publication requests check
that it belongs to the already owned notebook subject. ContextBuilder forwards it
to the canonical subject search filter. No extra keyword is passed when absent,
preserving existing injected adapters. Native clients check returned citations.

Receipt normalization drops the new field when null, preserving historical request
fingerprints and snapshot publication hashes. Non-null filters are included in
the original receipt fingerprint. Original status/abandonment recovery remains
available when a formerly referenced material was subsequently removed; it still
requires the owned notebook/session/attempt and exact original receipt descriptor.

Check Step/Auto Check with recognition ambiguities or explicit low confidence
returns UNKNOWN before mathematical validation/reasoning writes. It does not
promote an uncertain transcription into VALID merely because the text parses.
Human-confirmed text uses the normal canonical validation path. Ask/Explain still
must not derive a mathematical verdict from citations.

## Explicit graph types

NodeType now includes TECHNIQUE, FORMULA and THEOREM, matching the desktop's existing
filter categories. This exposes explicitly stored classifications; it does not
classify CONCEPT rows, generate nodes or run a provider. Existing semantic-evidence
requirements also apply to these types. Android and this backend must be validated
together for the extended enum contract.

## Verification handoff

New test source: `tests/api/test_native_client_binding.py` (authored, not run).
Use the offline harness on disposable SQLite and run existing subjects/resources,
graph, history, tutor receipt/abandonment/continuation and reasoning regressions.
Test binding concurrency/lost reply/restart/foreign subject/actor spoofing and
request conflicts. Verify legacy null-material fingerprints against historical
fixtures, scoped document retrieval, removed-material recovery, uncertain OCR
UNKNOWN with no reasoning row, explicit graph types and layout actor mismatches.

For Android integration, run one workspace server on loopback 8766 and one tutor
server on loopback 8765, against the same explicitly configured disposable migrated
database and existing actor. Use existing local factory/environment instructions:

```text
python -m uvicorn backend.api.local_workspace:create_local_workspace_app --factory --host 127.0.0.1 --port 8766 --no-proxy-headers
python -m uvicorn backend.api.local_tutor:create_local_tutor_app --factory --host 127.0.0.1 --port 8765 --no-proxy-headers
```

Do not launch these against real data or assume they migrate/seed a database. No
remote authentication, LAN deployment, provider fallback or default release policy
change is included. Rollback preserves all native binding/request receipts; do
not delete records or reseed attempts to hide a recovery conflict.
