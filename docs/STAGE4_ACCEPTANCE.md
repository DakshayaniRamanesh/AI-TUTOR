# Kestrel Stage 4 acceptance

**Exit decision: still open.** Windows desktop checkout began clean at
`e538e1069395194dc5bdebf3e68859df3673857c`, matching both a Git fetch
and GitHub's `rashad2` ref. Checks used Python 3.12.7, the existing isolated
test environment, fresh disposable SQLite stores and synthetic input. No real
records were opened or migrated. The batch launcher was source-reviewed, not run:
its default starts legacy provider-dependent services and can create an environment
file. The guarded launcher ran the same `app/main.py` entry point without those steps.

| Workflow/gate | Expected existing behavior | Evidence required | Current status | Blocker or limit |
| --- | --- | --- | --- | --- |
| Normal desktop launch | Splash then existing home window | Native window, disposable store, no production config | Verified with real local execution | Guarded Windows process exposed the Kestrel window; controls could not be captured reliably by native Computer Use. |
| Notebook save/reopen | Persist and reopen the same board | Interactive round trip, plus storage checks | Source-reviewed for full UI; storage regressions passed | No verified interactive save/reopen or closed-app replay. |
| Direct and opt-in tutor | Direct remains default; opt-in Check Step/Auto Check/Ask/Explain use same local scope | Canonical result and persistence checks, live loopback, desktop comparison | Verified with real local execution for loopback Check Step, Ask and Explain; other dispatch covered by tests | No native direct/opt-in side-by-side exercise. |
| Interrupted tutor request | Resume original identity; do not reopen uncertain work | Durable status and abandonment/late-delivery checks | Verified by API/recovery regressions with controlled synthetic conditions | No interactive abandonment demonstration. |
| Subjects/resources, search, graph, history | Owned subject and resource actions, lexical retrieval, graph reads/layout, read-only history | Real loopback against SQLite plus scoping tests | Verified with real local execution | Does not establish indexing, populated deletion or native UI parity. |
| Lesson video | Produce and download a playable owned MP4 | Actual local encoder, decoded frames, byte ranges and reconnect | Verified with real local execution of a fixed fixture | Video generation from lesson prompts, Manim and provider-backed content generation are not verified. |
| Markdown notes | Download UTF-8 result without target fallback | Production note generator and desktop presentation | Verified with injected executor/mock only | Actual NotesGeneratorAgent calls the shared provider client. No approved offline generation path found. |
| Handwriting to LaTeX | Send canvas selection to existing TeX editor and optional PDF | Real offline recognition and interactive editor state | Verified with injected executor/mock only | The current OCR agent uses Groq or Gemini; no approved offline recognizer in this path. |
| LaTeX compilation | Preview/export PDF via owned job | Real compiler, verified content and failure, editor consumes output | Verified with real local execution of a fixed fixture | Does not approve arbitrary TeX compilation as a public or automatic executor. |
| Media interruption and artifacts | No rerun after lost reply or uncertain execution; owner-scoped content | Replay/range on real output, controlled restart/cancel/foreign artifact tests | Verified with real local replay/byte ranges; injected process-interruption and cancellation tests | Did not kill FFmpeg or Tectonic mid-render; no interactive reconnect/cancel check. |
| Visual parity | Preserve existing styling, layout and presentation | Current screenshots plus authoritative comparable baseline | Blocked | No approved historical captures were found in the checkout or supplied, and no reliable native capture was obtained. Offscreen Qt is not visual acceptance. |
| Remote auth, Kotlin, release, deployment | No expansion in this checkpoint | History and diff review | Outside agreed scope | Local actor binding is not authentication. |

## Real executors and safety boundaries

- **FFmpeg 7.1 Essentials**, already installed, software `libx264`, single
  video stream from a fixed `testsrc2` input, no audio, 320×180, 24 fps, 2 s.
  The existing Qt video widget also decoded real frames and advanced playback offscreen.
  A second FFmpeg invocation decoded the returned download with local
  `file,pipe` protocols only. No Manim, GPU, renderer service, or provider
  was initialized. The first rendered MP4 was 58,059 bytes; the combined
  final Qt acceptance run used job `08480c1721ad4cdeb2ddd872517863e5`.
- **Tectonic 0.17.0**, the repository's existing Windows executable.
  A locally prepared ZIP of already-cached public TeX assets, in a
  [supported local Tectonic bundle format](https://github.com/tectonic-typesetting/tectonic/blob/tectonic%400.17.0/crates/bundles/src/lib.rs#L212-L265), was passed
  explicitly, with `--only-cached --untrusted` and a disposable format/cache
  directory. An installed packaged variant could not locate standard
  directories under the preflight environment. The local cache lacks
  `size10.clo`; a reviewed `article[12pt]` fixture compiled without any
  package download. The resulting PDF (job
  `04a5dd75caef4337b177316a14d61fc6`, 4,393 bytes) parsed as one page with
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

## Scope decisions still needed

| Previously documented boundary | Classification and consequence |
| --- | --- |
| Upload stores but does not index | Deliberate limitation needing scope acceptance. It preserves file upload but not parity if the owned path is required to generate searchable chunks. |
| Populated subject/indexed resource deletion restricted | Deliberate limitation needing scope acceptance. Crossing SQL, JSON, graph and existing index storage requires an explicit recoverable deletion policy. |
| Graph reads do not generate missing concepts | Deliberate limitation needing scope acceptance. Existing saved concepts load without an unexpected extraction side effect. |
| Global graph layout writes | Future feature outside existing scope: the current desktop global canvas has no save hookup; subject layout writes are tested. |
| Video annotation | Future owned integration outside current desktop scope: legacy endpoints exist but no desktop caller was found. |
| Provider-backed lesson/notes/handwriting | Incomplete required feature **if** acceptance includes real generation under the no-paid constraint. Fixture rendering and transport are not equivalent. |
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
python scripts/smoke_local_tutor_transport.py
python scripts/smoke_owned_workspace.py
python scripts/smoke_owned_media.py
python scripts/run_stage4_offline.py -q --confcutdir=tests/api tests/api app/tests/test_theme_and_latex_editor.py backend/tests/test_latex_parser.py
python scripts/run_stage4_offline.py -q tests/integration/test_stage4_acceptance_paths.py tests/integration/test_history_safety.py tests/integration/test_persistence_compatibility.py tests/integration/test_persistence_foundation.py tests/integration/test_persistence_paths.py tests/integration/test_desktop_guidance_dispatch.py tests/integration/test_desktop_service_workers.py tests/integration/test_tutor_response_context.py
python scripts/run_stage4_offline.py -q tests/test_graph_contracts.py tests/test_graph_orphan_resilience.py
python scripts/run_stage4_offline.py -q --confcutdir=backend/tests backend/tests/test_video_pipeline.py::TestSceneTemplateLibrary
python scripts/run_stage4_offline.py -q --confcutdir=tests/reasoning tests/reasoning tests/contracts
```

All three existing localhost smokes exited 0. Their media smoke uses an injected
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
