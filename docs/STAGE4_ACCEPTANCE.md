# Kestrel Stage 4 acceptance

**Exit decision: Stage 4 passed for the verified local scope.** Legacy
indexed-resource deletion and interrupted retry are now verified with
historical-layout synthetic fixtures. Rows with unverified file or index
ownership are intentionally blocked, not reported as cleaned up. New offline
lesson, handwriting recognition, and Markdown generation remain excluded.
Existing provider paths were not replaced or exercised. Injected generation
verifies transport only.

| Required area | Current result |
| --- | --- |
| Owned PDF indexing | Real parser and FTS verified with stable material/chunk/page citations, repeat, and interrupted writes; native Index verified. Image/scanned OCR remains explicitly excluded. |
| Missing graph structure | Explicit, evidence-backed PDF structure and containment persisted; graph reads stay read-only. Native graph drag saved pinned coordinates and reopened. No fabricated semantic/prerequisite links. |
| Populated subject and indexed-resource deletion | Native populated-subject quarantine, managed indexed-PDF deletion, and verified local legacy deletion/retry passed. Restore is tied to the exact deletion receipt. Unverified vector or path ownership remains protected. |
| Uncertain tutor recovery | Native Check Step and Auto Check passed in direct and opt-in transport using fixed recognition. Native continuation preserves the original receipt and history. Old PENDING without execution evidence stays quarantined under the documented conservative policy. |
| LaTeX/compile restoration | Native process restart recovered a real compiled PDF without a replacement submission. Native cancel reached CANCELLED; subsequent reopen preserved that draft, and newer edits cleared the old preview. |

Final guarded Windows regression commands and observed results:

```powershell
python -B scripts/run_stage4_offline.py -q --disable-warnings --tb=short --confcutdir=tests/api tests/api app/tests/test_theme_and_latex_editor.py backend/tests/test_latex_parser.py
python -B scripts/run_stage4_offline.py -q --disable-warnings --tb=short tests/integration
python -B scripts/run_stage4_offline.py -q --disable-warnings --tb=short --confcutdir=tests/reasoning tests/reasoning tests/contracts
python -B scripts/run_stage4_offline.py -q --disable-warnings --tb=short tests/test_graph_contracts.py tests/test_graph_orphan_resilience.py
```

Observed: 195 API/editor/parser, 92 integration, 70 reasoning/contracts and
6 isolated graph passes. The two existing strict expected failures remain:
false numeric equations can compare equal, and simplification may drop domain
exclusions. The final tutor, owned workspace and owned media localhost smoke
scripts all exited 0. The real fixed FFmpeg/Tectonic `--widgets` smoke and
`--cold-restart-smoke` also exited 0: H.264 58,059 bytes, decoded 320×180 at
24 fps for 2 s, no audio; PDF 4,394 bytes, one page and expected text.
The integrated rerun reopened an actual notebook in a fresh Qt process and
found no toolbar controls crossing at 1280×800 or 900×600. The geometry
smoke is offscreen, not native evidence.

Fresh 1280×800 native visual comparison on the same Windows desktop:
exact baseline `6ea2bdf2df9d82fd61754ed4c023ffd307b421ce` and final candidate
showed the same light/dark canvas, toolbar and existing mixed-theme chrome.
The recovered editor is an intentional extra tab, not a redesign. Its
existing split editor/vector preview was checked in both themes, including
clearance of a compiled preview and toolbar shortcut when the draft changed.
Historic baseline comparison below additionally covers Home, Subjects and
the populated Standalone list. No claim of pixel equality, independent
Windows scaling measurement, or provider-dependent media generation.

## Verified legacy indexed-resource cleanup

The fixture uses the historical desktop path `materials/<subject>_<filename>`,
migrated SQLite/FTS, and an actual embedded Qdrant collection. The guarded
Windows UI deleted one synthetic indexed PDF while a separate process held
that exact file open. The app reported pending cleanup; the original SQL
receipt and desktop retry identity survived. After releasing the handle,
**Options → Retry pending resource deletion** completed the original request.
The list then showed no resources; inspection confirmed the file, chunk,
FTS entry and vector point were gone and the original receipt was complete.
Only synthetic data was used. Reproducing this UI uses
`scripts/run_stage4_desktop_acceptance.py --owned-loopback --legacy-resource-fixture`.

