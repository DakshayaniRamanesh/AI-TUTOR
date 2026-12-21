# Stage 4: durable owned media (local checkpoint)

## Inventory at df22414

| Workflow | Desktop and legacy transport | State, outputs, and limits |
| --- | --- | --- |
| Text, canvas selections and PDF-based lesson generation | MainWindow text action, PenEcho lasso, PDF viewer → `request_video_generation` / `ManimVideoPollWorker`; local `/generate` and `/status`, Modal endpoints and in-process fallback | Client `_PENDING_JOBS` and server `jobs_store` are process memory. Direct may receive a path, Modal can handle bytes. MP4 goes to the existing floating player; PDF UI also offers notes, but the legacy player consumes video only. Failed/lost submissions or polling may switch execution targets. Closing UI does not cancel backend computation. |
| Handwriting / board → LaTeX | MainWindow selection/document action → `LatexPollWorker` → `/generate_latex` and `/latex_status` | Board/notebook/subject and revision are available. Result is TeX and optionally PDF (local URL or encoded PDF); legacy pipeline stores pending state in memory, and the client may fall back after timeout. Existing MainWindow request checks guard context for results. |
| User-edited LaTeX → PDF | Editor preview worker or synchronous export → `compile_custom_latex_pdf` → `/compile_pdf`, or direct Tectonic | Raw TeX; returns encoded PDF, desktop chooses target. Existing result is not a durable job; source is a user-authored editor buffer, with no required notebook identity. No compiler is enabled by this API checkpoint. |
| Video annotation | Local and Modal `/annotate` exist; no wired desktop HTTP caller found in the current app | Legacy annotation mutates an existing video job, uses provider/retrieval and FFmpeg paths. Not exposed as an owned job or falsely represented as a migrated desktop feature. |
| Imported videos and PDFs | Existing viewers open media already present | Read-only viewing is not generation and is unchanged. |

Legacy `backend.local_server` loads dotenv and initializes pipelines; `backend.modal_app` declares Modal configuration and cloud routines. Neither is imported by the owned media API, its status reads or the deterministic test harness. The default stateless API still has no media routes.

## Durable boundary

The SQLite `media_jobs` row is also the idempotency receipt. Each actor/request ID has a unique row with a server UUID, normalized payload fingerprint, and explicit target. An exact replay returns the original job, including after the executor is unconfigured. Mutated intent returns a conflict. The actor is service-bound, not caller-supplied; supplied notebook/subject/material/learning-session IDs must belong to the actor and agree with one another. Blank boards need existing owned learning-session evidence. The API accepts portable bounded inputs and does not open a supplied path.

`QUEUED → CLAIMED → RUNNING → SUCCEEDED | FAILED | UNCERTAIN`. Early cancellation makes queued/claimed work `CANCELLED` without execution. Running cancellation moves to `CANCEL_REQUESTED`; only an executor acknowledgment permits `CANCELLED`, while a valid finished output may still win. Only a database claim token can start/settle a job. Acknowledging an uncertain outcome records `ACKNOWLEDGED`; this does not undo effects or permit reusing the same request ID for another execution.

One worker per local SQLite database on a single host. Claim and submission are serialized by SQLite, not a Python mutex. Recovery requires the worker's OS lock. The lock is held while execution runs, including after API shutdown has requested polling to stop. After an interrupted process, the next lock holder leaves queued jobs claimable and marks claimed/running/cancel-requested jobs `UNCERTAIN`. This conservative policy also covers a crash between claim and start. No age-based timeout can prove work stopped. There is no distributed or exactly-once execution/billing guarantee.

A composition can explicitly inject an executor per supported kind, receiving kind, payload, unique staging directory and a cancellation callback. Ordinary exceptions mean uncertain outcome; `ExecutionFailed` and `ConfirmedCancellation` have stronger meanings and must be used only with corresponding evidence. The default human-run API factory is **inspection-only** and rejects new submissions with `executor_unavailable`. It does not initialize a provider, renderer, compiler, or remote target.

## Artifacts and access

A successful result requires the expected verified output types (MP4 for a lesson, Markdown for notes, TeX for LaTeX with optional PDF, PDF for compilation). The MP4 check validates finite top-level container boxes, not codec playback. PDF is parsed, text is UTF-8 with bounds, and completed outputs have size and SHA-256 checks. Generated names are published without overwrite and become discoverable only after the fenced database commit. An owned download supports full/HEAD/single-byte range responses. Missing or changed bytes yield a distinct error. Partial/staged artifacts are retained, never served, with no automatic deletion. Keep the explicit local data root private; this is not remote auth or an untrusted multi-tenant filesystem boundary.

Apply the additive `d5e6f7a8b9c0` migration to a disposable SQLite fixture with `python -m alembic upgrade head` under an explicit synthetic data-root/DB configuration. Existing subject/notebook rows are retained; no API or desktop startup auto-migrates. Do not downgrade by deleting media tables or receipts; restore a reviewed backup if necessary.

Default inspection on loopback:
```
python -m uvicorn backend.api.local_media:create_local_media_app --factory --host 127.0.0.1 --port 8767 --no-proxy-headers
```
Requires absolute `KESTREL_DATA_ROOT`, existing `KESTREL_API_ACTOR_ID`, an existing migrated SQLite file under the root, `backend/requirements-local-workspace.txt` dependencies, and Pillow for PNG/JPEG input. No CORS; bind loopback only. The status support is not remote authentication.

Verification: `python scripts/run_stage4_offline.py -q --confcutdir=tests/api tests/api/test_media_jobs.py` (15 passed). Includes synthetic upgrade, separate-session contention, real subprocess crash with OS lock contention, restart/replay, deterministic executor results, and in-process ASGI ownership/artifact checks. It does not exercise live provider calls, codec playback, desktop integration, or Stage 4 visual acceptance.


