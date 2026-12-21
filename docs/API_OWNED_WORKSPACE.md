# Stage 4: owned workspace inventory and subject checkpoint

Starting ref: `rashad2` at `60ba02d67323d4aa38cf337fb1e5816499d207ed`.
The fetched branch matched the clean, isolated Windows checkout. No applicable
repository AGENTS file was found. The default stateless API remains unchanged.

| Feature | Existing desktop operations | Existing implementation | Needed API boundary | Existing coverage |
| --- | --- | --- | --- | --- |
| Subjects | Open list/cards; filter locally by name; create; load detail; delete after confirmation. No rename control. | `SubjectsListView`, `SubjectDetailView`, `database_ops`, canonical Subject ORM | Actor-owned list/detail/create, guarded delete; later assemble portable nested detail | Persistence compatibility and graph lifecycle; new owner/receipt/Qt checks |
| Materials | List/filter, choose PDF/JPEG/PNG, copy, open PDF or image, retry indexing, delete; notebooks/videos are separate actions | `SubjectDetailView`, `IngestionWorker`, canonical `MaterialRepository` and `SubjectIngestionService` | List/read/upload/download, conservative delete; report ingestion separately, no OCR/embeddings | `test_material_graph_lifecycle`, `test_retrieval_boundaries` |
| Search | Resource list text filter is local UI; tutor context uses subject retrieval | `ContextBuilder`, `SubjectSearchService` | Owned lexical search and portable evidence; keep vector state honest | `test_retrieval_boundaries`, tutor citation tests |
| Graph | Subject card map, global graph view, layout handling | `GraphQueryService` and graph layout service | Actor-scoped snapshots/layout. Existing subject GET-like method seeds nodes; do not blindly expose that side effect. | Graph contract/orphan/material lifecycle tests |
| History | Tutor reads recent reasoning by attempt; no standalone history editor observed in the inspected workspace views | `MemoryRepository.get_recent_steps`, learning records and validation events | Owned paginated reads; don't invent mutations or a new screen | `test_history_safety`, characterization/reasoning-flow fixtures |

Order: subjects, then portable resources, then lexical retrieval, graph,
and history. Commit only verified slices. Durable media and Kotlin are excluded.

## Subject slice

Launch a separate trusted-local workspace process against an explicitly
migrated **disposable** SQLite database under an absolute `KESTREL_DATA_ROOT`.
Set `KESTREL_API_ACTOR_ID` to an existing local actor. No startup seeding or
migration. This is not remote authentication.

```text
python -m uvicorn backend.api.local_workspace:create_local_workspace_app --factory --host 127.0.0.1 --port 8766 --no-proxy-headers
```

- `GET /api/v1/subjects?limit=50&after=...`: owned summary rows, deterministic
  ID keyset, 1–100 per page. IDs are cursor tie-breakers and not timestamps.
- `GET /api/v1/subjects/{id}`: owned summary with counts and dates, not files
  or ORM records. Missing and foreign records both return 404.
- `POST /api/v1/subjects`: `{request_id, name}`; the server assigns actor and
  ID. IDs are actor-scoped for mutation retries, not globally reserved names.
- `DELETE /api/v1/subjects/{id}`: `{request_id}`; only empty subjects can be
  deleted. Notebooks, materials, videos, history, chunks or graph/layout
  records block deletion. No file or index cleanup is disguised as success.
  Direct legacy deletion spans SQL plus notebook JSON/index cleanup and is
  not equivalent to this endpoint.

Create/delete receipt and SQL write commit in the same transaction.
A lost reply can be retried with the same ID; changed payload conflicts.
The new additive migration is `c4d5e6f7a8b9`; downgrade cannot discard
the request receipts, so review a suitable backup rather than dropping
them. No real store was touched.

Set `KESTREL_WORKSPACE_TRANSPORT=local-api` and optionally
`KESTREL_WORKSPACE_API_PORT=8766` in the desktop environment. The existing
subject list and New Subject dialog use off-thread API calls, with unchanged
cards and a durable same-name retry journal. The default remains direct.
Subject detail/nested views and populated deletion are not integrated here.

Observed on Windows Python 3.12: eight subject tests passed, including
concurrent/restarted requests, rollback, actor isolation and the existing
offscreen subject dialog/card flow. APIs were tested in-process using
synthetic SQLite, not real user data or a paid provider.

```text
python scripts/run_stage4_offline.py -q --confcutdir=tests/api tests/api/test_owned_subjects.py
```


## Resource checkpoint

Install `backend/requirements-local-workspace.txt`. On the same local
workspace composition, `GET /api/v1/subjects/{sid}/resources` pages owned
metadata (1–100 items, stable ID cursor). Append `/{id}` for metadata or
`/{id}/content` for bounded download. All paths are subject scoped. Legacy
metadata can be listed, but this API will not open arbitrary legacy paths.
Public responses contain IDs, display metadata, type, size and ingestion
state, not server paths. Downloads read at most 20 MiB and check stored SHA.