The offline legacy suite also verifies a connected shared graph node survives,
only the matching vector point is deleted, restart can reuse the same request,
and foreign vectors, stale FTS triggers, changed/replaced files, unknown stores,
and subsequent point reassignment fail closed. The final Windows rerun passed
206 API/editor/parser tests, 92 integration tests, 70 reasoning/contract
tests (2 existing expected failures), and 6 isolated graph tests. A
separate focused legacy/indexing/resource run passed 33 tests. Opt in only when the original
embedded index and legacy artifact root can be established and other writers
are stopped. The [contract notes](STAGE4_CONTRACT_CHANGES.md) detail the proof
boundary and retry semantics. A separate legacy tutor record without execution
evidence still cannot be inferred complete or safe to re-run.

## Native media restart and cancellation checkpoint

The owned desktop journals only jobs with a provable actor, endpoint,
saved board and draft identity. A fresh process can reattach to the original
job automatically when its notebook is reopened, without a POST, recompilation,
or overwriting an old export destination. Newer edits clear the prior owned
preview and cannot receive an earlier result. Legacy entries without persisted
revision/draft proof can use existing explicit same-intent reconciliation but
are never guessed or automatically applied.

Guarded Windows native exercised the actual LaTeX source editor, a separate
localhost-only compiler, and the unchanged preview widgets: the original
job was accepted and still waiting when the first client exited before it
received a result. Real cached Tectonic compiled a 4,394-byte, one-page PDF.
A freshly launched desktop reopened the same board and displayed the
original source and real PDF text via GET of the same job/artifact; the server
log showed one submission and one actual compiler invocation. A separate
native job was cancelled through the editor while it was held at the
synthetic before-compiler gate. The server confirmed cancellation, the native
editor displayed it, and no second compiler invocation was made. Both cases
used only fixed reviewed TeX, no credentials, no paid services, and no live
handwriting or lesson/Markdown generation.

## Tutor continuation and native dispatch checkpoint

On the guarded Windows candidate, the existing pen/Feather action sent
Check Step, and the existing overflow menu exposed a default-off Auto Check
toggle. Two separate fresh instances used fixed synthetic recognition only;
the real desktop dispatch, worker, validation and persistence ran in both.
Direct and opt-in returned UNKNOWN for the first fixture and VALID for the
equivalent next step. The opt-in service had CHECK_STEP and AUTO_CHECK
receipts; direct wrote the same two reasoning steps with no API receipts.

Native `/abandon-tutor` recovered a controlled interrupted opt-in operation:
the fixture staged the original request as RUNNING without a handler holding
the execution lock. The desktop showed “Earlier work may have occurred” and
a fresh attempt was ready. Read-only inspection found the original RUNNING
receipt preserved with OUTCOME_UNCERTAIN, two original reasoning steps,
exactly one fresh empty IN_PROGRESS attempt, and no pending journal. The
preceding native checkpoint tested already-completed and never-delivered
cases; automated fixtures independently exercised partial writes, late
delivery, current lock, changed payload and a lost continuation response.
Legacy PENDING without execution evidence remains blocked, with an explicit
conservative policy, not a forced clearance.

Guarded focused tutor, recovery, transport and guidance: 44 passed.
No live handwriting recognition, provider traffic or user data was used.

## Recoverable deletion checkpoint

Guarded Windows native: used the existing Resources confirmation to delete
an indexed synthetic PDF, then the existing Options confirmation to remove
a subject containing a synthetic notebook. The PDF disappeared; SQLite
confirmed its lexical/FTS rows and managed file were removed. The subject
left the desktop list, with its original notebook metadata and JSON intact.
The real localhost restore endpoint returned 204 for the exact deletion
receipt. No real files or learning data were used.

