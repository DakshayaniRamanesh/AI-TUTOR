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

## Continue in a new attempt without rerunning old work

For a current-version request whose outcome was classified
`OUTCOME_UNCERTAIN`, an explicit `/abandon-tutor` in the original open
notebook sends the original journal envelope to the existing abandonment
route, then to `POST /api/v1/tutor/continue`. This additive route is disabled in
the default API. It checks the same actor and exact original payload fingerprint,
holds the same host execution lock, and requires a matching quarantined receipt
and active owned learning session. It creates one empty attempt per original
attempt, inside a SQLite transaction, with a durable source reference to the
original. Example response (identities echoed from the original action):

```json
{"request_id":"original-request","notebook_id":"original-board","session_id":"original-session","attempt_id":"original-attempt","continuation_attempt_id":"new-attempt"}
```

Returning that ID neither runs tutoring nor proves the old operation stopped,
failed, completed, or had no effects. It does not mark the old attempt
complete. Original evidence and receipt data stay intact; old-attempt writes
and exact same intent in the new attempt remain blocked. Context changes during
the operation suppress the desktop result; opt-in notebook reopening selects
the persisted continuation. The same explicit command can recover a dropped
continuation reply using the original journal; ordinary status polling never
creates an attempt or clears a journal that needs continuation. No new table,
migration or shared math contract change. Without confirmed quarantine this
route returns `RECOVERY_NOT_AVAILABLE`; lock contention changes nothing.
Executable fixtures: `tests/api/test_tutor_abandonment.py`, especially
`test_guarded_interruption_retains_write_and_quarantines_attempt` and
`test_desktop_uncertain_continuation_recovers_a_lost_reply`.

### What an old PENDING receipt cannot prove

Historical pending receipts (`d5789ca`) committed before orchestration and
atomically changed to a terminal status only when the receipt finished. They
contain no durable execution marker or verified response. A step/validation
event proves only a partial write, and the absence of either says nothing
about provider calls. The current lock cannot fence still-running legacy
executables because those executables did not acquire it. Read-only status
reports `UNRESOLVED` with `LEGACY_REQUEST_UNCERTAIN`. Abandon/continue keep
the original journal and block rather than guessing. Because a legacy receipt
has no verified intent key, minting another attempt in that notebook cannot be
used to bypass the block. A conservative operator
policy would first retire and independently verify all old writers, preserve a
read-only copy of the original database and journal, and explicitly quarantine
rather than certify the original work. For future work an independently
authorized clean fixture or store is possible; this flow does not switch
targets, mutate the legacy receipt, or replay its intent. No timeout, manual
deletion of evidence, or missing receipt is authority to clear the block.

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

## Explicit abandonment

In the opt-in desktop, enter `/abandon-tutor` in the existing Ask bar. It sends
the exact journaled request to `POST /api/v1/tutor/abandon`; no new tutor
request is sent. The same ownership and full original-payload checks as status
apply. The following rules require one current-version local server, on one
host, using one SQLite path. Stop older server processes first. Bootstrap only
against a disposable database migrated to `b3c4d5e6f7a8`; the API never
migrates a store automatically.

- If no receipt exists, SQLite writes a permanent before-execution tombstone.
  If work was reserved but never claimed, it is also abandoned before work.
  A late delivery of the original request cannot run.
- If the execution lock is busy or unavailable, nothing is abandoned. No
  timeout or age proves execution has stopped. Read-only status still works.
- If new-version work was claimed but the handler is no longer holding the
  host lock, abandonment records **outcome uncertain**. The server retains
  the original receipt, any error code, and existing domain writes. The
  affected attempt cannot accept more tutor writes. Exact repeated intent is
  blocked across new IDs and snapshot tokens, including another attempt in the
  same notebook. The explicit continuation route can create a new owned attempt
  for genuinely different work. This does not prove that a provider stopped or did not bill.
- A legacy `PENDING` record predates that execution lock and cannot be safely
  abandoned through this flow. It remains blocked. The client retains the
  journal when abandonment cannot be verified.
- Completed results and original timestamps remain intact. Closing/cancelling
  a desktop worker or discarding its UI result does not undo execution.
  After the server confirms abandonment (or existing completion), the desktop
  clears only its pending marker. Retrying acknowledgment is harmless.

Checkpoint verification in the disposable Windows Python 3.12 environment:

```text
python scripts/run_stage4_offline.py -q --confcutdir=tests/api tests/api
python scripts/run_stage4_offline.py -q tests/integration/test_persistence_foundation.py tests/integration/test_persistence_compatibility.py
```

Observed before the guidance change: 87 API tests and eight persistence tests
passed. Setup uses synthetic SQLite, injected interruption/provider doubles,
a real two-process local journal lock check, and no external provider contact.
