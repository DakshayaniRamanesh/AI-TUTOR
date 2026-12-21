# Desktop Ask/Explain and interrupted tutor recovery

This checkpoint applies to the opt-in desktop transport on `rashad2`.
The default stateless API is unchanged, and the direct desktop route remains
the default. To exercise the pilot, use one current-version loopback API on
one host and one disposable SQLite store migrated to `b3c4d5e6f7a8`. Set
`KESTREL_TUTOR_TRANSPORT=local-api`, the same absolute `KESTREL_DATA_ROOT`
and owned `KESTREL_API_ACTOR_ID`, and optionally `KESTREL_TUTOR_API_PORT`
(default 8765). No automatic migration runs on launch. Stop older API
processes; do not run mixed versions against the same database.

| Guidance situation | Direct desktop route (switch off) | Explicit local HTTP route |
| --- | --- | --- |
| No matching evidence | Canonical local math/general guidance | Same guidance; no provider lookup |
| Evidence, no provider answer | Existing evidence excerpt; now labeled offline | Shared offline excerpt with original citations; no implicit provider import |
| Evidence and a provider response | Canonical evidence-grounded guidance | Same canonical guidance with an explicitly injected provider only |
| Injected provider failure/timeout | Existing legacy direct fallback policy | Operational 503; no successful guidance or math verdict fabricated |
| Missing saved/owned context | Existing direct handling | No request or fabricated notebook/session/attempt |

Guidance never sets a mathematical verdict. The previous evidence-present
`VALID` verdict was a defect: a citation does not validate a transition.
Check Step and Auto Check keep their mathematical tri-state rules.

The desktop sends the actual canvas revision for these actions but does not
invent an active block, selection, notebook, or session. Ask and Explain
use the existing Ask worker and answer bubble. The HTTP adapter validates
both response mode and trace identity and shares the same durable journal as
step checking. A pending operation prevents automatic substitution or a
local fallback. Stale success and error callbacks do not update an old
notebook/session/attempt/canvas. Only an explicit recovery command can abandon
a request; see [the recovery policy](API_TUTOR_RECOVERY.md). The original
server receipt remains durable after client journal cleanup.

## Verification

Executed from the repository root on Windows with Python 3.12 in a disposable
environment. Install the local tutor and API test requirement files, plus
Alembic, the app requirements, SciPy, soundfile, PyQt6-Pdf, and the PDF/voice dependencies used by MainWindow.
The offline harness strips inherited credentials, disables dotenv, uses
temporary data roots, and blocks outgoing provider connections. The real TCP
smoke permits only the synthetic server's loopback port and Windows' internal
event-loop socket pair.

```text
python scripts/run_stage4_offline.py -q --confcutdir=tests/api tests/api
python scripts/run_stage4_offline.py -q --confcutdir=tests/reasoning tests/reasoning tests/contracts
python scripts/run_stage4_offline.py -q tests/integration/test_persistence_foundation.py tests/integration/test_persistence_compatibility.py tests/integration/test_a1_tutor_characterization.py tests/integration/test_canonical_service_boundaries.py tests/integration/test_provider_boundaries.py tests/integration/test_tutor_response_context.py tests/integration/test_desktop_service_workers.py tests/integration/test_desktop_guidance_dispatch.py
python scripts/smoke_local_tutor_transport.py
```

Observed: 100 API tests passed; 55 selected integration and offscreen tests passed; 70 reasoning/contract tests passed with two pre-existing strict expected failures (false numeric equation equivalence and exclusion loss). The real loopback command passed.

In-process ASGI and offscreen workers exercise ownership, stale context,
citations/narration, provider doubles, timeouts and cancellation. The real
loopback Uvicorn smoke passed Check Step, Ask and Explain against newly
migrated SQLite; only Check Step wrote a reasoning row. No live provider,
interactive UI comparison, physical device, remote rendering, or deployment
was verified. Owned resource/search/graph/history APIs and durable media
remain outside this checkpoint. **Stage 4 is not complete.**