Focused guarded suite: 58 passed across owned subject, resource, indexing,
graph and media tests plus migration/persistence foundation. It covered
shared graph evidence, interrupted cleanup replay, active media/tutor
fencing, old receipt replays, and explicit migration of synthetic older data.
Previously unmapped legacy indexed files remain protected; deletion is exact
for managed lexical PDFs and subject deletion is an explicitly recoverable
quarantine, not secure erasure. See [contract notes](STAGE4_CONTRACT_CHANGES.md).

## Explicit PDF indexing and graph build checkpoint

Starting source: `68499d4cd0408f98f9865584820e18761818f52c`. The explicit
owned Index/Reindex action now atomically commits real lexical chunks, FTS
updates, observed PDF hierarchy and an idempotency receipt. It preserves
existing evidence and pinned layout on a retry; parser drift that would
replace evidence rolls back, with explicit replacement-resource guidance.
There is no new model or provider. See [contract notes](STAGE4_CONTRACT_CHANGES.md).

Guarded native Windows at 1280×800 reproduced a real indexing failure:
the parser's Unicode console message raised under redirected CP1252 output.
The parser now closes the document safely and logs an ASCII summary without
the document title. After relaunch, the native resource changed from
`STORED` to “Search ready”; the graph displayed actual PDF headings. A
separate native fixture showed that the existing mouse-press drill-down
consumed graph dragging. Moving click navigation to mouse release preserved
click-to-inspect and let a real drag persist the original Plant Energy node
with pinned scene coordinates (238.9077, -73.5719). The subject and graph
reopened; recentering makes screen pixels differ from scene coordinates.
No real learning data was touched.

Windows regressions (isolated Python + `scripts/run_stage4_offline.py`):
`-q --disable-warnings --confcutdir=tests/api tests/api tests/integration/test_retrieval_boundaries.py tests/integration/test_material_graph_lifecycle.py`
passed 173 after the parser fix;
`-q --disable-warnings --confcutdir=tests/api tests/api/test_owned_graph.py::test_graph_canvas_drag_reaches_item_and_click_still_drills_down`
passed separately. Tests cover real local PDF and FTS, scoped graph evidence,
idempotent reindex, fail-before-commit rollback, parser drift, stable drag
coordinates and click dispatch. Stage 4 remains open for deletion, tutor
uncertainty, media restore and the remaining native checks.

## Required parity work before Kotlin (owner decision at previous checkpoint)

The owner declined carrying the five outstanding limits into Kotlin. They
are required work, not accepted exclusions: owned resource indexing,
populated/indexed deletion, missing graph construction, safe resolution of
uncertain/legacy tutor operations, and automatic LaTeX/compile restoration.
The remaining native Check Step/Auto Check, graph drag/reopen and media
cancel/reconnect acceptance gates also remain open. Stage 5 has not started.

First implementation checkpoint: an explicit owned text-PDF indexing route
now uses the existing local hierarchical parser and canonical SQLite FTS
triggers. The existing resource Retry control becomes Index for stored PDFs;
no new screen or styling is introduced. It runs in the workspace worker.
This is lexical indexing only, not embeddings or OCR. Images and PDFs with
no extractable chunks report OCR_REQUIRED and retain STORED status. Existing
graph-derived resources still require coordinated reindexing, rather than
silently discarding evidence. No other outstanding feature is closed by it.

New verification in the existing isolated Python 3.12 environment:

```text
python -B scripts/run_stage4_offline.py -q --confcutdir=tests/api tests/api/test_owned_indexing.py
python -B scripts/run_stage4_offline.py -q --confcutdir=tests/api tests/api tests/integration/test_retrieval_boundaries.py tests/integration/test_material_graph_lifecycle.py
```

Observed: four new indexing cases passed; the combined run passed 170 tests
(1897 warnings, 28.81 seconds). Actual local PDF parsing and canonical FTS
search were exercised with synthetic documents and migrated-schema fixtures.
The tests verify page/chunk provenance, stable reindex identities, ownership,
request conflicts, OCR-required cases and refusal of an unmigrated FTS schema.
These are in-process API checks, not native indexing UI or real HTTP evidence.
No real data, paid provider calls or Kotlin changes were made. The combined
log is retained in the local workspace at
`outputs/API_CONTINUATION/owned-indexing-regression.txt` (outside this repository).