## Desktop client and adapter checkpoint

Set `KESTREL_MEDIA_TRANSPORT=local-api` and optionally `KESTREL_MEDIA_API_PORT=8767` on the desktop, with the same explicitly configured local actor and data root. Disable the switch to keep the existing direct path for new requests. Saved jobs marked as owned do not go through the legacy route when the switch is off. The desktop connects only to IPv4 loopback and supplies an actor consistency header, not authentication.

Lesson generation from text, lasso and selected PDF uses the existing floating player or Downloads listing for Markdown. The desktop reads an explicitly selected local PDF off the UI thread, sends bounded portable bytes (never that path), and strips asset references from lasso native-item data. Handwriting conversion uses the existing LaTeX and optional PDF signals; compilation uses the existing recompile/export controls, with the network on a Qt worker. Late response delivery is guarded by the board and the existing active request/revision checks; compilation ignores changed document text/context. Closing an owned worker stops listening, not the server job. Server cancellation and acknowledgment remain explicit API operations, not new UI controls.

A local SQLite desktop journal persists actor/port-scoped aliases, request envelopes and original accepted job IDs. A saved pending video card reconnects from its alias when reopened in the same notebook. Repeating an identical unresolved LaTeX or compilation request can reconnect to its original job; a changed screenshot/revision or source is a different intent. Late or missing responses do not switch targets and no response-supplied URL is followed.

### Automatic desktop LaTeX reattachment

Opening the same saved notebook with the same owned-media actor and localhost port
checks the latest LaTeX/compilation intent in a Qt worker. Before first submission,
the desktop records a digest of the saved subject/notebook/snapshot and current
editor draft alongside its existing alias and request ID. Reopening reads only
the original job or original request ID (never POSTs, even after 404 or a lost
submission reply). The original response's identity and artifact manifest are
verified as usual. A newer user draft, changed notebook snapshot, new active job,
or different UI edit revision stops old results from being applied. Older intents
remain retained, but are not promoted as the newest document. Running, failed,
cancelled, uncertain, acknowledged and unavailable outcomes are not replaced or
treated as success. A close stops polling only; it does not cancel execution.

Owned edits remain available as a local draft in the same actor/port journal.
Recovery reuses the existing editor, preview, progress, and notices. Any verified
PDF becomes a preview from a private local cache; a previous export destination
is never automatically written. A fresh export stages output until the desktop confirms the same notebook, source and edit revision, then writes the
chosen destination. Intents predating this checkpoint do not have a durable
saved-board/draft identity: they are retained for same-intent explicit reconnect
and inspection, not automatically applied to unknown current content.

The journal and PDF cache contain private documents, drafts and submitted
text/images/PDF bytes. Back up or dispose of the data root as private material;
there is no automatic evidence cleanup, new restore screen, API schema change,
new generation capability, or change to the default direct transport.

`backend.application.media_adapters` translates portable requests into the existing `VideoJob` and `LatexJob` contracts and wraps explicit canonical pipeline callables. Returned files must be bounded, beneath the configured output root, and match the job name/expected extension. Compilation has a boundary for a deliberately injected, offline filesystem/network-restricted compiler; it does not run stock Tectonic against API input by default. Inject explicitly audited callables via `compose_media_app(..., executors={...})`. No renderer, AI provider, compiler, or Modal adapter is enabled by the inspection factory. Injected executors prove job/desktop transport behavior, not real provider/rendering compatibility. Rich lasso items referencing external assets, older unowned blank notebooks, and mismatched PDF/board subjects are not silently sent to legacy execution.



## Verification and open acceptance work

Executed on disposable test data with credential loading disabled. The offline runner blocks external sockets; the smoke allows just an ephemeral loopback listener. Repeat from the repository root:

```powershell
python scripts/run_stage4_offline.py -q --confcutdir=tests/api tests/api app/tests/test_theme_and_latex_editor.py backend/tests/test_latex_parser.py
python scripts/run_stage4_offline.py -q tests/integration/test_history_safety.py tests/integration/test_persistence_compatibility.py tests/integration/test_persistence_foundation.py tests/integration/test_persistence_paths.py tests/integration/test_desktop_guidance_dispatch.py tests/integration/test_desktop_service_workers.py tests/integration/test_tutor_response_context.py
python scripts/run_stage4_offline.py -q tests/test_graph_contracts.py tests/test_graph_orphan_resilience.py
python scripts/run_stage4_offline.py -q --confcutdir=tests/reasoning tests/reasoning tests/contracts
python scripts/run_stage4_offline.py -q --confcutdir=backend/tests backend/tests/test_video_pipeline.py::TestSceneTemplateLibrary
python scripts/smoke_owned_media.py
```

Observed in that order: **165 passed**, **37 passed**, **6 passed**, **70 passed and 2 existing xfailed**,
**5 passed**, and successful real localhost smoke.

The integration suites exercised clean and copied-older database upgrades, re-entry after lost responses, separate process interruption, verified PDF and bounded transport artifacts, and offscreen Qt (including compilation off the GUI thread). The PDF in the real localhost smoke was generated by a synthetic fixture, not by Tectonic. The MP4 transport fixture only tests container sanity and is not playable. Provider-dependent legacy video/LaTeX end-to-end suites and live renderer calls are intentionally not run. Stage 4 acceptance is not complete: audit/configure approved local executors, verify playable rendering and real compilation with synthetic inputs, manually check the three workflows and preserved legacy behavior in the desktop UI, and assess whether the legacy annotation service needs its own owned lineage/version workflow separately.