Upload via `POST /api/v1/subjects/{sid}/resources`, with an
`Idempotency-Key` and one multipart field named `file`. Ownership is checked
before staging. The server caps streamed multipart bytes, validates PDF,
JPEG and PNG content and writes only to `workspace-materials` under the
explicit root. Names are display metadata; the storage leaf is generated.
An upload validates and stores bytes only: it returns **STORED**, zero starting
chunks and no search-ready claim. Neither ingestion nor paid models run. Same
ID and payload replays; same name and exact content reuses the existing
artifact; a different file under an existing name conflicts.

`DELETE /api/v1/subjects/{sid}/resources/{id}` with a JSON request ID is
allowed only for API-managed, unindexed, non-derived artifacts. Indexed or
derived files are not deleted through this route; chunks/evidence are not
silently discarded, and legacy vector/graph cleanup is not run. A failed file
cleanup after SQL deletion returns `RESOURCE_CLEANUP_PENDING` and can be
retried using the original deletion ID. An upload error rolls back SQL and
cleans the provably unreferenced file; if cleanup cannot be proved or fails,
inert staging/orphan bytes may require operator review. They are never served
without a committed resource row.

Opt-in desktop subject detail and material list, file picker, PDF/image open
and safe deletion use the same API. It keeps the existing view and shows
stored-but-not-indexed status instead of starting an ingestion worker. The
media, notebook and graph controls still use their existing paths. Default
desktop mode is unchanged. Both frontend mutation journals retain the
original operation when the HTTP result is ambiguous.

```text
python scripts/run_stage4_offline.py -q --confcutdir=tests/api tests/api/test_owned_subjects.py tests/api/test_owned_resources.py
python scripts/smoke_owned_workspace.py
```

Observed: 22 focused tests passed (14 resource, 8 subject), including
offscreen PDF picker/viewer action and same-request recovery after a
controlled file-lock failure. The real localhost smoke used the actual desktop
client and freshly migrated synthetic SQLite to create a subject and upload,
list, download and delete a PDF. In-process ASGI covers failure fixtures.
No live provider, indexing service, real file, or interactive visual comparison
was used.


## Owned lexical search checkpoint

### Explicit local PDF indexing (subsequent checkpoint)

`POST /api/v1/subjects/{sid}/resources/{id}/index` accepts `{request_id}`.
It checks ownership and managed artifact integrity, reuses the local
PdfHierarchicalParser and atomically replaces lexical chunks, material
readiness and the request receipt. Canonical migrated FTS triggers are
required; the route never installs or migrates a schema. Text PDFs are bounded
to 200 pages, 4000 extracted chunks and two million extracted characters.
The parser's own extraction memory/time is not a process isolation boundary;
this remains a trusted local API. PyMuPDF is required in the workspace runtime.

Successful lexical indexing reports PARTIAL (semantic search unavailable).
Images or PDFs without extractable text return OCR_REQUIRED without claiming
readiness. Existing graph evidence returns GRAPH_REBUILD_REQUIRED rather than
being destroyed. Upload itself remains a distinct STORED operation. Use the
existing Index action for stored PDFs in opt-in desktop mode. Default direct
ingestion is unchanged. This is not full OCR/vector/graph ingestion parity.

Failed extraction does not replace previous chunks. Valid request retries
return existing metadata, with stable content-derived chunk IDs. No embedding,
recognition or semantic-provider client is initialized by this route.

`POST /api/v1/subjects/{sid}/search` accepts JSON with `query` (1–600
characters), optional `material_id`, `limit` (1–25, default 10) and `mode`
(default lexical). Subject ownership and any material relationship are checked
before retrieval. The canonical title-plus-FTS ranking is reused; the FTS
branch verifies current chunk and material relationships and ignores stale
index text. Results include stable chunk, material, title, page, chapter,
section and a bounded snippet. The connection is read-only for this endpoint.

Hybrid requests report the lexical result and unavailable vectors explicitly.
Vector-only and missing lexical index return distinct operational 503 errors.
No provider or embedding client is initialized. The desktop filename filter
was not replaced with full-text search: it is a different existing control.
The existing opt-in tutor still uses canonical retrieval; no new search
screen was added.

Observed: three owned search tests and 15 existing retrieval, material and
tutor tests passed; actual loopback returned the seeded lexical chunk and
page from migrated disposable SQLite. The synthetic index contained a stale
row, a missing row, and foreign evidence to verify exclusion.

```text
python scripts/run_stage4_offline.py -q --confcutdir=tests/api tests/api/test_owned_search.py
python scripts/run_stage4_offline.py -q tests/integration/test_retrieval_boundaries.py tests/integration/test_material_graph_lifecycle.py tests/integration/test_a1_tutor_characterization.py
python scripts/smoke_owned_workspace.py
```