Windows desktop checkout began clean at
`e538e1069395194dc5bdebf3e68859df3673857c`, matching both a Git fetch
and GitHub's `rashad2` ref. Checks used Python 3.12.7, the existing isolated
test environment, fresh disposable SQLite stores and synthetic input. No real
records were opened or migrated. The batch launcher was source-reviewed, not run:
its default starts legacy provider-dependent services and can create an environment
file. The guarded launcher ran the same `app/main.py` entry point without those steps.

| Workflow/gate | Expected existing behavior | Evidence required | Current status | Blocker or limit |
| --- | --- | --- | --- | --- |
| Normal desktop launch and close | Splash, existing home window, then process exit after close | Native window, disposable store, no production config | Verified with real local execution | Restored Qt's quit-on-last-window behavior after the main window first appears. The native test process exited and its disposable fixture cleaned up. |
| Notebook save/reopen | Persist and reopen the same board | Interactive round trip, plus storage checks | Verified for standalone and subject notebooks; fresh process checked offscreen | Standalone notebooks now open from Subjects → Standalone notebooks. The live walkthrough retained the saved stroke, and a second Qt process retained the same notebook ID and content. |
| Direct and opt-in tutor | Direct remains default; opt-in Check Step/Auto Check/Ask/Explain use same local scope | Canonical result and persistence checks, live loopback, desktop comparison | Verified with real local execution for loopback Check Step, Ask and Explain; other dispatch covered by tests | No native direct/opt-in side-by-side exercise. |
| Interrupted tutor request | Resume original identity; do not reopen uncertain work | Durable status and abandonment/late-delivery checks | Verified by API/recovery regressions with controlled synthetic conditions | No interactive abandonment demonstration. |
| Subjects/resources, search, graph, history | Owned subject and resource actions, lexical retrieval, graph reads/layout, read-only history | Real loopback against SQLite plus scoping tests | Verified with real local execution | Does not establish indexing, populated deletion or native UI parity. |
| Lesson video | Produce and download a playable owned MP4 | Actual local encoder, decoded frames, byte ranges and reconnect | Verified with real local execution of a fixed fixture | Prompt-to-lesson generation, Manim, and provider-backed content generation remain unverified. New offline generation is excluded, not passed. |
| Markdown notes | Download UTF-8 result without target fallback | Production note generator and desktop presentation | Verified with injected executor/mock only | Actual NotesGeneratorAgent calls the shared provider client. Existing functionality is unchanged and unverified; a new offline path is excluded. |
| Handwriting to LaTeX | Send canvas selection to existing TeX editor and optional PDF | Real offline recognition and interactive editor state | Verified with injected executor/mock only | The current OCR agent uses Groq or Gemini. Existing recognition is unchanged and unverified; a new offline recognizer is excluded. |
| LaTeX compilation | Preview/export PDF via owned job | Real compiler, verified content and failure, editor consumes output | Verified with real local execution of a fixed fixture | Does not approve arbitrary TeX compilation as a public or automatic executor. |
| Media interruption and artifacts | No rerun after lost reply or uncertain execution; owner-scoped content | Replay/range on real output, controlled restart/cancel/foreign artifact tests | Verified with real local replay/byte ranges; injected process-interruption and cancellation tests | Did not kill FFmpeg or Tectonic mid-render; no interactive reconnect/cancel check. |
| Visual baseline | Preserve existing styling, layout and presentation in future builds | Compare matching views against the approved build below | Current Windows build accepted as the forward baseline | Native light/dark views at 1280×800 and offscreen layout checks at 900×600 were observed. Historical visual parity is not claimed. The existing mixed dark/light chrome was not redesigned. |
| Remote auth, Kotlin, release, deployment | No expansion in this checkpoint | History and diff review | Outside agreed scope | Local actor binding is not authentication. |

