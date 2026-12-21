# Stage 4 contract notes for KestrelOS

Source checkpoint for lexical indexing: `68499d4cd0408f98f9865584820e18761818f52c`.
The follow-up structural indexing contract and source are in the same commit
as this section (inspect its Git revision). Direct desktop stays default.
Health, reasoning, actor binding, and API version are unchanged. These routes
are trusted-local loopback only, not an authentication boundary.

## Explicit PDF indexing and graph build

`POST /api/v1/subjects/{subject_id}/resources/{material_id}/index`,
`Content-Type: application/json`, body `{"request_id":"index-plant-1"}`.
Response: existing `ResourceSummary`, with `ingestion_status: "PARTIAL"`
and `chunk_count` equal to committed lexical chunks. An owned managed text
PDF produces real SQLite FTS results with the original material ID, stable
chunk IDs and 1-based page provenance. A plain-text fallback covers pages
the hierarchical parser skipped. The same write stores the observed document
hierarchy and its evidence. Headings can be displayed as concepts; this
indicates a document label, not inferred meaning or tested prerequisites.
All emitted edges describe containment only (`PART_OF`).

Example from the synthetic Plant Energy fixture (IDs assigned by server):

```json
{"request_id":"index-plant-1"}
```

```json
{"id":"<material-id>","subject_id":"<subject-id>","filename":"Plant Energy.pdf","resource_type":"PDF","mime_type":"application/pdf","file_size":1197,"created_at":"2026-12-21T12:00:00","ingestion_status":"PARTIAL","chunk_count":1}
```

`GET /api/v1/subjects/{subject_id}/graph` remains read-only and returns the
existing `GraphSnapshot`. Owned PDF structure is indicated by
`build_state: "PARTIAL"` when such a resource is in the bounded view. A
representative node from the fixture (a subset of response fields):

```json
{"display_name":"Light Reactions","node_type":"CONCEPT","extraction_mode":"OFFLINE_STRUCTURAL","evidence":[{"material_id":"<material-id>","chunk_id":"<chunk-id>","page_number":1}]}
```

Authoritative executable request/response fixtures:
`tests/api/test_owned_indexing.py::test_index_builds_only_evidenced_structure_and_preserves_positions`
and `::test_pdf_index_search_and_retry_preserve_chunk_ids`. No new schema.
Existing download, ownership, index-size, parser availability and FTS schema
errors retain their prior meanings. No text yields `422 OCR_REQUIRED`.
Same request ID replays without rebuilding; a fresh explicit Index/Reindex
can enrich a previously indexed document while retaining the same chunk,
graph and layout identities. No original evidence is removed by reindexing.
If parser drift would replace stored chunk/graph evidence, return
`409 GRAPH_REBUILD_REQUIRED` before any writes commit. Uploading an explicit
replacement under a different filename keeps the old evidence independently
available. No OCR, embeddings, provider initialization or read-time graph
generation occurs. The old PDF index receipt is not treated as authorization
to rerun work; an explicit fresh Index/Reindex is required for new graph rows.

## Recoverable subject deletion and indexed PDF cleanup

`DELETE /api/v1/subjects/{subject_id}` with `{"request_id":"delete-subject-1"}`
still returns 204 for success. It now quarantines the subject rather than
deleting the only copies of notebook JSON/index entries, history, receipts,
jobs, material artifacts, graph, or vector data. Those stores retain their
original identities and contents. Owned lists, search, graph and notebook
navigation no longer expose the subject; new scoped tutor/media work is
rejected. Approved in-progress/unresolved tutor or media work prevents
quarantine (`409 DELETION_BLOCKED_BY_WORK`). This is not permanent erasure
or a claim that bytes were purged; recovered content uses the original IDs.

Explicit recovery (local operator API, no new view):
`POST /api/v1/subjects/{subject_id}/restore` with
`{"request_id":"restore-subject-1","deletion_request_id":"delete-subject-1"}`
returns 204. A different/older deletion cannot unquarantine a newer
generation; it receives `409 ARCHIVE_CHANGED`. Same-request replays report
the original operation without mutating newer state. Old permanently
deleted subjects from pre-quarantine versions cannot be reconstructed.
The restore route does not accept filenames or arbitrary filesystem paths.

Owned lexical-only PDF deletion keeps the existing DELETE route and request
shape. A transaction removes the material, its FTS-covered chunks and its
graph evidence; shared nodes/edges with remaining evidence survive, while
orphaned generated structure and its positions are cleaned. The receipt
records the exact server-managed filename and byte digest. If the file
cannot be removed, the response is `409 RESOURCE_CLEANUP_PENDING`; repeat
the same request ID after fixing the file condition. A replacement with
different bytes is never removed. No API undelete for individual permanently
deleted files. Restore individual resources from a reviewed backup if needed.
Unmanaged/legacy artifacts and derivatives of unknown vector provenance keep
their explicit restriction; this operation never guesses their source paths
or initializes a vector provider. Active/uncertain jobs remain protected.

