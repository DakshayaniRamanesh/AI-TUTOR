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