## Windows checkpoint: exact baseline comparison and fresh acceptance rerun

On 2026-12-21 the Windows native comparison ran from independent clean
worktrees: approved baseline `6ea2bdf2df9d82fd61754ed4c023ffd307b421ce`
and candidate `4a441ca7c04047b289f6f7ba87bacc078ababf7b`. Their application
trees were byte-identical; the candidate started with an acceptance-doc-only
diff. Each ran the actual guarded Windows entry point in direct mode with a
separate disposable database and fixture root. No existing user notebook or
provider credentials were opened. The observed native window size was 1280×800
on the same desktop; Windows scaling was not independently measured.

| Matching native screen | Light and dark comparison |
| --- | --- |
| Home and empty Subjects | Same visible composition and navigation. Both already show mixed dark/light chrome and a stale empty-state style after toggling theme. |
| Populated Standalone list | Both show the saved long Greek/Tamil test title in light mode. A live switch to dark leaves a light row with poor title contrast in both builds. |
| Reopened canvas | Both reopened the locally saved highlighter stroke. Title starts at the beginning rather than the tail; the narrow editable control clips the long title visually, but the full stored value is preserved. |

This was a visual comparison, not a byte-for-byte screenshot diff; timestamps,
cursor position, and the manually drawn stroke vary. The shared dark-mode
contrast defects predate the checkpoint and are not redesigns or regressions
introduced by it. The separate cold-restart Qt geometry check uses both themes
and widths (1280×800 and 900×600). Both builds reopened the same notebook ID
and saved note in a fresh process. At 900×600 the title shrank to 72 px; no
visible toolbar control crossed the right edge at either size in either theme.
Do not substitute these offscreen frames for the native comparison.

The candidate also ran natively with the guarded test-only
`--owned-loopback` flag. It uses the existing factories, a migrated disposable
actor/database, and exact ephemeral localhost listeners; defaults are unchanged.
The native workspace accepted a new synthetic subject, listed its valid PDF as
`STORED` / not indexed, rejected a malformed PDF without adding a row, and
removed the valid row after confirmation. Re-uploading the valid PDF and using
Open displayed its one page in the native Kestrel PDF tab. The native Knowledge
Map opened before a concept was seeded. After creating and reopening a subject
notebook, deleting its subject returned “This subject has dependent records and
was not deleted.” A second, empty subject was deleted from the desktop and
disappeared from the list while the populated subject remained. Loopback and
automated tests separately exercised resource byte retrieval, indexed lexical
lookup, position writes and read-only learning history. This does not claim
native seeded graph drag/reopen or all missing/foreign/derived resource cases.

Native direct Ask displayed `Answer: 4` for `2+2`. Native opt-in Ask and Explain
displayed guidance cards; read-only inspection confirmed successful owned
`ASK` and `EXPLAIN` receipts and neither added a reasoning step. The native
`/abandon-tutor` command was exercised against the same live localhost service:
no pending journal showed the idle message; a Check Step request withheld
before delivery was abandoned, retaining the original `NOT_STARTED` receipt
with `BEFORE_EXECUTION` and zero steps; a completed Check Step with only its
reply deliberately withheld showed that nothing was cancelled or repeated.
That preserved the original `SUCCEEDED` receipt, kept exactly one reasoning
step and cleared the pending journal. The fault was injected only at desktop
transport delivery, not into tutor logic. Native pen/selection-triggered
Check Step and Auto Check, and native uncertain-after-execution recovery,
remain open. The real localhost service smoke passed Check Step, Ask and
Explain, with automated tests also covering uncertainty and late delivery.

