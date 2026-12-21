# Stage 4 checkpoint: tutor request recovery

This checkpoint builds on `rashad2` at `062d79d29f630626a1830fd593a2c18cb691a8da`.
It does not change desktop transport, UI, shared math algorithms, or the default
stateless API. No migration is needed for the recovery route.

## Reconcile a client timeout or interrupted process

Use `POST /api/v1/tutor/status` on the same explicitly enabled, loopback-only
local tutor service. Send the original tutor JSON, including request ID, actor,
notebook, session, attempt, canvas revision, block/group revision, and snapshot
token. Like receipt replay, status compares normalized fields excluding
`created_at`. Status cannot act on a receipt using its ID alone. It checks the
configured actor and the subject/notebook/session/attempt relationships before
looking up a receipt. A valid owned but now inactive session can be inspected;
it still cannot submit or replay through the mutation route.

| State | Meaning |
| --- | --- |
| `NOT_RECORDED` | No matching receipt was found at the time of the read. This does not authorize a replacement ID, or prove that an in-flight request cannot arrive later. |
| `COMPLETED` | A durable success exists. The original result and timestamp are returned; no tutor/provider work runs. An older completed result still belongs to its original revision. |
| `REJECTED` | Work was provably rejected before orchestration: provider not configured or the group revision was already stale. |
| `UNRESOLVED` | The record is pending (running or interrupted), or an attempted operation is known to have failed without proof that no effects occurred. Provider timeouts are in this category. |

The status check never creates, retries, cancels or manually completes a receipt.
No automatic recovery mutation is supported. Keep the original request ID and
context. Changed payload returns 409; foreign or missing context returns the
same 403. Unknown stored failure codes are not sent to clients. Typed failures
are separate from mathematical UNKNOWN. If saving a completed receipt reports
an error, consult status: the database might have committed success anyway. An
unresolved receipt is not evidence that a provider did not run or that a
partially committed reasoning step can be rolled back.

## Snapshots and scope

New snapshots bind the accepted canvas descriptor, block ID and group revision.
Publications cannot rewind the canvas revision within the same session and
attempt. Old canvas-only tokens need a fresh publication for new tutoring;
old results are still readable and replayable against their original request.
These snapshots do not prove the desktop has no unpublished edits. A client
must still suppress responses for a changed local context.

No new table or schema migration. Keep the default stateless factory and
existing local composition boundaries. This remains a trusted local workflow,
not remote auth or an exactly-once execution guarantee.
## Executed verification

Verified on the Windows checkout, Python 3.12, in a disposable test environment.
Run from a clean worktree with local tutor/test requirements plus Alembic,
requests, Pillow, Matplotlib, and PyQt6 for the selected regressions:

```text
python scripts/run_stage4_offline.py -q --confcutdir=tests/api tests/api
python scripts/run_stage4_offline.py -q --confcutdir=tests/reasoning tests/reasoning tests/contracts
python scripts/run_stage4_offline.py -q tests/integration/test_persistence_foundation.py tests/integration/test_persistence_compatibility.py tests/integration/test_a1_tutor_characterization.py tests/integration/test_canonical_service_boundaries.py tests/integration/test_provider_boundaries.py tests/integration/test_tutor_response_context.py tests/integration/test_desktop_service_workers.py::test_tutor_worker_snapshots_request_and_suppresses_cancelled_result
```

Observed: 70 API passes; 70 math/contract passes and 2 existing strict expected
failures; 44 selected integration/context/worker passes. The test runner clears
the inherited environment except OS essentials, disables dotenv, provisions a
temporary work data root, and blocks Python socket connects except the Windows
event loop's internal stdlib socket pair. This is not an OS firewall. Tests
exercise actual synthetic SQLite and in-process ASGI; provider timeouts and
receipt interruptions are injected. The worker cancellation test uses
offscreen Qt. No live provider, full GUI run, public HTTP service, deployment,
or Kotlin work was performed. Desktop transport, owned resources and durable
media are still open.