## Owned graph checkpoint

- `GET /api/v1/subjects/{sid}/graph`: owner-checked subject snapshot (up to
  100 nodes and 300 edges). Unlike the legacy direct read, this does not seed
  concepts or invoke extraction when a graph is empty.
- `GET /api/v1/graph`: global desktop view restricted to the configured
  actor's subjects and nodes. The old shared global layout has no actor
  ownership; it is deliberately not exposed.
- `PUT /api/v1/subjects/{sid}/graph/layout/{node_id}`: `{request_id,x,y}`,
  finite coordinates within ±1,000,000. Checks the node relationship, uses
  the canonical subject layout writer, and records the absolute position and
  idempotency receipt in one transaction. The existing layout is last-write,
  with no graph-version conflict contract beyond request-ID mismatch.
  No node/edge editing or global layout writes were added.

Node and edge identities remain canonical. Edges cannot link excluded nodes.
Evidence is checked against the owned material/chunk relationship; current
chunk page and excerpt are returned. Evidence counts reflect verified rows
(up to 12 items are displayed per entity). Opt-in subject/global canvases
render the same graph DTO/view and subject drag events use the owned API;
default direct mode remains unchanged. A not-built graph can legitimately be
empty in opt-in mode.

Observed: 18 graph/resource tests and six isolated graph regressions passed.
The localhost smoke checked owned subject/global snapshots and a real subject
drag-position write to migrated synthetic SQLite. The existing graph canvas
dispatch was also checked offscreen, without visual comparison.

```text
python scripts/run_stage4_offline.py -q --confcutdir=tests/api tests/api/test_owned_graph.py tests/api/test_owned_resources.py
python scripts/run_stage4_offline.py -q tests/test_graph_contracts.py tests/test_graph_orphan_resilience.py
python scripts/smoke_owned_workspace.py
```


## Owned learning history checkpoint

All endpoints are GET. Start at `/api/v1/notebooks/{id}/learning-sessions`
to list the configured actor's sessions. Append `/{session_id}/attempts` to
list attempts and `/{attempt_id}/steps` to read reasoning records. The
attempt also exposes `/tutor-receipts`; append `/{step_id}/anchors` or
`/{step_id}/validations` to the steps route for paged child records. Page
size is 1–100. Steps order by sequence and ID; copy both cursor fields into
`after_sequence` and `after_id`. The other lists use `after` with their
returned ID cursor.

Subject-owned notebooks require the persisted subject owner. Blank notebooks
have no independent owner field, so only an actor's persisted, consistently
scoped learning sessions make that notebook visible to history. Each nested
route rechecks notebook/session/attempt/step identity. Foreign, inconsistent
and missing scopes share the 404 response. Completed and abandoned attempts
can be read but are not reopened or changed.

The API keeps stored math verdicts, revision and replacement links, anchors
and validation event identities. Links to steps in other attempts and anchors
from other notebooks are not exposed. Durable tutor receipt records carry
the stored request ID and a step link only if the canonical deterministic step
ID actually exists. Verified citation IDs/page numbers are retained; removed
and foreign references and raw provider/internal diagnostics aren't returned.
Legacy direct steps without API receipts gain no fabricated request identity.

No new desktop history screen was added. The existing Version History panel
is a Git/board timeline, not a learning-history consumer. The tutor's actual
history consumption already stays in the canonical backend for both transports.

```text
python scripts/run_stage4_offline.py -q --confcutdir=tests/api tests/api/test_owned_history.py
python scripts/run_stage4_offline.py -q --confcutdir=tests/api tests/api
python scripts/run_stage4_offline.py -q --confcutdir=tests/reasoning tests/reasoning tests/contracts
python scripts/run_stage4_offline.py -q tests/integration/test_persistence_foundation.py tests/integration/test_persistence_compatibility.py tests/integration/test_material_graph_lifecycle.py tests/integration/test_retrieval_boundaries.py tests/integration/test_history_safety.py tests/integration/test_desktop_service_workers.py tests/integration/test_desktop_guidance_dispatch.py
python scripts/smoke_owned_workspace.py
```

Final observed results: 132 API tests, 33 integration/offscreen tests, and 70 reasoning/contract tests passed. Two existing mathematical expected failures remain. Six graph-contract/orphan checks passed separately. The real localhost smoke passed for subjects, resources, lexical search, graph reads/layout, and learning history.

Tests use disposable Windows Python 3.12 SQLite fixtures, in-process ASGI,
offscreen Qt, and explicitly scoped real loopback. The offline harness
clears inherited credentials and blocks providers. No interactive comparison,
live extraction, real data migration, cloud service, or deployment occurred.
Stage 4 is still open: durable media and final acceptance remain, along with
destructive/offline scope boundaries documented above.