Final no-provider rerun: API/editor/LaTeX parser **169 passed**;
reasoning/contracts **70 passed, 2 existing strict xfails**; full integration
suite **92 passed**. The isolated graph contracts/orphan suite passed **6**;
the isolated material-graph lifecycle suite passed **3** (also counted in
integration).
On its first run integration passed all assertions but Windows held the
synthetic embedded Qdrant SQLite handle open during cleanup; the test runner
now closes only its cached disposable client and the clean rerun exited 0.
All three localhost smokes passed. A separate real fixture smoke encoded and
decoded a 58,059-byte H.264 MP4 (320×180, 24 fps, 2 seconds, no audio) and
compiled a 4,394-byte one-page PDF with verified text. The existing Qt
playback, LaTeX preview and export widgets consumed the files offscreen.
Invalid TeX failed and a lost PDF submission reply recovered the same job
without recompiling. Native media cancellation, stale-result presentation,
and reconnect were not signed off by this run. No generation capability,
provider call, or user-data migration was added or performed.

**Exit remains open.** Uploaded-file indexing, restrictive deletion,
read-only graph generation behavior, uncertain tutor operations, and the
absence of a LaTeX restore screen are five separate decisions awaiting owner
disposition; they are not counted as passed functionality. New offline lesson,
handwriting recognition and Markdown generation were already explicitly
deferred; the original provider paths remain untouched and unverified.

## Native Windows walkthrough

In the previously launched disposable Kestrel instance, opened New Canvas,
drew a synthetic stroke, saved via Ctrl+S and the real naming dialog, and
observed Saved. The bookmark icon opens Subjects rather than a global notebook
list; the standalone notebook was not reopened through that route. Created a
synthetic subject and its notebook, drew a different stroke, saved, navigated
back to Subjects, and reopened with Continue notebook. The title and saved
stroke were visible. The canvas switched to dark and back to light without
losing the stroke. Native screenshots were viewed at 1280×800; this was a
current-state inspection, not a comparison to a historical reference.
No provider-dependent controls were exercised. The initial close probe exposed a
lifecycle bug: the window disappeared while the process stayed alive. After
the splash hands off to the main window, Qt now exits when the last window
closes. Windows verification confirmed the isolated test process exited.

## Standalone and title fixes

Reproduced the missing navigation against the guarded Windows fixture:
`nb_1797848692782` was present in the index, its board JSON, and SQLite,
with a null subject in both stores and two serialized items. Saving had
worked; the bookmark rail led to Subjects and did not expose Saved Notebooks.
The existing Subjects screen now links to the existing notebook list in
open-only mode. It lists standalone IDs corroborated by the actor's persisted
learning session, without assigning a subject or attempting to repair legacy
orphans. Subject-specific navigation is unchanged.

Desktop saves flush SQL metadata before writing the canonical JSON/index.
They display Saved after those operations succeed. Failed first saves retain
the draft's ID for the retry; the stores are not atomically committed as one unit,
and partial files remain evidence rather than being silently removed.
Navigation finishes pending writes for the active notebook before replacing
the canvas. Explicit save captures edits even if the title field still has focus.

The fixed-width QLineEdit had displayed the tail of long titles because
updating its contents left the cursor at the end. The revised editor shows
the title from the beginning when opened or leaving edit mode, preserves
normal caret movement while editing, and exposes the full title in its
tooltip and accessibility description. The size hint keeps 180 px where
available and shrinks to 72 px at the minimum width instead of pushing other
controls out. Native 1280×800 observations in both themes confirmed the
prefix and saved stroke on reopen. Automated Qt checks covered 1280×800 and
900×600 in both themes, with no visible toolbar controls outside the window.
Short, spaced, unbroken and non-ASCII titles passed focused widget tests.

### Approved forward visual baseline (2026-12-21)

