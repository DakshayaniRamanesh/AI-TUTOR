# Kestrel — Technical Debt and Verification (post-rashad2)

Updated: 20 December 2026. Current source: `main` at `270dfee57f8fea809c7d606741cb8d811534a8a8`, merged from `rashad2` (`45651ed`) and pushed to `origin/main`. Comparison baseline: `72ee982` from the 16 December audit.

**The current assessment below supersedes the original audit wherever they differ.** The original report is preserved in a collapsed historical section at the end, with its original source links and verification results. Historical findings are not claims about the merged version.

This update involved source comparison and focused checks, not a new end-to-end product certification. No further application-source fixes were made during this documentation update. See TECHNICAL_DEBT.md for the complete issue disposition and test limits.

## Current finding disposition

Do not treat every issue from 72ee982 as still open. The table below is the authoritative disposition after source comparison with 270dfee. “Fixed in source” means the defective code path was replaced; it is not a claim of a live end-to-end test.

| Original ID | Current status | Evidence / remaining scope |
|---|---|---|
| P0-01 | Open | Generated/saved widgets still use unrestricted exec; this path was not changed. |
| P0-02 | Open | No remote authentication/ownership layer added; local context ownership is not API authorization. |
| P0-03 | Partial | Manim banned-API strings expanded, but harness still executes code in-process. Not a sandbox. |
| P1-01 | Fixed for missing-table failure; broader verification pending | New graph_evidence/learner_observations schema exists; twelve fresh migrations and empty-subject deletion pass. Populated cascades not tested. |
| P1-02 | Fixed in source | Invalid parse returns UNKNOWN before writing; first valid capture begins UNKNOWN. Unified tutor runtime not exercised here. |
| P1-03 | Fixed in source | Callback uses WARNING/CRITICAL; nonexistent ERROR reference removed. |
| P1-04 | Partial | recognized_content now reaches document_text; default renderer still does not open pdf_path or branch to notes. |
| P1-05 | Fixed for route order; eager setup remains | api/ask is registered before Uvicorn startup; render pipelines still constructed eagerly. |
| P1-06 | Partial | Undefined MODAL_ENDPOINT_URL removed and local JSON contracts improved. Modal still legacy; payload/status URL/image dependency drift remains. |
| P1-07 | Open | Jobs remain process dictionaries/BackgroundTasks; no durable queue/cancellation/idempotency implementation. |
| P1-08 | Partial | get_db_path fixes SQLite override/import; Alembic respects supplied URL. Absolute Windows interpolation case not retested. |
| P1-09 | Open | Hash pseudo-embeddings and per-instance in-memory fallback persist; READY labels can still hide embedding failures. |
| P1-10 | Open / runtime unverified | Annotation provider calls changed, but original-vs-stitched path and Modal source-video reconstruction issues remain. |
| P1-11 | Partial | Session binding/owner inference and reasoning ancestry improved; split-store writes, count+1 sequences and mutable group history remain. |
| P2-01 | Partial | Image OCR, unified tutor/RAG/graph context and learner observations now implemented. Undo, placeholders, hosted sharing and complete mastery remain unfinished. |
| P2-02 | Partial | Chunk-ID fusion/provenance and exact-title search added; active graph panel now uses query service. Lexical/title filters and evidence/fallback policy still need review. |
| P2-03 | Partial | Shared AI configuration and context services improve separation; MainWindow/Qt coupling and duplicate legacy paths remain. |
| P2-04 | Partial | Submission/preloader paths changed; full-scene rendering, whole-board export and device memory/latency concerns remain unbenchmarked. |
| P2-05 | Partial | Active board identity, semantic context, revisions and ancestry improve provenance. Timestamp heuristic and end-to-end anchor persistence still need review. |
| P2-06 | Partial | Pillow and Windows-only pywin32 added. Direct-dependency/reproducible CI and deployed media image gaps remain. |

## Sources for the closed and improved findings

