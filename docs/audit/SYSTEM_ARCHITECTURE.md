# Kestrel — System Architecture (post-rashad2)

Updated: 20 December 2026. Current source: `main` at `270dfee57f8fea809c7d606741cb8d811534a8a8`, merged from `rashad2` (`45651ed`) and pushed to `origin/main`. Comparison baseline: `72ee982` from the 16 December audit.

**The current assessment below supersedes the original audit wherever they differ.** The original report is preserved in a collapsed historical section at the end, with its original source links and verification results. Historical findings are not claims about the merged version.

This update involved source comparison and focused checks, not a new end-to-end product certification. No further application-source fixes were made during this documentation update. See TECHNICAL_DEBT.md for the complete issue disposition and test limits.

## Current architecture and changes

The merge changes 114 files relative to `72ee982`, with 19,304 insertions and 2,667 deletions. This includes application changes, twelve rescue-backup Python files, patch files, example artifacts and tests; the change count is not equivalent to 114 active feature modules. Static parsing passes for all 291 Python files (279 outside the rescue-backup directory, 12 inside it). No Android client was added.

Kestrel remains a Qt desktop workstation plus Python services, but its internal learning architecture is substantially more integrated than the baseline. Do not repeat the old conclusion that the tutor is purely deterministic and ignores its context builder.

### Unified tutoring flow

MainWindow now constructs structured ContextRequest/CanvasContext data and calls TutorOrchestrator.process_request. SemanticCanvasBuilder groups canvas objects into semantic blocks while preserving stroke identities. ContextBuilder assembles current work, canvas anchors, recent reasoning history, learner observations, subject retrieval evidence and graph context. TutorOrchestrator dispatches CHECK_STEP/AUTO_CHECK, ASK/EXPLAIN and HINT policies and returns TutorResponse including citations, identifiers, verdict and speakable text. Its grounded ASK/EXPLAIN path calls the shared AI client when evidence exists; CHECK_STEP retains deterministic SymPy validation.

