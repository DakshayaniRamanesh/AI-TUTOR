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