- First-step/parse verdict and unified context integration: [app/services/tutoring/orchestrator.py · _handle_check_step](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/tutoring/orchestrator.py#L75); [app/services/tutoring/orchestrator.py · process_request](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/tutoring/orchestrator.py#L26); [app/services/reasoning/context_builder.py · build_context](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/reasoning/context_builder.py#L32).
- Severity correction and structured UI path: [app/ui/main_window.py · _on_auto_ai_requested](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/ui/main_window.py#L1224).
- Deletion/schema fixes: [app/storage/database_ops.py · delete_subject](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database_ops.py#L81); [app/storage/database.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database.py#L1); [app/storage/models/learning.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/models/learning.py#L1); [alembic/versions/f1a2b3c4d5e6_repair_runtime_schema.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/alembic/versions/f1a2b3c4d5e6_repair_runtime_schema.py#L1).
- Route startup and new request binding: [backend/local_server.py · ask_ai](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L488); [backend/local_server.py · generate](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L122).
- Image OCR and graph integration: [app/services/document/image_extraction.py · extract](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/document/image_extraction.py#L11); [backend/workspace/subject_ingestion_service.py · ingest_material](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/workspace/subject_ingestion_service.py#L38).
- Search provenance and override: [backend/workspace/subject_search_service.py · search](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/workspace/subject_search_service.py#L120); [backend/workspace/subject_vector_store.py · search](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/workspace/subject_vector_store.py#L176); [app/storage/database.py · get_db_path](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database.py#L21).
- Provider centralization: [shared/ai_client.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/shared/ai_client.py#L1); [shared/ai_config.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/shared/ai_config.py#L1).

## New or clarified issues found in the merged version

1. **Video cache omits recognized content.** Local /generate keys its completed-job cache without recognized_content or evidence_ids/citations. Different educational input can reuse an artifact when the other key fields match. Source-confirmed; no cache-hit behavior test run. [backend/local_server.py · generate](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L122).
2. **Local/Modal request contracts diverge.** The rewritten client sends new shared JSON to a Modal endpoint still reading legacy names. Undefined-variable removal is a real improvement, but not proof of cloud interoperability. The status fallback still uses path/job_id while Modal uses a query parameter. [app/services/tutoring/video_gen_client.py · _submit_video_request](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/tutoring/video_gen_client.py#L91); [backend/modal_app.py · generate](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/modal_app.py#L228); [backend/modal_app.py · status](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/modal_app.py#L307).
3. **Legacy graph compatibility requires care.** New node/edge requirements coexist with legacy graph-update helpers. Some old name-only writes may not satisfy required canonical/node-ID fields. This is a source-level compatibility concern requiring caller-specific tests, not a reproduced failure here. [app/storage/database_ops.py · update_subject_knowledge_graph](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database_ops.py#L286); [app/storage/database.py · ConceptEdge](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database.py#L154).
4. **Compatibility tutor bridge drops metadata.** process_student_input accepts group_id/group_revision/anchors but constructs ContextRequest without forwarding those arguments. MainWindow's newer process_request path carries richer context; old callers should not be assumed equivalent. [app/services/tutoring/orchestrator.py · process_student_input](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/tutoring/orchestrator.py#L289).
5. **Startup comments differ from behavior.** _ImportPreloader says imports only, but executes migrations in its worker thread. MainWindow construction is main-thread based; module-import side effects/thread ownership still need a real launch check. [app/main.py · _ImportPreloader](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/main.py#L30).

## Checks actually run for this update

| Check | Result | Limit |
|---|---|---|
| Push main | Succeeded, 72ee982 → 270dfee | Merged source pushed; refreshed reports published separately under docs/audit |
| Python syntax | All 291 Python files parsed | Includes 12 rescue backups; no import/UI certification |
| Focused tests | **51 passed**, 17 datetime.utcnow deprecation warnings | Contract/math/routing/grouping plus graph contracts and two orphan-resilience tests |
| Fresh SQLite migration | **12 revisions passed to f1a2b3c4d5e6** | Disposable DB, explicit relative URL |
| Empty-subject deletion | **Passed** | Does not exercise populated session/graph/file/vector cascades |
| Source review | Diff of 114 files and targeted changed implementation paths | Not every UI state/provider/render path exercised |

Focused test selection: tests/contracts, tests/reasoning, tests/recognition/test_content_router.py, tests/recognition/test_stroke_grouper.py, tests/test_graph_contracts.py, tests/test_graph_orphan_resilience.py. Run with the isolated audit venv, PYTHONDONTWRITEBYTECODE=1, plugin autoload disabled, `-B -m pytest -p no:cacheprovider -q`. These 51 include the 49 reported at merge time plus two graph resilience tests; do not add the counts together.

The original 46-test result remains historical. Its old integration-history test was not rerun in this update because the unified implementation imports additional unavailable dependencies. No Qt launch, provider/OCR request, Manim/LaTeX render, Modal deployment, populated-data deletion or tablet check was run. No source repair was made to fix the newly observed issues.

## Remaining priority order

1. Address executable-content trust and authenticated ownership before accepting untrusted clients/content.
2. Repair cache input identity and local/Modal contract/status/artifact parity; verify PDF/page/notes behavior.
3. Test unified tutor with representative evidence/anchors, invalid/corrected steps and provider failure; test populated deletion and historical migrations.
4. Add durable jobs and reconcile SQL/files/vectors/assets; retain the already fixed verdict/severity/startup behavior.
5. Proceed with native Android whiteboard/offline and contextual-learning slices using the merged contracts/services.

The original detailed finding descriptions below explain the historical triggers, but their status is governed by the table above. The baseline “final integrity check” refers only to the earlier read-only audit; this update follows an authorized merge and push.

<details>
<summary>Historical baseline — original 16 December audit (superseded where corrected above)</summary>

# Kestrel — Technical Debt, Risks and Verification

Audit date: 16 December 2026. Repository: `DakshayaniRamanesh/AI-TUTOR`, branch `main`, commit `72ee98230d31db8eea44e08392f336e9a732825d` (commit date 25 September 2026). All source links are pinned to this snapshot.

This is a read-only source audit, not a production certification. “Implemented” means a concrete code path exists; it does not mean an end-to-end feature was exercised. Runtime checks and their limits are recorded in TECHNICAL_DEBT.md. No source files were changed. Proposed architecture is explicitly distinguished from existing behavior.

## Decision summary

Preserve the existing intelligence and educational models, but do not treat the current FastAPI surface as a complete Android backend. Before a remote-client pilot, resolve executable-content trust, user ownership/authentication, broken persistence operations, and the default renderer's input semantics. The desktop already contains substantial usable functionality; several advertised capabilities remain prototypes or unintegrated foundations.

Priorities here are engineering gates: P0 before accepting untrusted/shared content or exposing services beyond a trusted development environment; P1 before an Android integration pilot; P2 during incremental parity work. Evidence labels are **reproduced**, **source-confirmed**, or **unverified runtime risk**. No remediation was applied.

## Findings

### P0-01 — Generated and saved widgets execute Python with full builtins

**Source-confirmed; no exploit executed.** DynamicWidgetBuilderWorker accepts LLM code and calls exec with `__builtins__` available, then instantiates the result. CanvasScene also executes persisted widget_code during item restoration. Remote item messages can reach the same item factory. Prompt instructions about allowed imports do not enforce an execution boundary. Generated widgets are also instantiated in a QThread worker, creating a Qt thread-affinity concern.

Evidence: [app/ui/items/interactive_widgets/dynamic_builder.py · _generate_custom_widget](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/dynamic_builder.py#L962); [app/ui/canvas_scene.py · create_item_from_dict](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/canvas_scene.py#L527); [app/ui/canvas_scene.py · apply_remote_item_add](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/canvas_scene.py#L381); [app/collaboration/collab_server.py · _process_client_message](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/collaboration/collab_server.py#L185).

Recommended remediation: replace code-bearing content with validated declarative widget/scene specifications and a fixed renderer catalog. Treat legacy widget_code as inert import data. Any retained generated-code rendering belongs in a resource-limited isolated worker with no application secrets, filesystem privileges or unrestricted network access. Do not execute notebook-provided Python on Android.

### P0-02 — Remote interfaces lack authenticated identity and ownership checks

**Source-confirmed.** Local endpoints accept arbitrary job IDs, content, paths and compile requests without an authentication dependency. File handlers do not authorize artifact ownership. Embedded websocket clients join by supplied name/color, room codes encode an address, and the server relays otherwise unrecognized message types. Local sharing's allowed-email check trusts a supplied string and has no online identity service.

Evidence: [backend/local_server.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L1); [backend/modal_app.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/modal_app.py#L1); [app/collaboration/collab_protocol.py · encode_room_code](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/collaboration/collab_protocol.py#L85); [app/collaboration/collab_server.py · _process_client_message](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/collaboration/collab_server.py#L185); [app/services/collaboration/collaboration_manager.py · validate_access](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/collaboration/collaboration_manager.py#L65).

Recommended remediation: introduce authenticated principals and object-level access checks at service boundaries, private artifacts, validated collaboration messages, explicit invitation permissions and TLS termination. Verify actual deployment controls before exposure. No claim is made that a deployed service is currently publicly exposed.

### P0-03 — Manim CI validation is not a sandbox

**Source-confirmed.** CIPipelineHarness has string-based forbidden-API checks, then executes generated code in-process when Manim is installed, before CLI dry-run/render subprocesses. Empty globals permit normal Python builtins. Static style/structure checks do not constrain filesystem, imports or computational resource use. A separate graphing path uses eval with exposed NumPy values; removal of builtins alone is not a complete expression grammar.

Evidence: [backend/ci/pipeline.py · validate_code](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/ci/pipeline.py#L134); [app/ui/views/graph_studio_view.py · eval_2d_function](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/views/graph_studio_view.py#L43); [app/services/reasoning/math_parser.py · parse_math](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/reasoning/math_parser.py#L17).

Recommended remediation: prefer deterministic SceneSpec compilation, isolate any executable fallback, and use an allowlisted expression AST/grammar with input/complexity/time limits. The audit did not run malicious expressions or render generated code.

### P1-01 — Deletion and graph replacement refer to nonexistent tables

**Reproduced for subject deletion; source-confirmed for related operations.** A fresh Alembic-upgraded database contains neither learner_observations nor graph_evidence. `delete_subject` fails on learner_observations; `delete_material` and graph replacement reference graph_evidence. This prevents expected user cleanup and can leave file/vector stores inconsistent.

Evidence: [app/storage/database_ops.py · delete_subject](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database_ops.py#L78); [app/storage/database_ops.py · delete_material](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database_ops.py#L157); [app/storage/database_ops.py · update_subject_knowledge_graph](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database_ops.py#L246); migrations in DATABASE_ARCHITECTURE.md.

Recommended remediation: reconcile intended schema and operations, then test deletion with real FKs, history, files and vector points. Do not create empty placeholder tables merely to mask missing data-model decisions.

### P1-02 — Malformed first-step math is persisted as VALID

**Reproduced.** `process_student_input(attempt, "2x = = 4")` returns a warning but persists VALID because verdict defaults to VALID and storage precedes the parse-validity branch. That contaminates history/context even though the UI feedback is cautious.

Evidence: [app/services/tutoring/orchestrator.py · process_student_input](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/tutoring/orchestrator.py#L15).

Recommended remediation: compute the verdict before persistence; use UNKNOWN/parse failure for unparseable content; distinguish “no previous step” from mathematical correctness. Keep feedback, stored verdict and event detail in one consistent operation.

### P1-03 — Handwriting feedback callback references a nonexistent enum member

**Source-confirmed; enum absence reproduced; GUI callback not exercised.** MainWindow checks `[FeedbackSeverity.WARNING, FeedbackSeverity.ERROR]` when source stroke IDs are present. FeedbackSeverity defines INFO/WARNING/CRITICAL, not ERROR, so this expression raises AttributeError on that path, before highlighting/returning the orb to idle.

Evidence: [app/ui/main_window.py · _on_auto_ai_requested](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/main_window.py#L1113); [shared/contracts/tutoring.py · FeedbackSeverity](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/shared/contracts/tutoring.py#L7).

Recommended remediation: align severity vocabulary and add a recognition-to-feedback UI integration check using stroke IDs.

### P1-04 — Default video pipeline does not consume the advertised PDF/notes inputs

**Source-confirmed.** `/generate` writes uploaded/base64 PDF to pdf_path and constructs a job with empty document_text. The default LaTeX path never invokes the PDF embedder or reads pdf_path; page_range/emphasis_note/output_type=notes do not direct its generation. The alternate Manim graph does handle PDF selection and notes branching. This can produce plausible lessons unrelated to uploaded document content.

Evidence: [backend/local_server.py · generate](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L114); [backend/video_generation/graph.py · VideoGenerationPipeline](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/graph.py#L292); [backend/latex_video/pipeline.py · _obtain_educational_latex](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/pipeline.py#L124); [backend/video_generation/agents/document_embedder.py · run](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/agents/document_embedder.py#L102).

Recommended remediation: one validated ingestion/context stage before renderer selection; explicit output kind; tests asserting selected PDF text affects generation and notes returns notes. Do not use successful MP4 encoding as a test of educational correctness.

### P1-05 — Local startup mode changes the API surface

**Source-confirmed.** `/api/ask` is declared below the `__main__` Uvicorn run call. Direct-script startup blocks before registering it; ASGI import registers it. Eager pipeline construction also means a basic Q&A server can require unrelated rendering dependencies.

Evidence: [backend/local_server.py · ask_ai](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L518); [backend/latex_video/frame_renderer.py · _ensure_qapp](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/frame_renderer.py#L40).

Recommended remediation: register all routes before starting the server; move launch into a dedicated entry; make service construction explicit/lazy where appropriate. Add an API smoke test for each supported launch mode.

### P1-06 — Modal/client contracts and deployment dependencies drift

**Source-confirmed; actual deployment unverified.** Desktop video submission references undefined MODAL_ENDPOINT_URL after a successful response and polls local `/status/<id>` paths rather than the configured Modal status function/query. Modal app name differs from config's default. The Modal image packages backend only and omits PyQt6/Pillow plus other direct requirements of the active default path. Generated URLs use local BACKEND_URL/artifact conventions.

Evidence: [app/services/tutoring/video_gen_client.py · request_video_generation](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/tutoring/video_gen_client.py#L50); [app/services/tutoring/video_gen_client.py · run](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/tutoring/video_gen_client.py#L155); [backend/modal_app.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/modal_app.py#L1); [backend/config.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/config.py#L1); [backend/latex_video/frame_renderer.py · __init__](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/frame_renderer.py#L34).

Recommended remediation: explicit deployment adapter with actual URLs, one wire contract and tested image manifest. Verify workers publish intermediate progress and artifacts are available from the endpoint they advertise.

### P1-07 — Jobs are not durable and some async handlers block

**Source-confirmed.** Local job state lives in process dictionaries, long jobs use FastAPI BackgroundTasks, and there is no queue/restart recovery/cancel/idempotency contract. Annotation, diagnostics and ask handlers execute synchronous expensive calls in async route functions. Modal persists initial/final summaries but does not publish all intermediate pipeline state.

Evidence: [backend/local_server.py · run_job_background](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L104); [backend/local_server.py · annotate](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L242); [backend/local_server.py · ask_ai](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L518); [backend/modal_app.py · _process_generation_job](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/modal_app.py#L55).

Recommended remediation: persistent jobs, worker execution isolation, concurrency/resource budgets, idempotency keys, cancellation, structured errors and bounded retries. Backend restarts must not strand the Android UI indefinitely.

### P1-08 — DB URL override breaks subject search; migration portability is fragile

**Source-confirmed for DB_PATH; observed environment-specific migration failure.** Setting KESTREL_DATABASE_URL bypasses DB_PATH definition, while SubjectSearchService imports DB_PATH directly. Alembic also serializes engine.url through ConfigParser without escaping percent signs: absolute Windows audit URLs rendered percent-encoded by the installed SQLAlchemy 2.1.10 failed interpolation. A relative SQLite URL allowed all migrations to complete. The absolute-path result is a dependency/configuration compatibility finding, not proof that every existing installation fails.

Evidence: [app/storage/database.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database.py#L1); [backend/workspace/subject_search_service.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/subject_search_service.py#L1); [alembic/env.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/alembic/env.py#L1).

Recommended remediation: inject engine/session into search, avoid parallel independent SQLite connection configuration, handle URL rendering/ConfigParser correctly, and pin a supported environment with fresh/existing DB migration checks.

### P1-09 — Fake semantic fallback and ephemeral vector stores obscure degraded operation

**Source-confirmed.** GeminiEmbeddings returns SHA-256-derived repeated vectors on error. `_available` can remain true after failed real embeddings, so subject ingestion may record READY. Unreachable Qdrant falls back to a separate in-memory client per store instance, losing retrieval continuity and data across restarts. FTS is a legitimate lexical fallback; hash vectors are not semantic retrieval.

Evidence: [backend/workspace/qdrant_store.py · embed_text](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/qdrant_store.py#L48); [backend/workspace/qdrant_store.py · _pseudo_embed](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/qdrant_store.py#L84); [backend/workspace/subject_vector_store.py · _connect](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/subject_vector_store.py#L62); [backend/workspace/subject_ingestion_service.py · ingest_material](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/subject_ingestion_service.py#L35).

Recommended remediation: report lexical-only and unavailable-vector states explicitly; never mix pseudo/real embeddings in a production collection; verify embedding dimension/model and persistent store health.

### P1-10 — Annotation stitching and returned video location are inconsistent

**Source-confirmed.** AnnotationHandler places a stitched temporary path into video_url without replacing original video_path; local route can then advertise the original file. Modal reconstruction does not restore video_path, so its stitch predicate fails. Stream-copy merging also assumes compatible clip codecs/timebases/audio; the current source does not establish those invariants for LaTeX originals and Manim inserts.

Evidence: [backend/video_qa/annotation_handler.py · process_annotations](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_qa/annotation_handler.py#L37); [backend/video_qa/annotation_handler.py · _stitch](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_qa/annotation_handler.py#L143); [backend/local_server.py · annotate](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L242); [backend/modal_app.py · _process_annotation_job](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/modal_app.py#L125).

Recommended remediation: explicit versioned artifact records and consistent output path/URL registration; integration tests verifying that returned media contains the inserted clip and has compatible streams.

### P1-11 — Multiple stores and request identities are not transactionally consistent

**Source-confirmed.** Board JSON, index JSON, SQL metadata, vectors, Git copies and artifacts commit separately. File writes are ordinary overwrite operations. Reasoning sequence allocation uses count+1; group revision updates overwrite existing step data; validation writes happen in another transaction. Active session lookup does not include user_id, and no active-session uniqueness constraint prevents races.

Evidence: [app/storage/notebook_storage.py · save_notebook](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/notebook_storage.py#L238); [app/storage/database_ops.py · create_notebook](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database_ops.py#L51); [app/services/memory/repositories.py · get_or_create_active_session](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/memory/repositories.py#L27); [app/services/memory/repositories.py · append_reasoning_step](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/memory/repositories.py#L90).

Recommended remediation: define authoritative records, use atomic file replacement or transactional local storage, durable outbox/reconciliation and idempotent semantic operations. Add concurrency tests around sequence/revision updates and explicit user scoping.

### P2-01 — Incomplete features are presented alongside completed paths

**Source-confirmed.** Undo handler is a TODO; Favourites/Downloads use placeholder panels; image extraction returns []; ConceptMemory has a schema but no active update writer; TutorOrchestrator does not call its ContextBuilder/LLM. CitationService is not wired into that orchestrator. Ingestion worker can label an empty image extraction as Ready (Lexical Only). Sharing has locally generated URLs and demo contributor seeding rather than a verified hosted service.

Evidence: [app/ui/main_window.py · _on_floating_action](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/main_window.py#L1285); [app/ui/main_window.py · _on_sidebar_nav_clicked](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/main_window.py#L1670); [app/services/document/image_extraction.py · extract](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/document/image_extraction.py#L11); [app/ui/workers/ingestion_worker.py · run](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/workers/ingestion_worker.py#L31); [app/services/tutoring/orchestrator.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/tutoring/orchestrator.py#L1); [app/services/collaboration/collaboration_manager.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/collaboration/collaboration_manager.py#L1).

Recommended remediation: explicit feature states and honest degraded UX; prioritize native undo and persistent offline work; track the remaining capabilities as implementation work, not completed migration parity.

### P2-02 — Retrieval provenance and filtering need tightening

**Source-confirmed.** SubjectSearchService applies content_type only to vector search, fuses by text rather than chunk identity, and vector search omits chunk_id/material_id despite storing them. This can collapse distinct provenance. PdfRAGManager's prompt permits outside knowledge and its fallback invents generic explanation text. TagGraphParser adds hardcoded relationships in addition to parsed links.

Evidence: [backend/workspace/subject_search_service.py · search](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/subject_search_service.py#L64); [backend/workspace/subject_vector_store.py · search](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/subject_vector_store.py#L158); [app/services/document/pdf_rag_manager.py · generate_grounded_answer](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/document/pdf_rag_manager.py#L92); [app/services/knowledge/tag_graph_parser.py · build_knowledge_graph](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/knowledge/tag_graph_parser.py#L17).

Recommended remediation: retain stable chunk/asset/page provenance, apply filters consistently, distinguish retrieval evidence from general knowledge, and never manufacture an educational explanation when providers are unavailable.

### P2-03 — UI/service concentration and hidden overrides increase change risk

**Source-confirmed.** MainWindow owns navigation, recognition, solving, worker lifetime, widgets, persistence, media and collaboration. Several methods are defined twice (including _toggle_reference_panel and _show_or_update_tab), so later definitions silently replace earlier ones. Core services often import Qt or app storage; backend default rendering creates QApplication. Constants/comments sometimes diverge (e.g. stroke hold timing, Qdrant collection dimensions, “four-stage” vs five-stage CI descriptions).

Evidence: [app/ui/main_window.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/main_window.py#L1); [app/services/reasoning/stem_solver.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/reasoning/stem_solver.py#L1); [backend/latex_video/frame_renderer.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/frame_renderer.py#L1); [app/ui/stroke_processor.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/stroke_processor.py#L1); [backend/workspace/qdrant_store.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/qdrant_store.py#L1); [backend/ci/pipeline.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/ci/pipeline.py#L1).

Recommended remediation: extract coherent application services incrementally behind existing behavior; do not recreate a giant Android Activity/ViewModel. Keep contracts free of Qt and database imports as they already largely are.

### P2-04 — Unbounded scene/raster work and UI-thread network calls threaten responsiveness

**Source-confirmed patterns; no performance benchmark executed.** CanvasView uses FullViewportUpdate; scene lookup/serialization walks all items; export allocates an image from whole-board bounds without a pixel ceiling. PdfRAGManager and URL summary calls can execute synchronously from UI paths. IngestionWorker constructs SubjectIngestionService before starting the thread, which can initialize/probe external dependencies on the caller thread. High-resolution video retains lists of state images.

Evidence: [app/ui/canvas_view.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/canvas_view.py#L1); [app/ui/canvas_scene.py · find_item_by_id](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/canvas_scene.py#L361); [app/ui/penecho_integration/export_utils.py · export_canvas_to_image](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/penecho_integration/export_utils.py#L16); [app/ui/main_window.py · _on_stem_question_asked](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/main_window.py#L2076); [app/ui/workers/ingestion_worker.py · __init__](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/workers/ingestion_worker.py#L19); [backend/latex_video/frame_renderer.py · render_state_images](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/frame_renderer.py#L49).

Recommended remediation: viewport culling, incremental rendering, bounded assets/crops, background I/O and explicit budgets. Tablet performance remains unknown until profiled.

### P2-05 — Input provenance and edit notifications are inconsistent

**Source-confirmed.** InkAdapter uses a timestamp magnitude heuristic that can mistake monotonic milliseconds for seconds. CanvasScene uses canvas_board in grouping; current worker flow omits full anchor metadata, while MemoryRepository does not store supplied bbox/revision fields. Keyboard delete/cut/paste paths do not consistently emit the same scene/collaboration notifications as finalized strokes.

Evidence: [app/services/recognition/ink_adapter.py · extract_ink_stroke](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/recognition/ink_adapter.py#L11); [app/ui/canvas_scene.py · _finalize_ink_stroke](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/canvas_scene.py#L860); [app/ui/canvas_view.py · keyPressEvent](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/canvas_view.py#L116); [app/services/memory/repositories.py · append_reasoning_step](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/memory/repositories.py#L90).

Recommended remediation: canonical edit commands/notifications and documented identity/time/coordinate semantics across persistence, OCR and sync.

### P2-06 — Dependency declarations and CI do not provide a reproducible baseline

**Source-confirmed.** Root requirements includes app/backend lists, but direct dependencies such as SQLAlchemy, Alembic, Groq, SciPy, websockets and soundfile are not declared in those lists. Some may arrive transitively in a particular environment; that is not a reliable direct-dependency contract. `pip_freeze.txt` is an environment snapshot, not a validated install lock. The GitHub workflow is a release-to-PyPI template, with no normal test/lint job and a build step requiring packaging configuration not established by this audit. Model names are scattered across modules; current provider availability was not checked.

Evidence: [requirements.txt](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/requirements.txt#L1); [app/requirements.txt](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/requirements.txt#L1); [backend/requirements.txt](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/requirements.txt#L1); [pip_freeze.txt](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/pip_freeze.txt#L1); repository `.github/workflows/`.

Recommended remediation: pin a supported Python/dependency baseline, enumerate direct dependencies, separate GUI/server/media/test extras, and run deterministic contract/domain/migration tests in CI. Keep provider/render tests separately credentialed and resource-bounded.

## Verification actually performed

| Check | Result | Scope / limits |
|---|---|---|
| Git snapshot and status | Commit recorded; final integrity check recorded below | Shallow audit clone; no user working checkout modified |
| AST parsing | 243 / 243 Python files parsed; no syntax errors | 52,805 lines; syntax only, not import/runtime correctness |
| Static API inventory | 13 local handlers; 7 Modal endpoint functions | No service launch/OpenAPI request; excludes scratch route text |
| Static test inventory | 262 test functions found | Count is AST names, not executed test cases or proof of coverage |
| Focused pytest suite | **46 passed**, 7 datetime.utcnow deprecation warnings | Contracts, parser/validator, integration history, content router and stroke grouper |
| Fresh Alembic upgrade | **Passed all five revisions to head** | Disposable SQLite database with relative URL; FTS virtual/shadow tables present |
| Subject deletion probe | **Failed as predicted** | no such table: learner_observations on freshly migrated disposable DB |
| Malformed first-step probe | **Defect reproduced** | Warning response, stored validation_verdict VALID for `2x = = 4` |
| Severity vocabulary probe | **ERROR absent** | Confirms mismatch; Qt callback itself not executed |
| Initial broader test selection | **Collection blocked** | Qt recognition tests lack PyQt6; backend parser import lacks PIL in minimal environment |
| Absolute Windows DB URL | **Migration initialization failed** | ConfigParser interpolation of percent-encoded SQLAlchemy URL; relative path worked |

Focused command, run from repository root with an isolated audit venv and bytecode/cache disabled:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
..\audit-venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q tests/contracts tests/reasoning tests/integration/test_reasoning_flow.py tests/recognition/test_content_router.py tests/recognition/test_stroke_grouper.py
```

Environment: Windows, Python 3.12, pytest 9.2.0, Pydantic 2.14.4, SymPy 1.14.0, SQLAlchemy 2.1.10, Alembic 1.20.1. These were installed in `work/audit-venv` for the audit, not into the source repository and not claimed to match the original developer's environment. The first default python executable was unusable because it could not initialize its standard library; a separate working Python 3.12 installation was used. Broader collection failures are environment limitations, not counted as feature failures or passes.

Tests use the repository's temporary database fixture; migration/deletion/reasoning probes used separate disposable databases under work. No production database, provider credential, running application or tablet was accessed. No Qt desktop launch, provider request, hosted service call, full media generation, microphone capture, GPU render, device profiling, multi-peer synchronization test, or existing-user database upgrade/downgrade was performed.

## Recommended repair order after review

1. Establish supported dependencies and migration baseline; add targeted regressions for the reproduced delete/first-step/severity defects and repair them.
2. Remove executable content from trusted/shared document paths; establish authenticated ownership before exposing API/collaboration to untrusted clients.
3. Consolidate ingestion/context before video renderer choice; make PDF/page/output behavior testable and consistent.
4. Define durable jobs/artifacts and one local/cloud contract; repair Modal/client URL and deployment dependency drift.
5. Extract OCR, reasoning/history and subject services into explicit API seams; preserve deterministic behavior and shared contracts.
6. Begin the native whiteboard/offline vertical slice with real device measurements; defer broad feature/UI parity until that slice is reliable.

## Outstanding questions requiring evidence

- Which actual desktop installation/environment and dataset represents the release baseline? Does an uncommitted/local implementation contain the two missing tables?
- Is Modal currently deployed, with what image/version/URLs and access controls? Are workers running default LaTeX or alternate Manim?
- Which providers/models are currently enabled, and what are their quotas, privacy settings and observed quality? Model names in source were not endorsed as currently available.
- What is the intended user/tenant/auth model, and which artifacts may be shared publicly?
- Must annotations be persisted/editable across document sessions, and what does “personalized” mean beyond stored step history?
- Which tablet stylus/input features actually exist, and what recovery/firmware evidence is available for later OS research?

These uncertainties are not reasons to discard existing work. They define the evidence needed for the next engineering gates.

## Final integrity check

All 243 Python source-file SHA-256 hashes matched the initial inventory after the audit. `git status --porcelain=v1 --untracked-files=all` was empty. The six Markdown reports were checked for source-link path/line validity, local document links, balanced code fences and invalid control characters. No tracked source files changed and no untracked files were added inside the audit checkout. Audit scripts, test dependencies, logs and disposable databases remained outside the checkout under work.


</details>