Sources: [app/ui/main_window.py · _on_auto_ai_requested](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/ui/main_window.py#L1224); [app/services/recognition/semantic_canvas_builder.py · SemanticCanvasBuilder](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/recognition/semantic_canvas_builder.py#L8); [app/services/reasoning/context_builder.py · build_context](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/reasoning/context_builder.py#L32); [app/services/tutoring/orchestrator.py · process_request](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/tutoring/orchestrator.py#L26); [shared/contracts/context.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/shared/contracts/context.py#L1); [shared/contracts/tutoring.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/shared/contracts/tutoring.py#L1).

Malformed math now exits with UNKNOWN before persistence, and a parseable first step starts UNKNOWN rather than being certified correct. The UI uses CRITICAL rather than nonexistent ERROR for feedback severity. Corrected steps can compare against the latest non-invalid step. Learner observations can record repeated distributive errors; this is meaningful personalization groundwork, not a complete mastery model.

### Subject ingestion, search and graph

ImageExtractionAdapter now invokes the shared AI client's vision OCR and emits an image_ocr chunk when text is returned. Ingestion integrates structural and semantic graph extraction, stale material checks and graph reconciliation. New graph services provide evidence-backed snapshots, canonical identities/aliases and layout persistence. The ObsidianGraphPanel now uses GraphQueryService and GraphCanvas rather than loading TagGraphParser directly.

Sources: [app/services/document/image_extraction.py · extract](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/document/image_extraction.py#L11); [backend/workspace/subject_ingestion_service.py · ingest_material](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/workspace/subject_ingestion_service.py#L38); [app/services/knowledge/graph_extraction_service.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/knowledge/graph_extraction_service.py#L1); [app/services/knowledge/semantic_graph_extractor.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/knowledge/semantic_graph_extractor.py#L1); [app/services/knowledge/graph_reconciliation_service.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/knowledge/graph_reconciliation_service.py#L1); [app/services/knowledge/graph_query_service.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/knowledge/graph_query_service.py#L1); [app/ui/components/graph_canvas.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/ui/components/graph_canvas.py#L1); [app/ui/views/obsidian_graph_panel.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/ui/views/obsidian_graph_panel.py#L1).

SubjectSearchService now uses get_db_path(), adds exact-title lookup, fuses by chunk identity and promotes material diversity. SubjectVectorStore returns chunk/material provenance. Remaining limitations include content-type filtering absent from the lexical/title branches, per-instance in-memory Qdrant fallback and hash-vector fallback on failed embeddings.

### Provider configuration and startup

shared.ai_config and shared.ai_client introduce a centralized provider/model configuration and REST adapter used by many rewritten agents, OCR and tutor paths. This reduces scattered provider logic; legacy calls still exist, so centralization is partial. ModelReadinessWorker and revised settings expose readiness controls. Provider availability has not been checked live.

The new desktop preloader displays a splash then calls bootstrap_db and imports MainWindow on a background QThread; the MainWindow widget is constructed on the main thread. The preloader's comment says imports only, but its actual run method also executes migrations. Thread safety and launch performance remain unmeasured. [app/main.py · _ImportPreloader](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/main.py#L30); [app/workers/model_readiness_worker.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/workers/model_readiness_worker.py#L1); [shared/ai_config.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/shared/ai_config.py#L1); [shared/ai_client.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/shared/ai_client.py#L1).

### Media/API boundary

Local video and LaTeX generation now bind strict shared request contracts. `/api/ask` registration precedes server startup. These are real fixes, but internal tutor integration still does not expose the complete ContextRequest pipeline as a remote tutoring API. Subjects/search/graph/history are still predominantly direct Python service calls.

The default video renderer remains LaTeX/optional voice, with Manim alternative. Recognized text now reaches the default LaTeX job, but its pipeline still does not open pdf_path or implement the notes output branch. Modal was not brought into parity with the new local request contracts. See BACKEND_API_REFERENCE.md.

### Storage and unchanged risks

The schema now includes graph_evidence, graph_layout, graph_layout_state and learner_observations. Concept edges use node IDs and typed relations alongside legacy names; nodes have canonical keys/aliases. All twelve revisions upgraded successfully to f1a2b3c4d5e6 in a disposable SQLite database. An empty-subject deletion probe now passes. Full cascade/file/vector cleanup is not certified by that single probe.

Qt input/rendering, JSON notebooks, SQL metadata, local Git, external vectors, media artifacts and in-memory jobs remain separate stores. Native Android UI, offline persistence and stable authenticated remote APIs are still required. Executable saved widgets, unsandboxed Manim execution, missing remote ownership enforcement, undo TODO, and unbounded raster/scene work remain concerns.

## Current source inventory

The historical inventory below is for the original commit only. The current file counts above include backup code explicitly; backups must not be interpreted as active runtime implementations. Focused tests now cover 51 cases, including two graph orphan-resilience checks. Full Qt/media/provider/device checks were not run.

<details>
<summary>Historical baseline — original 16 December audit (superseded where corrected above)</summary>

# Kestrel — Existing System Architecture

Audit date: 16 December 2026. Repository: `DakshayaniRamanesh/AI-TUTOR`, branch `main`, commit `72ee98230d31db8eea44e08392f336e9a732825d` (commit date 25 September 2026). All source links are pinned to this snapshot.

This is a read-only source audit, not a production certification. “Implemented” means a concrete code path exists; it does not mean an end-to-end feature was exercised. Runtime checks and their limits are recorded in TECHNICAL_DEBT.md. No source files were changed. Proposed architecture is explicitly distinguished from existing behavior.

## Assessment

Kestrel is a substantial desktop workstation with a partially separated Python processing layer. It is not yet a backend-first product with complete remote APIs. The reusable assets are the reasoning logic, educational document models, parsing/planning code, retrieval services, and media pipelines. The main migration task is to make these capabilities independently callable and persistent while replacing the Qt presentation and input layers.

The snapshot contains 243 Python files and 52,805 Python source lines, including tests and scratch scripts. Static parsing succeeded for all 243. `main_window.py` has 2,385 lines; `canvas_scene.py` 1,329; `dynamic_builder.py` 1,128; `stroke_processor.py` 1,032. No Kotlin, Gradle, or Android manifest files were found in this repository. The old launcher was not treated as a foundation or audited.

## Repository boundaries and startup

| Area | Actual responsibility | Key implementation |
|---|---|---|
| `app/` | Qt client, local services, SQLAlchemy models, JSON notebook storage, embedded collaboration server | [app/main.py · main](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/main.py#L23) |
| `backend/` | FastAPI/Modal entry points, generation workflows, retrieval, rendering, annotation | [backend/local_server.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L1), [backend/modal_app.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/modal_app.py#L1) |
| `shared/contracts/` | Pydantic transport-like contracts with no Qt dependency | [shared/contracts/common.py · ContractModel](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/shared/contracts/common.py#L11) |
| `alembic/` | SQLite schema migrations, including FTS5 and triggers | [alembic/env.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/alembic/env.py#L1) |
| `tests/`, `app/tests/`, `backend/tests/` | Contract, mathematical, OCR, UI, collaboration, and media tests | See verification in TECHNICAL_DEBT.md |
| `scripts/`, root scratch/fix/capture files | Diagnostics, development utilities, ad hoc rewrite scripts | Do not treat as application entry points |
| `docs/` | Existing descriptions and developer notes | Useful context; code takes precedence when they disagree |

Desktop startup (`python -m app.main`) loads several dotenv locations, creates `QApplication`, runs `bootstrap_db()` → Alembic upgrade, imports `MainWindow`, displays the splash screen, and enters the Qt event loop. Migration exceptions are printed and startup continues. `MainWindow.__init__` constructs document helpers, memory repository, context builder, tutoring orchestrator, learning controller, timers, and the UI. It immediately ensures an active learning attempt. This is substantive startup work, not a passive view constructor. [app/main.py · main](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/main.py#L23); [app/ui/main_window.py · MainWindow](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/main_window.py#L212); [app/storage/database_ops.py · bootstrap_db](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database_ops.py#L300).

Local server startup can use `python -m backend.local_server` or an ASGI import such as `uvicorn backend.local_server:app`. These are **not equivalent**: `/api/ask` is declared after the blocking `uvicorn.run(...)` call in the module's `__main__` block. It is registered on normal ASGI import but is not registered while the direct-script server is running. The direct entry binds `0.0.0.0`, attempts port fallbacks, and changes `config.BACKEND_URL` to localhost on fallback. Top-level construction eagerly creates video and LaTeX pipelines. [backend/local_server.py · ask_ai](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L518).

Modal is a separate deployment surface: `modal.App("manim-app")`, endpoint functions, spawned generation functions, Modal Dict job stores, an artifacts Volume, and dotenv-backed secrets. It packages only `backend/`. Its image does not declare all the dependencies now needed by the default Qt/Pillow-based video pipeline. Deployment success was not verified. [backend/modal_app.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/modal_app.py#L1).

## Major flows

```mermaid
flowchart TD
  Input[Qt canvas / PDF / ask bar] --> UI[MainWindow orchestration]
  UI --> OCR[RecognitionWorker and vision OCR]
  OCR --> Route[ContentRouter]
  Route --> Math[TutorOrchestrator / SymPy]
  Math --> Memory[MemoryRepository / SQLite]
  UI --> Solver[StemSolverWorker / local math and LLM fallback]
  UI --> PDF[Desktop PdfRAGManager]
  UI --> Jobs[Video and LaTeX clients]
  Jobs --> HTTP[FastAPI or Modal]
  Jobs --> Direct[In-process fallback]
  HTTP --> Gen[Generation pipelines]
  Direct --> Gen
  Gen --> Art[Artifacts / FFmpeg / Tectonic]
  Subject[SubjectDetailView] --> Ingest[IngestionWorker / SubjectIngestionService]
  Ingest --> SQL[SQLite chunks and FTS5]
  Ingest --> Vec[Qdrant subject collection]
```

### Ink, OCR, and deterministic feedback

`CanvasView.tabletEvent` maps view input to scene coordinates. `CanvasScene.handle_tablet_event` captures pressure/time; `StrokeProcessor` smooths and fits geometry, with current hold constants of 250 ms and 6 px. Finalized pen strokes are added to `StrokeGrouper`, auto-AI debounce tracks recent ink, and a raster crop becomes a `RecognitionRequest`. Qt workers isolate recognition calls. `VisionRecognizer` maps provider JSON into versioned contracts; `ContentRouter` chooses equation, diagram, text, or ignore. Equations reach `TutorOrchestrator.process_student_input`, which parses the current and previous step, validates equivalence, writes memory and validation events, and returns deterministic feedback. It does **not** call an LLM or `ContextBuilder.build_context`. [app/ui/canvas_view.py · tabletEvent](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/canvas_view.py#L60); [app/ui/canvas_scene.py · trigger_ai_on_dirty_ink](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/canvas_scene.py#L1235); [app/ui/stroke_processor.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/stroke_processor.py#L1); [app/services/recognition/vision_recognizer.py · VisionRecognizer](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/recognition/vision_recognizer.py#L41); [app/services/tutoring/orchestrator.py · process_student_input](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/tutoring/orchestrator.py#L15).

Typed ask-bar queries use a separate flow: built-in widget detection → optional generated widget → visible-PDF grounded answer → `StemSolverWorker`. This is distinct from mathematical transition validation. UI ownership of these decisions explains why Android cannot simply call one existing tutor endpoint and obtain feature parity. [app/ui/main_window.py · _on_stem_question_asked](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/main_window.py#L2076); [app/services/reasoning/stem_solver.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/reasoning/stem_solver.py#L1).

### Three different document/retrieval paths

1. **Desktop study PDF:** `PdfRAGManager` extracts pypdf page paragraphs, ranks by keyword counts, and sends selected passages/context to Gemini. It can run synchronously from MainWindow. Its prompt permits outside knowledge despite the module's stricter “grounded” description. Its fallback includes generic explanatory text. [app/services/document/pdf_rag_manager.py · generate_grounded_answer](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/document/pdf_rag_manager.py#L92).
2. **Subject Brain:** upload copies a file into local `storage_data/materials`; `IngestionWorker` calls `SubjectIngestionService`; `PdfHierarchicalParser` uses PDF bookmarks or layout font sizes; SQL chunks and FTS triggers persist lexical search; `SubjectVectorStore` attempts Qdrant embeddings. `SubjectSearchService` fuses lexical/vector ranks and `CitationService` formats page references. The image adapter returns an empty list. The citation service is not wired into `TutorOrchestrator`. [app/ui/views/subject_detail_view.py · _on_upload_material](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/views/subject_detail_view.py#L730); [backend/workspace/subject_ingestion_service.py · ingest_material](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/subject_ingestion_service.py#L35); [backend/workspace/subject_search_service.py · search](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/subject_search_service.py#L64); [backend/workspace/citation_service.py · find_relevant_materials](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/citation_service.py#L31).
3. **Legacy video ingestion:** `DocumentEmbedderAgent` reads selected PDF pages, applies a 30-page bound, indexes 1,500-character overlapping chunks, and optionally extracts concept nodes/edges. This executes in the Manim graph, **not** the default LaTeX video pipeline. [backend/video_generation/agents/document_embedder.py · run](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/agents/document_embedder.py#L102).

Qdrant collections are `manim-docs-v5`, `manim-video-cache-v4`, and `kestrel-subject-brain-v1`, all configured for 3,072 dimensions. Both wrappers may fall back to a separate in-memory Qdrant client; these are not a durable shared index. Embedding failures generate repeated SHA-256-derived vectors rather than semantic embeddings. `_available` reflects SDK setup, not successful authenticated embedding calls. [backend/workspace/qdrant_store.py · GeminiEmbeddings](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/qdrant_store.py#L30); [backend/workspace/subject_vector_store.py · SubjectVectorStore](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/subject_vector_store.py#L44).

### Media generation

`VIDEO_RENDERER` defaults to `latex`. `VideoGenerationPipeline` selects `VoiceEnabledPipeline` → `LatexVideoPipeline` when voice is disabled (default). Educational LaTeX is obtained from text/native board items and optional visual transcription, parsed to `LessonDocument`, planned into progressive slide states, rendered at 1920×1080 with Tectonic + Qt PDF, then encoded with FFmpeg. Optional narration plans TTS segments and adjusts timings/muxes audio. The default path does not read `job.pdf_path`, apply page ranges, invoke `DocumentEmbedderAgent`, or branch on `output_type="notes"`. Those inputs therefore cannot be assumed effective merely because `/generate` accepts them. [backend/config.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/config.py#L1); [backend/video_generation/graph.py · VideoGenerationPipeline](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/graph.py#L292); [backend/latex_video/pipeline.py · _obtain_educational_latex](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/pipeline.py#L124); [backend/latex_video/voice_pipeline.py · run_pipeline](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/voice_pipeline.py#L63).

The alternative Manim graph supports PDF/text → embed → story → validate → codegen → CI → render → upload, and selected-board → BoardIR → TeachingPlan → Storyboard/SceneSpec → deterministic scene compile → CI. Codegen is a bounded CI repair fallback. The CI harness has five numbered stages (0–4), including in-process `exec` and optional Manim CLI checks. The fallback story revision loop needs bounded-failure review. Annotation is still a Manim clip-generation and FFmpeg stream-copy flow even when the original video was generated by LaTeX. [backend/video_generation/graph.py · build_graph](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/graph.py#L93); [backend/ci/pipeline.py · validate_code](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/ci/pipeline.py#L134); [backend/video_qa/annotation_handler.py · process_annotations](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_qa/annotation_handler.py#L37).

### Persistence and collaboration

SQLAlchemy/SQLite holds subject/resource metadata and reasoning history; notebook content/folders/indexes use separate JSON files. Autosave serializes the whole live scene after a debounce. Git notes/version services operate a separate local Git repository and synchronize board snapshots. These stores are not one transaction. See DATABASE_ARCHITECTURE.md. [app/ui/main_window.py · _do_autosave](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/main_window.py#L1800); [app/storage/notebook_storage.py · save_notebook](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/notebook_storage.py#L238); [app/services/collaboration/version_service.py · VersionService](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/collaboration/version_service.py#L292).

Live collaboration is an embedded `websockets` server in a desktop background thread, not a FastAPI WebSocket route. It broadcasts item/cursor/background messages and full-board sync. A room code encodes host/port (`KEST-HEXIP-HEXPORT`); it is not a secret invitation or six-character access token. No authentication/TLS enforcement is implemented in this server. Separately, `CollaborationManager` creates local token records and example contributor branches; a formatted `aitutor.notes` URL is not proof of a deployed sharing service. [app/collaboration/collab_protocol.py · encode_room_code](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/collaboration/collab_protocol.py#L85); [app/collaboration/collab_server.py · _process_client_message](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/collaboration/collab_server.py#L185); [app/services/collaboration/collaboration_manager.py · create_share_link](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/collaboration/collaboration_manager.py#L40).

## External dependencies and operational requirements

| Dependency | Where used | Audit implication |
|---|---|---|
| Groq / Gemini | OCR, tutor fallback, generated widgets, media/narration agents | Server-side credentials needed for live checks; no credentials needed for this audit |
| Qdrant / Gemini embeddings | Retrieval/cache | Persistent deployment and true embedding health need verification |
| Tectonic / FFmpeg / Pillow / Qt PDF | Default videos and PDF compilation | Desktop/native binaries are backend runtime requirements |
| Manim, Cairo/OpenGL, optional NVENC | Alternative video and annotation clips | Heavy isolated workers; not tablet workloads |
| Edge TTS | Optional narration | Network-dependent provider integration, not a ChatGPT plugin |
| DigitalOcean Spaces / boto3 | Optional Manim uploader | Code requests public-read objects; deployment policy needs review |
| Tavily | Annotation research fallback | Optional credential; no live request made |
| Git CLI | Notes and versions | Local versioning implemented; remote shared service not established |
| sounddevice/soundfile | Desktop microphone transcription | Android audio capture must be replaced |

## Coverage and unresolved investigations

Completed: static parse/inventory of every Python file; entry-point tracing; all explicit FastAPI and Modal handlers; ORM models and migration chain; major UI/ink/OCR/reasoning/document/media/collaboration call paths; selected automated checks. The feature inventory maps peripheral modules without claiming every widget state was manually exercised.

Outstanding: full desktop UI exercise, GPU/Qt/FFmpeg/Tectonic end-to-end rendering, provider model availability and quality, remote Qdrant persistence/recovery, deployment logs, actual data migration from a user's working installation, multipeer collaboration stress tests, and Android device profiling. No live tablet or deployment was connected. No source repair was attempted.

## Python source inventory

All entries below were statically parsed. Core flows were manually traced as described above; inclusion here does not mean every method was manually exercised. Tests and development scripts are included for completeness.

| File | Lines |
|---|---:|
| [alembic/env.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/alembic/env.py#L1) | 82 |
| [alembic/versions/03d582597c20_initial_schema.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/alembic/versions/03d582597c20_initial_schema.py#L1) | 202 |
| [alembic/versions/2788c95f1c69_subject_brain_ingestion.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/alembic/versions/2788c95f1c69_subject_brain_ingestion.py#L1) | 116 |
| [alembic/versions/3660ad06ce3c_add_schema_invariants.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/alembic/versions/3660ad06ce3c_add_schema_invariants.py#L1) | 62 |
| [alembic/versions/4996ac6ad613_add_group_id_and_group_revision_to_.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/alembic/versions/4996ac6ad613_add_group_id_and_group_revision_to_.py#L1) | 34 |
| [alembic/versions/d061cfa82751_add_reasoning_and_memory_tables.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/alembic/versions/d061cfa82751_add_reasoning_and_memory_tables.py#L1) | 128 |
| [app/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/__init__.py#L1) | 1 |
| [app/collaboration/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/collaboration/__init__.py#L1) | 24 |
| [app/collaboration/collab_client.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/collaboration/collab_client.py#L1) | 290 |
| [app/collaboration/collab_protocol.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/collaboration/collab_protocol.py#L1) | 187 |
| [app/collaboration/collab_server.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/collaboration/collab_server.py#L1) | 266 |
| [app/collaboration/collab_session_manager.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/collaboration/collab_session_manager.py#L1) | 310 |
| [app/controllers/learning_controller.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/controllers/learning_controller.py#L1) | 30 |
| [app/data/constants.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/data/constants.py#L1) | 110 |
| [app/data/math_tables.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/data/math_tables.py#L1) | 41 |
| [app/main.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/main.py#L1) | 75 |
| [app/services/collaboration/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/collaboration/__init__.py) | 0 |
| [app/services/collaboration/collaboration_manager.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/collaboration/collaboration_manager.py#L1) | 200 |
| [app/services/collaboration/git_notes_manager.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/collaboration/git_notes_manager.py#L1) | 489 |
| [app/services/collaboration/version_service.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/collaboration/version_service.py#L1) | 572 |
| [app/services/document/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/document/__init__.py) | 0 |
| [app/services/document/image_extraction.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/document/image_extraction.py#L1) | 19 |
| [app/services/document/pdf_rag_manager.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/document/pdf_rag_manager.py#L1) | 203 |
| [app/services/knowledge/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/knowledge/__init__.py) | 0 |
| [app/services/knowledge/tag_graph_parser.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/knowledge/tag_graph_parser.py#L1) | 191 |
| [app/services/memory/repositories.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/memory/repositories.py#L1) | 169 |
| [app/services/reasoning/context_builder.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/reasoning/context_builder.py#L1) | 25 |
| [app/services/reasoning/latex_client.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/reasoning/latex_client.py#L1) | 267 |
| [app/services/reasoning/latex_formatter.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/reasoning/latex_formatter.py#L1) | 392 |
| [app/services/reasoning/math_parser.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/reasoning/math_parser.py#L1) | 57 |
| [app/services/reasoning/math_validator.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/reasoning/math_validator.py#L1) | 82 |
| [app/services/reasoning/stem_solver.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/reasoning/stem_solver.py#L1) | 781 |
| [app/services/recognition/content_router.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/recognition/content_router.py#L1) | 23 |
| [app/services/recognition/handwriting_ocr.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/recognition/handwriting_ocr.py#L1) | 138 |
| [app/services/recognition/ink_adapter.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/recognition/ink_adapter.py#L1) | 99 |
| [app/services/recognition/recognizer.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/recognition/recognizer.py#L1) | 16 |
| [app/services/recognition/stroke_grouper.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/recognition/stroke_grouper.py#L1) | 115 |
| [app/services/recognition/vision_recognizer.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/recognition/vision_recognizer.py#L1) | 115 |
| [app/services/tutoring/orchestrator.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/tutoring/orchestrator.py#L1) | 82 |
| [app/services/tutoring/selection_payload.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/tutoring/selection_payload.py#L1) | 150 |
| [app/services/tutoring/video_gen_client.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/tutoring/video_gen_client.py#L1) | 243 |
| [app/services/workspace/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/workspace/__init__.py) | 0 |
| [app/services/workspace/link_utils.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/workspace/link_utils.py#L1) | 72 |
| [app/services/workspace/summarizer_client.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/workspace/summarizer_client.py#L1) | 178 |
| [app/storage/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/__init__.py#L1) | 1 |
| [app/storage/board_model.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/board_model.py#L1) | 66 |
| [app/storage/database.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database.py#L1) | 149 |
| [app/storage/database_ops.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database_ops.py#L1) | 315 |
| [app/storage/downloads_manager.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/downloads_manager.py#L1) | 49 |
| [app/storage/models/learning.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/models/learning.py#L1) | 129 |
| [app/storage/notebook_storage.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/notebook_storage.py#L1) | 402 |
| [app/tests/test_penecho_integration.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/tests/test_penecho_integration.py#L1) | 452 |
| [app/tests/test_save_load.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/tests/test_save_load.py#L1) | 537 |
| [app/tests/test_shape_fitting.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/tests/test_shape_fitting.py#L1) | 225 |
| [app/tests/test_shape_properties_panel.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/tests/test_shape_properties_panel.py#L1) | 94 |
| [app/tests/test_stroke_processor.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/tests/test_stroke_processor.py#L1) | 113 |
| [app/tests/test_theme_and_latex_editor.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/tests/test_theme_and_latex_editor.py#L1) | 46 |
| [app/ui/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/__init__.py#L1) | 1 |
| [app/ui/bounding_box_handles.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/bounding_box_handles.py#L1) | 123 |
| [app/ui/canvas_scene.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/canvas_scene.py#L1) | 1329 |
| [app/ui/canvas_view.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/canvas_view.py#L1) | 210 |
| [app/ui/dialogs/collab_dialog.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/dialogs/collab_dialog.py#L1) | 530 |
| [app/ui/dialogs/share_notebook_dialog.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/dialogs/share_notebook_dialog.py#L1) | 225 |
| [app/ui/eraser_popup.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/eraser_popup.py#L1) | 90 |
| [app/ui/floating_toolbar.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/floating_toolbar.py#L1) | 246 |
| [app/ui/items/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/__init__.py#L1) | 1 |
| [app/ui/items/answer_bubble.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/answer_bubble.py#L1) | 217 |
| [app/ui/items/base_item.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/base_item.py#L1) | 61 |
| [app/ui/items/card_item.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/card_item.py#L1) | 77 |
| [app/ui/items/graph_card.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/graph_card.py#L1) | 138 |
| [app/ui/items/group_selection.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/group_selection.py#L1) | 86 |
| [app/ui/items/handwriting_note.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/handwriting_note.py#L1) | 284 |
| [app/ui/items/image_item.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/image_item.py#L1) | 48 |
| [app/ui/items/ink_stroke.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/ink_stroke.py#L1) | 88 |
| [app/ui/items/interactive_widgets/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/__init__.py#L1) | 41 |
| [app/ui/items/interactive_widgets/base_interactive_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/base_interactive_widget.py#L1) | 245 |
| [app/ui/items/interactive_widgets/calculator_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/calculator_widget.py#L1) | 144 |
| [app/ui/items/interactive_widgets/clock_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/clock_widget.py#L1) | 307 |
| [app/ui/items/interactive_widgets/counter_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/counter_widget.py#L1) | 128 |
| [app/ui/items/interactive_widgets/dice_coin_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/dice_coin_widget.py#L1) | 133 |
| [app/ui/items/interactive_widgets/dynamic_builder.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/dynamic_builder.py#L1) | 1128 |
| [app/ui/items/interactive_widgets/flappy_bird_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/flappy_bird_widget.py#L1) | 260 |
| [app/ui/items/interactive_widgets/graph_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/graph_widget.py#L1) | 394 |
| [app/ui/items/interactive_widgets/interactive_intent_detector.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/interactive_intent_detector.py#L1) | 161 |
| [app/ui/items/interactive_widgets/physics_sim_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/physics_sim_widget.py#L1) | 108 |
| [app/ui/items/interactive_widgets/procedural_sim_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/procedural_sim_widget.py#L1) | 236 |
| [app/ui/items/interactive_widgets/snake_game_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/snake_game_widget.py#L1) | 191 |
| [app/ui/items/interactive_widgets/tictactoe_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/tictactoe_widget.py#L1) | 246 |
| [app/ui/items/interactive_widgets/unit_converter_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/unit_converter_widget.py#L1) | 123 |
| [app/ui/items/interactive_widgets/world_clock_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/interactive_widgets/world_clock_widget.py#L1) | 388 |
| [app/ui/items/map_pin_card.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/map_pin_card.py#L1) | 69 |
| [app/ui/items/remote_cursor.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/remote_cursor.py#L1) | 109 |
| [app/ui/items/smart_shape_item.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/smart_shape_item.py#L1) | 267 |
| [app/ui/items/sticky_note.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/sticky_note.py#L1) | 214 |
| [app/ui/items/table_item.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/table_item.py#L1) | 208 |
| [app/ui/items/text_box_item.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/text_box_item.py#L1) | 34 |
| [app/ui/items/video_float_item.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/video_float_item.py#L1) | 378 |
| [app/ui/kestrel_theme.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/kestrel_theme.py#L1) | 498 |
| [app/ui/main_window.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/main_window.py#L1) | 2385 |
| [app/ui/pen_properties_popup.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/pen_properties_popup.py#L1) | 145 |
| [app/ui/penecho_integration/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/penecho_integration/__init__.py#L1) | 34 |
| [app/ui/penecho_integration/ai_canvas_bridge.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/penecho_integration/ai_canvas_bridge.py#L1) | 527 |
| [app/ui/penecho_integration/animation_engine.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/penecho_integration/animation_engine.py#L1) | 583 |
| [app/ui/penecho_integration/draft_layer.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/penecho_integration/draft_layer.py#L1) | 375 |
| [app/ui/penecho_integration/export_utils.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/penecho_integration/export_utils.py#L1) | 65 |
| [app/ui/penecho_integration/lasso_selection.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/penecho_integration/lasso_selection.py#L1) | 282 |
| [app/ui/penecho_integration/mixed_text.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/penecho_integration/mixed_text.py#L1) | 525 |
| [app/ui/penecho_integration/summon_widgets.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/penecho_integration/summon_widgets.py#L1) | 203 |
| [app/ui/penecho_integration/unified_draw.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/penecho_integration/unified_draw.py#L1) | 407 |
| [app/ui/shape_handles.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/shape_handles.py#L1) | 245 |
| [app/ui/shape_metadata.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/shape_metadata.py#L1) | 212 |
| [app/ui/shape_properties_panel.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/shape_properties_panel.py#L1) | 480 |
| [app/ui/shapes_popup.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/shapes_popup.py#L1) | 80 |
| [app/ui/splash_screen.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/splash_screen.py#L1) | 330 |
| [app/ui/stroke_processor.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/stroke_processor.py#L1) | 1032 |
| [app/ui/theme_manager.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/theme_manager.py#L1) | 143 |
| [app/ui/views/constants_library_view.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/views/constants_library_view.py#L1) | 813 |
| [app/ui/views/editor_only_window.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/views/editor_only_window.py#L1) | 176 |
| [app/ui/views/git_notes_panel.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/views/git_notes_panel.py#L1) | 950 |
| [app/ui/views/graph_studio_view.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/views/graph_studio_view.py#L1) | 811 |
| [app/ui/views/home_view.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/views/home_view.py#L1) | 194 |
| [app/ui/views/notebooks_panel.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/views/notebooks_panel.py#L1) | 609 |
| [app/ui/views/obsidian_graph_panel.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/views/obsidian_graph_panel.py#L1) | 824 |
| [app/ui/views/placeholder_panel.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/views/placeholder_panel.py#L1) | 23 |
| [app/ui/views/progress_dialog.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/views/progress_dialog.py#L1) | 90 |
| [app/ui/views/settings_dialog.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/views/settings_dialog.py#L1) | 111 |
| [app/ui/views/shared_panel.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/views/shared_panel.py#L1) | 492 |
| [app/ui/views/subject_detail_view.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/views/subject_detail_view.py#L1) | 948 |
| [app/ui/views/subjects_list.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/views/subjects_list.py#L1) | 324 |
| [app/ui/widgets/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/widgets/__init__.py#L1) | 1 |
| [app/ui/widgets/ask_bar.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/widgets/ask_bar.py#L1) | 539 |
| [app/ui/widgets/feather_ai_button.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/widgets/feather_ai_button.py#L1) | 212 |
| [app/ui/widgets/floating_toolbar.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/widgets/floating_toolbar.py#L1) | 59 |
| [app/ui/widgets/folder_tree_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/widgets/folder_tree_widget.py#L1) | 287 |
| [app/ui/widgets/latex_editor_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/widgets/latex_editor_widget.py#L1) | 504 |
| [app/ui/widgets/magic_orb_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/widgets/magic_orb_widget.py#L1) | 8 |
| [app/ui/widgets/pdf_viewer_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/widgets/pdf_viewer_widget.py#L1) | 572 |
| [app/ui/widgets/pomodoro_timer.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/widgets/pomodoro_timer.py#L1) | 393 |
| [app/ui/widgets/reference_panel.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/widgets/reference_panel.py#L1) | 187 |
| [app/ui/widgets/speedometer_progress_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/widgets/speedometer_progress_widget.py#L1) | 115 |
| [app/ui/widgets/streaming_text.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/widgets/streaming_text.py#L1) | 90 |
| [app/ui/widgets/voice_worker.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/widgets/voice_worker.py#L1) | 192 |
| [app/ui/workers/ingestion_worker.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/workers/ingestion_worker.py#L1) | 51 |
| [app/workers/recognition_worker.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/workers/recognition_worker.py#L1) | 50 |
| [backend/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/__init__.py#L1) | 1 |
| [backend/ci/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/ci/__init__.py#L1) | 1 |
| [backend/ci/pipeline.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/ci/pipeline.py#L1) | 254 |
| [backend/config.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/config.py#L1) | 68 |
| [backend/latex_video/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/__init__.py#L1) | 53 |
| [backend/latex_video/animation_planner.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/animation_planner.py#L1) | 246 |
| [backend/latex_video/document_model.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/document_model.py#L1) | 123 |
| [backend/latex_video/frame_renderer.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/frame_renderer.py#L1) | 658 |
| [backend/latex_video/latex_parser.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/latex_parser.py#L1) | 545 |
| [backend/latex_video/narration_planner.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/narration_planner.py#L1) | 733 |
| [backend/latex_video/pipeline.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/pipeline.py#L1) | 555 |
| [backend/latex_video/tts_service.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/tts_service.py#L1) | 215 |
| [backend/latex_video/video_assembler.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/video_assembler.py#L1) | 137 |
| [backend/latex_video/voice_pipeline.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/voice_pipeline.py#L1) | 425 |
| [backend/local_server.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L1) | 588 |
| [backend/math_engine/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/math_engine/__init__.py) | 0 |
| [backend/math_engine/latex_graph.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/math_engine/latex_graph.py#L1) | 145 |
| [backend/modal_app.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/modal_app.py#L1) | 417 |
| [backend/tests/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/tests/__init__.py) | 0 |
| [backend/tests/run_scenarios.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/tests/run_scenarios.py#L1) | 181 |
| [backend/tests/test_animation_planner.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/tests/test_animation_planner.py#L1) | 103 |
| [backend/tests/test_educational_intent.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/tests/test_educational_intent.py#L1) | 162 |
| [backend/tests/test_latex_parser.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/tests/test_latex_parser.py#L1) | 186 |
| [backend/tests/test_latex_video_pipeline.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/tests/test_latex_video_pipeline.py#L1) | 137 |
| [backend/tests/test_video_pipeline.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/tests/test_video_pipeline.py#L1) | 400 |
| [backend/tests/test_voice_narration.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/tests/test_voice_narration.py#L1) | 652 |
| [backend/video_generation/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/__init__.py) | 0 |
| [backend/video_generation/agents/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/agents/__init__.py#L1) | 1 |
| [backend/video_generation/agents/board_understanding_agent.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/agents/board_understanding_agent.py#L1) | 303 |
| [backend/video_generation/agents/codegen_agent.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/agents/codegen_agent.py#L1) | 449 |
| [backend/video_generation/agents/document_embedder.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/agents/document_embedder.py#L1) | 166 |
| [backend/video_generation/agents/latex_agents.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/agents/latex_agents.py#L1) | 675 |
| [backend/video_generation/agents/math_validator.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/agents/math_validator.py#L1) | 35 |
| [backend/video_generation/agents/notes_agent.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/agents/notes_agent.py#L1) | 53 |
| [backend/video_generation/agents/renderer_agent.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/agents/renderer_agent.py#L1) | 245 |
| [backend/video_generation/agents/scene_compile_agent.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/agents/scene_compile_agent.py#L1) | 352 |
| [backend/video_generation/agents/story_agent.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/agents/story_agent.py#L1) | 345 |
| [backend/video_generation/agents/storyboard_agent.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/agents/storyboard_agent.py#L1) | 260 |
| [backend/video_generation/agents/teaching_planner_agent.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/agents/teaching_planner_agent.py#L1) | 217 |
| [backend/video_generation/agents/uploader_agent.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/agents/uploader_agent.py#L1) | 82 |
| [backend/video_generation/agents/validator_agent.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/agents/validator_agent.py#L1) | 82 |
| [backend/video_generation/graph.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/graph.py#L1) | 340 |
| [backend/video_generation/models.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/models.py#L1) | 343 |
| [backend/video_generation/scene_templates.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/scene_templates.py#L1) | 596 |
| [backend/video_qa/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_qa/__init__.py) | 0 |
| [backend/video_qa/annotation_handler.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_qa/annotation_handler.py#L1) | 188 |
| [backend/video_qa/handler.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_qa/handler.py#L1) | 73 |
| [backend/video_qa/stitcher.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_qa/stitcher.py#L1) | 42 |
| [backend/workspace/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/__init__.py) | 0 |
| [backend/workspace/artifact_store.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/artifact_store.py#L1) | 52 |
| [backend/workspace/citation_service.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/citation_service.py#L1) | 232 |
| [backend/workspace/pdf_hierarchical_parser.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/pdf_hierarchical_parser.py#L1) | 337 |
| [backend/workspace/qdrant_store.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/qdrant_store.py#L1) | 343 |
| [backend/workspace/subject_ingestion_service.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/subject_ingestion_service.py#L1) | 125 |
| [backend/workspace/subject_search_service.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/subject_search_service.py#L1) | 114 |
| [backend/workspace/subject_vector_store.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/subject_vector_store.py#L1) | 340 |
| [capture_actual_app.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/capture_actual_app.py#L1) | 66 |
| [capture_canvas.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/capture_canvas.py#L1) | 34 |
| [fix_items.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/fix_items.py#L1) | 26 |
| [fix_tests.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/fix_tests.py#L1) | 38 |
| [fix_tests2.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/fix_tests2.py#L1) | 39 |
| [kg_widget.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/kg_widget.py#L1) | 243 |
| [run_design_server.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/run_design_server.py#L1) | 44 |
| [scratch_alter_constraints.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/scratch_alter_constraints.py#L1) | 9 |
| [scratch_append.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/scratch_append.py#L1) | 84 |
| [scratch_decouple.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/scratch_decouple.py#L1) | 77 |
| [scratch_idempotent_3.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/scratch_idempotent_3.py#L1) | 28 |
| [scratch_invariants.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/scratch_invariants.py#L1) | 23 |
| [scratch_make_idempotent.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/scratch_make_idempotent.py#L1) | 30 |
| [scratch_task_1.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/scratch_task_1.py#L1) | 7 |
| [scratch_test_apis.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/scratch_test_apis.py#L1) | 61 |
| [scratch_update_task.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/scratch_update_task.py#L1) | 5 |
| [scripts/subject_brain_diagnostic.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/scripts/subject_brain_diagnostic.py#L1) | 117 |
| [shared/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/shared/__init__.py#L1) | 1 |
| [shared/contracts/__init__.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/shared/contracts/__init__.py#L1) | 1 |
| [shared/contracts/common.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/shared/contracts/common.py#L1) | 48 |
| [shared/contracts/ink.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/shared/contracts/ink.py#L1) | 25 |
| [shared/contracts/reasoning.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/shared/contracts/reasoning.py#L1) | 30 |
| [shared/contracts/recognition.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/shared/contracts/recognition.py#L1) | 70 |
| [shared/contracts/tutoring.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/shared/contracts/tutoring.py#L1) | 33 |
| [tests/conftest.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/conftest.py#L1) | 39 |
| [tests/contracts/test_common_contracts.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/contracts/test_common_contracts.py#L1) | 95 |
| [tests/contracts/test_ink_contracts.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/contracts/test_ink_contracts.py#L1) | 42 |
| [tests/contracts/test_reasoning_contracts.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/contracts/test_reasoning_contracts.py#L1) | 36 |
| [tests/contracts/test_recognition_contracts.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/contracts/test_recognition_contracts.py#L1) | 62 |
| [tests/contracts/test_tutor_contracts.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/contracts/test_tutor_contracts.py#L1) | 30 |
| [tests/integration/test_reasoning_flow.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/integration/test_reasoning_flow.py#L1) | 40 |
| [tests/reasoning/test_math_parser.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/reasoning/test_math_parser.py#L1) | 24 |
| [tests/reasoning/test_math_validator.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/reasoning/test_math_validator.py#L1) | 48 |
| [tests/recognition/test_content_router.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/recognition/test_content_router.py#L1) | 34 |
| [tests/recognition/test_ocr_consolidation.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/recognition/test_ocr_consolidation.py#L1) | 129 |
| [tests/recognition/test_phase2a.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/recognition/test_phase2a.py#L1) | 101 |
| [tests/recognition/test_stroke_grouper.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/recognition/test_stroke_grouper.py#L1) | 55 |
| [tests/test_canvas_collab_e2e.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/test_canvas_collab_e2e.py#L1) | 200 |
| [tests/test_collaboration.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/test_collaboration.py#L1) | 164 |
| [tests/test_graphing_studio.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/test_graphing_studio.py#L1) | 148 |
| [tests/test_interactive_widgets.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/test_interactive_widgets.py#L1) | 272 |
| [tests/test_latex_pipeline.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/test_latex_pipeline.py#L1) | 54 |
| [tests/test_whiteboard_video_foundations.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/tests/test_whiteboard_video_foundations.py#L1) | 62 |


</details>