Apply additive `e6f7a8b9c0d1` explicitly before using owned mode. New owned
launches verify the schema and do not migrate it automatically. The migration
cannot downgrade while subjects are quarantined. The legacy direct bootstrap
path remains unchanged. Executable fixtures:
`tests/api/test_owned_subjects.py`,
`tests/api/test_owned_indexing.py::test_indexed_delete_removes_only_mine_and_can_retry_file_cleanup`,
and `tests/api/test_owned_resources.py`. The independently tested indexing
checkpoint preceding this slice was `621156f6a31ec9d0ea18164e6c1226d3b1384c5a`.

## Safe tutor continuation

Additive `POST /api/v1/tutor/continue` takes the exact journaled tutor request
(the same payload and identity as status and abandonment). It can only
continue a current-version abandoned OUTCOME_UNCERTAIN attempt whose
original receipt, fingerprint and intent fence remain intact. A success
returns `{"request_id":"r","notebook_id":"n","session_id":"s","attempt_id":"old","continuation_attempt_id":"new"}`; repeating the exact call
returns the same attempt. Never submit work by calling it. Concurrent work,
a changed fingerprint, a foreign scope, and legacy PENDING cannot safely
continue through this route. An archived subject is not reopened by it.
`POST /api/v1/tutor/status` may return `state: "UNRESOLVED"` with
`error_code: "LEGACY_REQUEST_UNCERTAIN"` for old PENDING receipts. It is
not a failure, proof of non-execution, or automatic permission to retry.

Authoritative fixture: `tests/api/test_tutor_abandonment.py`. Original
independent source commit `bda5949d36171cd8c02dcaf6989d318156f88b78`;
the integrated checkpoint also checks subject quarantine and native
dispatch. Existing Ask, Explain and reasoning contracts remain unchanged.

## LaTeX/compile restart and explicit cancellation

Public media submission and artifact contracts are unchanged. The scoped
journal tables are desktop implementation details, not a Kotlin dependency.
A restarted client should recover its original request/job identity from
its own durable journal and check the existing GET status/request routes;
it must never issue a replacement POST merely because it restarted. Missing,
completed, failed, cancelled, uncertain and acknowledged outcomes remain
distinct. Match actor/endpoint, notebook and draft/board revision before
applying a result. The existing `POST /api/v1/media/jobs/{job_id}/cancel`
route returns verified job status; `CANCEL_REQUESTED` is not confirmation
of cancellation. Explicit compile cancellation uses the original journal
alias and does not guess a job ID or fall back to another target. Closing a
window detaches the client and is not a remote cancellation.

Verified behavior is represented by `tests/api/test_latex_restart.py`, with
the original independent source `2a1dfa27762ac9d6e5bceff6ea8744d68d418861`.
Native compiler/cancel evidence uses the guarded synthetic launch scripts.
No new provider, renderer, OCR or generation contract was enabled.

## Verified local legacy indexed-resource cleanup

The existing owned DELETE endpoint and request body are unchanged. A supported
legacy artifact uses the exact original desktop filename
`materials/<subject-id>_<filename>` under the configured root, is not shared
by another material row, and matches the stored size and SHA-256. The original
embedded Qdrant collection must resolve to the same root. Each selected point
must match the exact subject, material, chunk and chunk digest. READY items
must have full chunk coverage. Remote, alternate, relocated, ambiguous and
unverified stores are never inferred, contacted or silently cleaned.

**Operational opt-in:** leave `KESTREL_LEGACY_LOCAL_CLEANUP` unset by default.
A local operator may set it to `exclusive` only for the original, verified
single-collection embedded store and matching artifact directory after taking
a backup and stopping all other applications or workers that write either
location. The historical schema does not record every past index target; this
setting explicitly attests that the current local store is the original one
and no other target needs cleanup. Checking placement and entries adds proof;
it cannot prove that an old remote index never existed. The new path cannot
be enabled by a request body. No server or hot backup configuration was changed.

No remote vector store or semantic provider API is involved. SQLite lexical and
material-linked graph evidence is removed in the same transaction that records
the pending plan. Shared evidence and graph nodes survive; generated legacy
resource nodes without remaining links are removed. Verified local vector IDs
then disappear, and only the original unchanged artifact is unlinked. A
lost reply or interruption after the SQL commit retriggers only that original
plan. Unknown ownership before any deletion produces
`409 LEGACY_OWNERSHIP_UNVERIFIED`. Interrupted cleanup returns
`409 RESOURCE_CLEANUP_PENDING`; retry the same request ID or use the new
desktop Options menu after resolving the issue. A different file generation,
reshuffled points, or mismatched index files are not removed during retry.
Completed requests do not touch storage again. There is no new application
migration, sync, or remote deletion capability. The legacy direct path is unchanged.

Executable fixtures: `tests/api/test_owned_legacy_cleanup.py` and
`scripts/run_stage4_desktop_acceptance.py --owned-loopback --legacy-resource-fixture`.
Previous source checkpoint: `0cbb5adf6c459650f5af6c4d033cf0fd31c638d4`.