The owner selected Windows build
[`6ea2bdf2df9d82fd61754ed4c023ffd307b421ce`](https://github.com/DakshayaniRamanesh/AI-TUTOR/commit/6ea2bdf2df9d82fd61754ed4c023ffd307b421ce)
as the visual comparison point for future changes. This resolves baseline
selection only. It neither asserts historical parity nor marks unrelated
Stage 4 acceptance checks complete.

For a comparable rerun, use the guarded desktop acceptance launcher from that
commit with a new disposable fixture. Match the Windows theme and display
scaling, compare Home, Subjects, the standalone list and the reopened canvas
at 1280×800 in light and dark, and verify toolbar bounds at 900×600 separately.
Use synthetic content (a saved stroke and a long editable title); include the
title prefix, Save control and existing mixed dark/light chrome. Native
captures were inspected during the walkthrough; the pinned build and fixture
procedure are the durable reference, not a repository screenshot archive.

Historical context: [AI-TUTOR PR #4, August 2026](https://github.com/DakshayaniRamanesh/AI-TUTOR/pull/4)
documents incomplete theme application in the older UI. It is not an approved
or comparable visual acceptance baseline. A title-clipping before screenshot
and current after views were inspected during the native sessions; they are
not committed as a historical design reference.

## Real executors and safety boundaries

- **FFmpeg 7.1 Essentials**, already installed, software `libx264`, single
  video stream from a fixed `testsrc2` input, no audio, 320×180, 24 fps, 2 s.
  The existing Qt video widget also decoded real frames and advanced playback offscreen.
  A second FFmpeg invocation decoded the returned download with local
  `file,pipe` protocols only. No Manim, GPU, renderer service, or provider
  was initialized. The first rendered MP4 was 58,059 bytes; the combined
  scope-confirmation rerun used job `6bf508a9c0084efcb7735bbd062f3f7b`.
- **Tectonic 0.17.0**, the repository's existing Windows executable.
  A locally prepared ZIP of already-cached public TeX assets, in a
  [supported local Tectonic bundle format](https://github.com/tectonic-typesetting/tectonic/blob/tectonic%400.17.0/crates/bundles/src/lib.rs#L212-L265), was passed
  explicitly, with `--only-cached --untrusted` and a disposable format/cache
  directory. An installed packaged variant could not locate standard
  directories under the preflight environment. The local cache lacks
  `size10.clo`; a reviewed `article[12pt]` fixture compiled without any
  package download. The resulting PDF (job
  `ee58a1ae33124272b38d5ea7e593975a`, 4,393 bytes) parsed as one page with
  the expected text. Intentional invalid TeX failed; a dropped HTTP response
  after the valid submission did not trigger a second compilation. The existing
  Qt preview and export workers retrieved the real PDF and the viewer loaded its page offscreen.
- These scripts permit only fixed reviewed content and executable paths
  explicitly provided by the operator. Both native children run with fixed
  input/arguments, disposable work/output, stripped credentials and a
  20-second timeout. The Tectonic bundle is a file, not a remote source;
  the FFmpeg input is generated by a fixed filter, not a locator. The
  Python network guard checks loopback; it is **not** an OS sandbox and is
  not relied on to sandbox arbitrary executable input. A native OS-level
  network/filesystem policy would be a separate requirement before enabling
  an executor for arbitrary untrusted input. No default executor was enabled.

## Scope decisions and remaining boundaries

| Previously documented boundary | Classification and consequence |
| --- | --- |
| Upload stores but does not index | Deliberate limitation needing scope acceptance. It preserves file upload but not parity if the owned path is required to generate searchable chunks. |
| Populated subject/indexed resource deletion restricted | Deliberate limitation needing scope acceptance. Crossing SQL, JSON, graph and existing index storage requires an explicit recoverable deletion policy. |
| Graph reads do not generate missing concepts | Deliberate limitation needing scope acceptance. Existing saved concepts load without an unexpected extraction side effect. |
| Global graph layout writes | Future feature outside existing scope: the current desktop global canvas has no save hookup; subject layout writes are tested. |
| Video annotation | Future owned integration outside current desktop scope: legacy endpoints exist but no desktop caller was found. |
| New offline lesson, notes, and handwriting generation | Explicit scope exclusion. Existing provider-backed paths remain unchanged and unverified; transport tests and fixed-fixture rendering do not verify generation. |
| Tutor uncertainty and old pending receipts | Deliberate safety limit needing scope acceptance. No timeout or acknowledgment proves execution stopped. |
| LaTeX/compile restart restore | Deliberate limit needing scope acceptance. Identical unresolved intent can reconnect; no automatic restore screen exists. |
| Trusted-local actor binding | Remote authentication is outside scope. Do not expose these factories remotely. |
| Explicit root ignored by Git history, downloads and legacy video/PDF file paths | Regression fixed: configured synthetic or custom root is used, preserving the existing no-override defaults. |

## Repeatable evidence

Run from the checkout with the existing isolated interpreter. Supply installed
executable paths and a previously reviewed local bundle ZIP rather than using
a remote/default bundle.

```powershell
python scripts/smoke_real_local_media.py --ffmpeg $ffmpeg --tectonic $tectonic --bundle $localBundle --widgets
python scripts/run_stage4_desktop_acceptance.py
python scripts/run_stage4_desktop_acceptance.py --notebook-smoke
python scripts/run_stage4_desktop_acceptance.py --cold-restart-smoke
python scripts/run_stage4_offline.py -q tests/integration/test_standalone_desktop_notebooks.py tests/integration/test_notebook_reconciliation.py tests/integration/test_persistence_foundation.py tests/integration/test_stage4_acceptance_paths.py
python scripts/smoke_local_tutor_transport.py
python scripts/smoke_owned_workspace.py
python scripts/smoke_owned_media.py
python scripts/run_stage4_offline.py -q --confcutdir=tests/api tests/api app/tests/test_theme_and_latex_editor.py backend/tests/test_latex_parser.py
python scripts/run_stage4_offline.py -q tests/integration/test_stage4_acceptance_paths.py tests/integration/test_history_safety.py tests/integration/test_persistence_compatibility.py tests/integration/test_persistence_foundation.py tests/integration/test_persistence_paths.py tests/integration/test_desktop_guidance_dispatch.py tests/integration/test_desktop_service_workers.py tests/integration/test_tutor_response_context.py
python scripts/run_stage4_offline.py -q tests/integration/test_json_recovery.py tests/integration/test_persistence_paths.py tests/integration/test_tutor_response_context.py tests/integration/test_desktop_service_workers.py tests/integration/test_history_safety.py
python scripts/run_stage4_offline.py -q tests/test_graph_contracts.py tests/test_graph_orphan_resilience.py
python scripts/run_stage4_offline.py -q --confcutdir=backend/tests backend/tests/test_video_pipeline.py::TestSceneTemplateLibrary
python scripts/run_stage4_offline.py -q --confcutdir=tests/reasoning tests/reasoning tests/contracts
```

The cold-restart notebook smoke exited 0 after a real first save, a rename
and second save under the same ID, then reopening in a fresh Qt process
through the visible Standalone notebooks controls. The restarted fixture
retained its ID, title and sticky note. The vector store was in memory
for this test only. The FFmpeg and Tectonic smoke with existing Qt widgets
also exited 0 on the scope-confirmation rerun.

This checkpoint reran the API/editor/parser suite (169 passed), reasoning/contracts
(70 passed and 2 existing strict xfails), and focused persistence/reconciliation
(12 passed). A separate recovery/configuration/desktop/history run passed 34
tests; the isolated graph suite passed 6. The native notebook flow and fresh-process Qt smoke were separate
from those counts. The fixed local FFmpeg/Tectonic smoke again exited 0,
including actual Qt playback, preview and export.

All three existing localhost smokes exited 0 again: local tutor, owned workspace
and owned media with its separate injected compiler. Their media smoke uses an injected
compiler, unlike the new real-executable smoke. Selected test groups observed
165 API/editor/parser, 38 integration, 6 isolated graph, 5 template and
70 reasoning/contracts passes; the latter still has 2 strict expected failures:
false numeric equations can compare equal, and simplification may drop domain
exclusions. Fresh and copied-older synthetic migrations were exercised. Tests
that alter graph schemas ran separately.

Rollout remains opt-in and loopback only. Keep provider-backed legacy paths off
during synthetic verification. Roll back by disabling the transport switches;
preserve durable data, request receipts and artifacts. Do not drop tables to
recover from a failed test or migrate real data as part of this checklist.
