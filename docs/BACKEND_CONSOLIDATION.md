# Canonical backend consolidation — local verification

This change keeps the Qt desktop as a client of canonical Python services. It does not add HTTP transport, authentication, cloud deployment, Kotlin or database schema revisions.

## Ownership and compatibility

| Responsibility | Canonical owner |
|---|---|
| Mathematical parser/validator and rule-based math speech | `backend/domain/reasoning` |
| Context assembly | `backend/application/context` |
| Tutor policy and legacy tutor bridge | `backend/application/tutoring` |
| Graph query, reconciliation, extraction and layout persistence | `backend/application/knowledge` |
| Recognition contracts/routing/grouping/vision orchestration | `backend/application/recognition` |
| Local STEM service functions | `backend/application/reasoning` |
| ORM registry, sessions, memory/material repositories and explicit notebook recovery | `backend/infrastructure/persistence` |
| Subject lexical/vector retrieval and verified embeddings | `backend/infrastructure/retrieval` |
| Existing AI client/config, handwriting and document-image OCR adapters | `backend/infrastructure/providers` |
| Qt input, rasterization, graphics, voice playback and thread scheduling | Desktop `app` adapters |

Existing desktop import paths remain compatibility aliases to the canonical modules. The STEM compatibility path delegates service attributes and lazily resolves its desktop worker. The established shared transport contracts and math verdict algorithms are unchanged. The narration planner reuses the pure speech class, so tutor imports no longer load media pipelines.

Ordinary import and an injected-context tutor calculation are tested with imports from `app`, PyQt6, Matplotlib, Manim and the LaTeX media pipeline prohibited. Plot rendering imports the Agg renderer only when requested. Migrated service packages have no direct app imports. Some legacy media/deployment code outside these slices still exists; this is not a claim that every file in backend is now free of desktop dependencies.

## Intentional behavior repairs

Notebook reconciliation is explicit maintenance, not a launch-time migration. `NotebookRecovery(root=..., session_factory=...).inspect()` inventories missing board/index/SQL projections. `repair_missing(id)` inserts missing index and SQL metadata only from a healthy primary board with matching identity and known subject. It never overwrites conflicting metadata, deletes a board, guesses ownership or silently promotes an older backup. Restore backups separately first. Stop notebook writers during maintenance. This is retryable repair, not a cross-store ACID transaction or automatic repair of every interrupted creation/deletion.

MemoryRepository serializes SQLite reasoning appends with BEGIN IMMEDIATE, uses MAX(sequence)+1, checks ancestry belongs to the same attempt and retains newer group revisions as new records linked to the prior revision. Request IDs yield stable step identities; content/anchor/ancestry conflicts are rejected. Repeated identical validation events are deduplicated. Tutor retries use the original sequence boundary so later work does not change the verdict for the original request. Stable group/revision IDs support legacy bridge retries; bridge requests without a group receive new request IDs. These concurrency guarantees were exercised with SQLite, not a production remote database.

The legacy tutor bridge now carries group/revision and one scene-coordinate anchor into context/history. Multiple anchors, non-scene coordinates or a nonnumeric canvas revision are not silently discarded: unsupported bridge inputs raise an error and require the explicit context API. Invalid math feedback preserves request trace fields and remains UNKNOWN.

Subject retrieval applies subject/content filters on every search branch. Vector candidates must resolve to current SQL chunks; text/page/material provenance comes from SQL. Missing credentials and embedding failures are reported as unavailable, never replaced by pseudo vectors in the subject store. Embedding dimensions and finite values are checked. Temporary fallback stores do not produce a persistent semantic-ready status. Lexical results remain available and diagnostics identify lexical-only retrieval. Older standalone media RAG implementations outside the subject store were not redesigned by this change.

Material chunk replacement validates subject ownership and drops derived evidence before replacing referenced chunks transactionally. Ingestion uses injected SQL/parser/image/vector/semantic adapters. Offline vectors produce PARTIAL with lexical chunks retained. Provider-backed image transcription and semantic graph generation were tested only with explicit fixtures or disabled providers, never as live accuracy evidence.

The unused legacy OCR placeholder now fails explicitly rather than returning a fixed equation. MainWindow dispatches to desktop TutorWorker/TutorAskWorker classes; their request snapshots are detached, cancellation suppresses late results and registered-request checks reject cancelled channels even within the same notebook. Recognition workers also snapshot requests and suppress interrupted results. Closing defers destruction while owned QThreads are running. Cancellation is cooperative: it does not undo already committed work or forcibly kill an in-flight provider operation.

## Verification and remaining gates

The final focused run recorded 174 passed, two strict expected failures for known mathematical limitations, and 255 warnings. Four schema-destructive graph tests passed separately. Five worker/lifecycle tests passed, and the final run includes those cases. This is not the full repository suite.

Eight external offscreen Qt checks passed, including save/reopen, synthetic corruption/explicit recovery/resave, UNKNOWN → INVALID → VALID tutor feedback, and real stroke rasterization → injected OCR transcription → anchored feedback with persisted group/revision identity. OCR is mocked in that pipeline; no paid call was made. UI construction, layout methods and styles remain unchanged by source comparison; this is not exhaustive pixel/physical-device certification.

No schema revision, real-data migration, dependency installation, commit/push or deployment occurred. External test runners removed credential-like environment variables, disabled dotenv and blocked Python socket connections. All exercised recovery/migration fixtures were disposable/synthetic. Socket guarding is process-level protection, not an OS firewall guarantee.

Remaining gates before production include live provider/OCR/embedding interoperability and accuracy, physical desktop/tablet behavior, complete visual parity, long-running workers/provider interruption, full media/deployment transport consistency, owner/authentication checks before exposing remote data, and agreed handling of ambiguous storage conflicts. Common versioned APIs must be established before a Kotlin client depends on them. No bug-free or production-ready claim follows from local tests.
