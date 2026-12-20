# Kestrel — Android Migration Specification (post-rashad2)

Updated: 20 December 2026. Current source: `main` at `270dfee57f8fea809c7d606741cb8d811534a8a8`, merged from `rashad2` (`45651ed`) and pushed to `origin/main`. Comparison baseline: `72ee982` from the 16 December audit.

**The current assessment below supersedes the original audit wherever they differ.** The original report is preserved in a collapsed historical section at the end, with its original source links and verification results. Historical findings are not claims about the merged version.

This update involved source comparison and focused checks, not a new end-to-end product certification. No further application-source fixes were made during this documentation update. See TECHNICAL_DEBT.md for the complete issue disposition and test limits.

## Revised migration baseline

The migration should now reuse the **unified context/tutor/graph architecture from rashad2**, rather than plan to build those internal foundations from scratch. The Android application remains unimplemented in this repository; Kotlin/Compose, Room, native input/rendering and backend transport are still proposed future work.

### Reuse what has been fixed or added

| Area | Updated decision | Evidence |
|---|---|---|
| Tutoring context | Extract/expose the existing ContextRequest → ContextBuilder → TutorResponse pipeline; do not duplicate it | [app/services/tutoring/orchestrator.py · process_request](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/tutoring/orchestrator.py#L26) |
| Evidence-aware tutoring | Preserve retrieved chunk/material/page provenance, citations and mode-specific behavior | [app/services/reasoning/context_builder.py · build_context](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/reasoning/context_builder.py#L32) |
| Canvas semantics | Translate semantic blocks, selection/viewport scope, revision and stroke identity into native models | [app/services/recognition/semantic_canvas_builder.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/recognition/semantic_canvas_builder.py#L1) |
| Image ingestion | Reuse real provider OCR implementation; add provider/correction tests instead of implementing from zero | [app/services/document/image_extraction.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/document/image_extraction.py#L1) |
| Knowledge graph | Reuse extraction/reconciliation/query services and graph DTOs; replace GraphCanvas rendering natively | [app/services/knowledge/graph_query_service.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/knowledge/graph_query_service.py#L1); [shared/contracts/graph_contracts.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/shared/contracts/graph_contracts.py#L1) |
| Learner memory | Preserve session binding, observations and reasoning ancestry; retain honest UNKNOWN verdicts | [app/services/memory/repositories.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/memory/repositories.py#L1) |
| Generation | Use new typed video/LaTeX requests, with explicit compatibility versioning | [shared/contracts/video.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/shared/contracts/video.py#L1); [shared/contracts/latex.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/shared/contracts/latex.py#L1) |
| Provider configuration | Move the shared AI adapter behind the backend; keep provider credentials out of Android | [shared/ai_client.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/shared/ai_client.py#L1) |

## Architecture retained from the original proposal

Build a fresh native Kotlin/Compose tablet client; retain Python for SymPy, OCR, hierarchical ingestion/retrieval, graph semantics and expensive media generation. Use ViewModels/Flow for screen state; Room and app-private files for offline document/operation storage; a dedicated native drawing engine with explicit coordinate/time/revision semantics; typed HTTP repositories; lifecycle-aware workers for deferred transfers and native media playback. Hilt/Retrofit/OkHttp/WorkManager remain reasonable preferred tools, with versions and release requirements to verify when implementation starts.

Keep presentation, input/rendering, local persistence and networking separate from educational domain models. Native modules can start small: app, core model/data/network/database/designsystem/ink, workspace/documents/tutor features. Add graphs/media modules as complete vertical slices, not placeholder screens. Do not reproduce MainWindow's growing orchestration concentration.

## Remaining backend integration work

Internal Python integration is not a remote API. Expose authenticated user-scoped subject/resource/ingestion/search/graph/history and structured tutoring seams. `/api/ask` remains separate from process_request. Make local and Modal generation contracts match; fix advertised URLs and status-query conventions; replace in-memory job dictionaries with durable jobs and explicit cancellation/idempotency. Repair PDF file/page/notes behavior in the default renderer. Include recognized_content/evidence in generation cache identity.

Preserve the now-fixed startup ordering, severity vocabulary and first-step UNKNOWN behavior with regressions. Do not reopen those as new feature work. Test populated deletion and import existing user data before relying on the revised migration chain in production.

## Revised sequence and acceptance gates

1. **Baseline the merged version.** Retain commit 270dfee and the new contracts/schema. Fifty-one focused tests and fresh migrations pass; broaden to unified tutor, real provider, populated deletion, Qt and media tests before claiming product readiness.
2. **Stabilize service boundaries.** Remove executable content from trusted shared paths; add authenticated ownership, reliable jobs/artifacts and contract parity. Verify actual PDF/image evidence reaches the answer/video.
3. **Create Android foundation.** Tablet shell, navigation/lifecycle, local database, typed networking, diagnostics and a real A9Pro build/install. No project creation was performed in this update.
4. **Deliver native offline whiteboard.** Input samples and transforms, objects, command-based undo/redo, local asset/operation persistence and process-death recovery. Undo remains absent in the current desktop handler, so it is required new work.
5. **Integrate contextual learning.** Subject/PDF selection → native semantic context → backend OCR/tutor → anchored feedback/citations/history. Reject stale responses by board/group/attempt/revision identity.
6. **Integrate generation and advanced tools.** Explicit output kinds, progress/retry/cancel, private artifact downloads/playback, interactive graphs and evidence-backed knowledge graphs; validate touch usability and bounded memory.
7. **Add synchronization/collaboration deliberately.** Stable revisions, permissions, reconnect/offline conflict semantics. Broadcast-only desktop websocket transport is not sufficient.
8. **Dedicated environment research later.** Supported launcher first; device recovery and hardware support evidence before bootloader/OS work.

## Performance, data and verification constraints

The A9Pro hardware details remain those supplied in the brief; no new tablet inspection occurred. Approximately 4 GB advertised RAM favors backend AI/media work and bounded on-device crops/assets. Measure pen latency/frame time, memory, large-board reopen, process recreation, download behavior and thermal/battery effects on the actual device. Stylus/palm rejection and GPU characteristics remain unknown.

Keep raw strokes editable; define monotonic time units and world coordinates rather than importing the desktop timestamp heuristic. Preserve evidence IDs, material/page provenance, reasoning ancestry, graph layout and schema versions in migration fixtures. Board JSON, SQL metadata, assets and Git snapshots still need reconciliation/import tooling. Do not execute legacy widget_code when importing documents.

The baseline proposal below contains useful original detail, but its statements that context integration, image OCR or graph evidence are missing are historical and superseded by this section. No application-source fixes beyond the already pushed merge were made during this update.

<details>
<summary>Historical baseline — original 16 December audit (superseded where corrected above)</summary>

# Kestrel — Proposed Android Migration Specification

Audit date: 16 December 2026. Repository: `DakshayaniRamanesh/AI-TUTOR`, branch `main`, commit `72ee98230d31db8eea44e08392f336e9a732825d` (commit date 25 September 2026). All source links are pinned to this snapshot.

This is a read-only source audit, not a production certification. “Implemented” means a concrete code path exists; it does not mean an end-to-end feature was exercised. Runtime checks and their limits are recorded in TECHNICAL_DEBT.md. No source files were changed. Proposed architecture is explicitly distinguished from existing behavior.

## Proposed direction and approval boundary

Build a new `kestrel-android` native client and retain Python for computational/domain services. No new Android project or source changes were made in this audit. This is a reviewable proposal, not a claim that an Android implementation or production backend exists.

The source audit supports hybrid reuse, but it also shows the current HTTP surface is insufficient for feature parity: OCR, reasoning validation/history, subjects/resources, hierarchical ingestion/search/citations, and knowledge graphs are predominantly direct Python calls. Resolve these service boundaries before implementing a broad UI. [app/ui/main_window.py · _on_auto_ai_requested](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/main_window.py#L1113); [backend/local_server.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L1); [backend/workspace/subject_ingestion_service.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/subject_ingestion_service.py#L1).

The tablet constraints come from the supplied brief, not a new device inspection: Greentel A9Pro, Android 15/API 35, arm64-v8a, roughly 3.70 GiB kernel-visible RAM. Stylus digitizer support, palm rejection, GPU, exact CPU topology, thermal behavior, battery performance, firmware recovery and bootloader unlock remain unknown. Preserve the supplied fingerprint `greentel/A9Pro/A9Pro:15/AP3A.240905.015.A2/20260124:user/release-keys` in later device records.

## Architecture choices to review

| Layer | Proposal | Reason / constraint |
|---|---|---|
| UI | Kotlin + Jetpack Compose with tablet panes | Replaces Qt widgets/events; document and board should coexist |
| State | ViewModel, unidirectional events/state, Coroutines/Flow | Explicit lifecycle and stale-result handling; use case classes only where they add clarity |
| Drawing | Dedicated Kotlin document/geometry engine with native canvas rendering | Keep drawing/sample capture independent of high-frequency Compose screen state |
| Dependency injection | Hilt if modular integration benefits justify it | The brief prefers it; avoid a framework layer for every small helper |
| Local persistence | Room metadata/operations + app-private asset files | Transactional edits/offline recovery; large binary data outside rows |
| Networking | OkHttp with Retrofit for typed HTTP; WebSocket/SSE only where justified | Existing generation APIs are polling-based; adapt to durable backend jobs |
| Background work | WorkManager for deferrable upload/download/retry | Active pen input stays foreground; background scheduling is not a real-time drawing engine |
| Python service | Existing FastAPI plus extracted service adapters/workers | Preserve SymPy, document parser, retrieval and generation assets |
| Media | Native video playback and bounded local cache | Rendering/Tectonic/FFmpeg/Manim remain server workloads |
| Graphs | Native interactive renderer selected after small device prototypes | Desktop Matplotlib QtAgg cannot be copied into Compose; evaluate actual interaction and resource cost |

These are architectural recommendations based on this codebase and the brief. Library versions, minimum supported Android API, target SDK at release, PDF engine licensing, renderer choice and backend hosting are not finalized by this audit. Verify current platform requirements when implementation begins.

```mermaid
flowchart TD
  Screens[Tablet workspace / documents / tutor / graphs] --> VM[ViewModels and use cases]
  Screens --> Ink[Native ink engine]
  VM --> Repos[Repository interfaces]
  Ink --> Local[Room operations / local assets]
  Repos --> Local
  Repos --> API[Typed authenticated API client]
  API --> Service[FastAPI application services]
  Service --> DB[Owned resource and session database]
  Service --> Search[PDF parser / FTS / Qdrant / citations]
  Service --> Reason[OCR / SymPy / tutor orchestration]
  Service --> Queue[Durable job queue]
  Queue --> Workers[LaTeX / TTS / isolated Manim workers]
  Workers --> Assets[Private artifacts and job state]
```

## Initial module boundaries

Start with `:app`, `:core:model`, `:core:data`, `:core:network`, `:core:database`, `:core:designsystem`, `:core:ink`, and feature modules `:feature:workspace`, `:feature:documents`, `:feature:tutor`. Add graph/video/knowledge modules when their vertical slices begin. Combine small core modules if the initial codebase does not justify separate Gradle projects. Avoid duplicating a generic “domain” layer in every module without real behavior.

`core:model` owns platform-neutral IDs, coordinates, document objects, revisions and service DTO mapping boundaries. `core:ink` owns stroke capture/geometry, spatial index, viewport transforms, hit testing and edit commands. `core:data` coordinates local/remote repositories and retry policies; it does not own graphics objects. UI objects must never be persisted as executable classes.

Preserve concepts from [shared/contracts/common.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/shared/contracts/common.py#L1), [shared/contracts/ink.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/shared/contracts/ink.py#L1), [shared/contracts/recognition.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/shared/contracts/recognition.py#L1), [shared/contracts/reasoning.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/shared/contracts/reasoning.py#L1) and [shared/contracts/tutoring.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/shared/contracts/tutoring.py#L1). Python Pydantic classes cannot be directly shared as Kotlin runtime classes; define explicit serialized schemas and cross-language fixture tests. Existing BoardSelection and board JSON need adapters because they are not identical to those contracts.

## Whiteboard specification

### Document and input model

Use a versioned document with UUID identity, revision, background, asset manifest, ordered objects and world coordinates. Stroke points store x/y, pressure and a documented monotonic timestamp unit; optionally tilt/orientation only when hardware reports them. Retain raw strokes, derived smoothing geometry, style and bounding box separately. Preserve item identity during transform/selection and OCR grouping.

The existing `InkAdapter` heuristically multiplies timestamps below 10^11 by 1,000, although tablet event timestamps may already be monotonic milliseconds. Establish clock/unit semantics explicitly during import; do not copy the heuristic. The current scene also groups using hardcoded canvas_board identity. [app/services/recognition/ink_adapter.py · extract_ink_stroke](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/recognition/ink_adapter.py#L11); [app/ui/canvas_scene.py · _finalize_ink_stroke](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/canvas_scene.py#L860).

Separate stylus drawing from finger pan/zoom, support tool/eraser intent where provided, and make palm rejection conditional on observed hardware input. Capture points at input frequency and batch rendering updates. Test coordinate conversion under simultaneous zoom/pan, rotated/resized windows, and object movement. Translate useful stroke-fitting/smoothing algorithms with recorded fixtures; PyQt path and SciPy implementation details require replacement. [app/ui/stroke_processor.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/stroke_processor.py#L1).

### Rendering, edits and persistence

Use viewport culling/spatial indexing, bounded path caches and incremental invalidation; avoid the desktop FullViewportUpdate/whole-scene pattern for large notebooks. Implement edit commands for add/delete/move/style/group/clear, with undo/redo covering both strokes and non-ink objects. Persist a completed command transactionally and checkpoint documents periodically. Recover after process death and handle storage exhaustion without discarding the last valid checkpoint.

Use app-private content assets and Android document import/export APIs; never preserve machine-specific paths as portable resource identifiers. Bound raster OCR crops and export dimensions; a world-space board's bounding box can be arbitrarily large. Keep raw objects editable even if OCR succeeds. Recognition corrections should not silently replace student work.

### Recognition and stale results

Debounce groups as the desktop does, but request identity must include authenticated user/session/attempt, board ID/revision, group ID/revision and source object IDs. A response applies only if those identities still match. Cancellation and navigation must detach UI state; generation completion may remain in a job list. The current OCR worker has worker-identity protection, while later math feedback checks attempt identity; there is no complete revision-aware end-to-end contract. [app/ui/main_window.py · _on_recognition_requested](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/main_window.py#L1069); [app/ui/main_window.py · _on_auto_ai_requested](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/main_window.py#L1113).

## Reusable Python components and required changes

| Component | Preserve | Required service work |
|---|---|---|
| parse_math / validate_transition | Equivalence semantics and tri-state results | Add resource limits, test domain cases, fix first-step persistence, service endpoint |
| MemoryRepository / ContextBuilder / TutorOrchestrator | Reasoning history and deterministic feedback | Owner scoping, transaction/idempotency, anchors/revisions, real contextual orchestration |
| VisionRecognizer / handwriting OCR | Provider adapters and typed success/failure | Run on backend, central keys, provider health and quotas, correction UX |
| PdfHierarchicalParser | Chapter/section/page/type extraction | Resource bounds, scanned-document behavior, test corpus |
| SubjectIngestion/Search/Citation services | SQL/FTS/vector retrieval and provenance labels | Remove desktop storage coupling, fix DB override/filtering, durable jobs, true degraded states |
| LessonDocument / animation planner / parser | Educational IR and timing model | Keep backend; lightweight import boundary; correctness/performance corpus |
| LatexVideo/Voice pipelines | Progressive lesson rendering and narration | Honor PDF/page/output inputs, deploy all renderer dependencies, stable artifacts/jobs |
| BoardIR/TeachingPlan/SceneSpec | Declarative lesson structure | Unify selection semantics across renderers; forbid arbitrary client Python |
| Git object diff/version semantics | User-readable checkpoints/diffs | Adapter around backend/local snapshots; disable demo seeding in real user flows |
| Constants/math tables/tag parsing | Domain data and useful links | Remove fabricated/demo edges; stable provenance |

Source references for these components are grouped in SYSTEM_ARCHITECTURE.md and FEATURE_INVENTORY.md. Keep Qt dependencies in adapters; several `app/services` files mix QThread and business logic and need extraction rather than wholesale rewriting.

## Proposed API boundary (not implemented)

Define a versioned API with:

- Authenticated user/session identity and user-scoped subjects, notebooks and materials.
- Multipart document upload returning material_id and ingestion_job_id; content download by owned asset ID.
- Ingestion state and typed search/citation results with chunk_id/material_id/page/range provenance.
- Recognition request/result using shared contract semantics and a separately persisted correction decision.
- Attempt/step submission with idempotency key, previous step or expected sequence/revision, and anchored validation feedback.
- Contextual tutor requests carrying subject/document/selection/session references; retrieval and deterministic math tools operate behind this boundary.
- Generation requests returning durable job_id, output_kind and relative status/artifact references; status includes queued/running/succeeded/failed/cancelled, actual progress, structured error code and retryability.
- Private artifact access and generation cancellation. Do not return server filesystem paths to Android.

Prefer one consistent local/cloud contract. A deployment adapter should resolve endpoint URLs rather than desktop code guessing Modal names. Poll initially using bounded exponential backoff; use SSE only when durable worker progress is actually published. Retried POSTs must not launch duplicate expensive jobs. Existing accepted fields and compatibility behavior are documented in BACKEND_API_REFERENCE.md; do not silently relabel them without versioning.

## Offline behavior and synchronization

Initial offline scope: create/read/edit notebooks, undo/redo, local notes, downloaded PDFs/media, cached subjects/settings, and queued explicit uploads. Show OCR/tutor/video requests as requiring connectivity; provide retryable pending state rather than invented answers. Local graph tools may work offline after safe native evaluation is implemented.

Do not promise transparent multi-device collaborative editing in the first slice. Design stable revisions, tombstones and an outbox now; introduce sync only with tested conflict semantics. Start with explicit import/export or single-writer synchronization, then decide whether a server operation log/OT/CRDT is justified. The current broadcast-only websocket protocol cannot provide offline merging by itself.

## Incremental migration sequence and gates

| Stage | Work | Acceptance before next stage |
|---|---|---|
| 0 — Baseline and audit review | Review these documents, representative notebook/material corpus, choose target hosting and auth model | Agree feature priorities and known defects; preserve working desktop baseline |
| 1 — Backend stabilization | Repair confirmed source defects, dependency declarations/startup, renderer input parity, schema cleanup; extract service seams | Fresh and historical DB migration tests; one authenticated resource→ingestion→search flow; no provider secrets in client |
| 2 — Android foundation | New repo, Compose tablet shell, DI as needed, logging/error model, Room/network setup | Build/install on A9Pro; navigation/rotation/process recreation; offline settings and sample data |
| 3 — Whiteboard vertical slice | Native stroke engine, edit commands/undo/redo, local persistence, notebook import/export | Save/reopen and process-kill recovery; coordinate/pressure fixtures; representative large board device benchmarks |
| 4 — Contextual learning slice | Subject/resources, PDF viewer, OCR, anchored deterministic feedback/history | Real uploaded PDF and handwritten equation work through authenticated APIs; stale responses rejected; no-key/network errors honest |
| 5 — Media integration | Explicit video/notes/LaTeX jobs, progress/cancel/retry, private artifacts, playback | Backend restart recovery, duplicate-submit prevention, generated source matches PDF selection, stable playback URL |
| 6 — Advanced tools | Interactive Graph Studio, knowledge graph/provenance, optional narration/widgets | Touch usability and performance on device; numerical/domain fidelity; portable persisted state |
| 7 — Sync/collaboration | Versioned operation protocol, permissions, conflict/reconnect behavior | Multiclient concurrent edits, dropped connections, offline queue replay and unauthorized access tests |
| 8 — Dedicated environment | Supported launcher/home experience first; collect hardware/recovery evidence | Distinguish app vs launcher vs OS; safe reproducible recovery and hardware support before OS experiments |

Each gate is proposed future validation. No stage completion beyond this audit is claimed. Avoid estimating dates until the representative corpus, backend deployment constraints, and staffing are known.

## Performance and verification plan

Measure on A9Pro using real workload sizes rather than assuming advertised memory is freely available. Record median/p95 input-to-paint latency, frame time, peak heap/native memory, notebook reopen time, raster crop sizes, upload duration, thermal/battery behavior, and process-recreation recovery. Candidate engineering target: smooth 60 Hz interactions on supported device display, with an approximately 16.7 ms frame budget where that refresh rate applies; treat this as a target to measure, not achieved performance.

Use a fixed corpus of small/large strokes, geometric shapes, mixed text/images, long PDFs, scanned pages, failed OCR, ambiguous math and interrupted jobs. Tests should check outcomes: stroke/asset round trips, transform fidelity, undo persistence, correct history ownership, citation page integrity, worker cancellation/idempotency and bounded memory. Keep a few end-to-end slices that use real provider/deployment credentials separately from deterministic tests.

## Risks and unresolved decisions

The largest risks are backend completeness, unsafe executable content, persistence inconsistency, missing authenticated ownership, renderer/deployment dependency drift, and uncertain tablet input capability. The source findings are prioritized in TECHNICAL_DEBT.md.

Resolve before implementation scope is locked: primary user/tenant model; online hosting/LAN use; privacy/retention for handwritten work; desired offline depth; existing user-data corpus; top five Android parity features; whether notes generation remains a distinct product; graph renderer choice; PDF text selection/annotation requirements; stylus hardware; sharing authority; and recovery procedure for OS research. Do not root, unlock or flash the tablet based on this audit.


</details>
