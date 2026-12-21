# Stage 4 checkpoint: desktop Check Step and Auto Check pilot

Area 1 is on `rashad2` at `18f6e3ed31c0dd60b1ed5ec706864191fe8a1600`.
These transport checkpoints exercise two existing step-check actions, not all of
Stage 4. No changes to fonts, layouts, controls, or reasoning policy.

## Opt in (Windows PowerShell, disposable data only)

Prepare the explicit local tutor server as in [B2 local tutor](API_B2_LOCAL.md).
Set the same absolute `KESTREL_DATA_ROOT` and owned `KESTREL_API_ACTOR_ID`
for the desktop process and server. In the desktop process environment:

```powershell
$env:KESTREL_TUTOR_TRANSPORT = 'local-api'
$env:KESTREL_TUTOR_API_PORT = '8765'
```

Use the existing Check Step or Auto Check worker path with an owned notebook and an active
learning session/attempt. If the switch is omitted, the direct path is used
exactly as before; no HTTP exchange or journal is created. Hint, Ask/Explain, visual Feather, OCR and media are not migrated by this pilot. Stop the desktop and leave the switch unset to disable the pilot,
but reconcile any outstanding operation first. Do not attempt to bypass a
pending operation by changing the switch, deleting the journal, or starting a
replacement request.

The adapter uses literal `127.0.0.1`, no proxy or redirects, and runs inside
the existing QThread. It publishes a revision- and group-bound snapshot and
uses that token with the original tutor request. It checks response identity
before returning the existing response DTO to the existing presentation
handler. The local session/canvas checks and worker cancellation still apply.

One actor-scoped local journal records the pending request before submission.
This may include the original local mathematical text; it is kept under the
specified data root, not committed, logged, or transmitted beyond the local
API. A timeout or ambiguous response leaves the journal in place. The next
Check Step action checks the original receipt only. If that operation was
resolved, it does not silently submit the new click or apply an older result
to it. An unresolved or unreadable journal fails closed. Cancellation discards
the UI result; it does not undo server work or promise to terminate it.
Auto Check retains its non-bubble presentation path and never polls or replaces
an unresolved manual operation. Explicit Check Step is required to reconcile it.

## Verification and remaining work

```text
python scripts/run_stage4_offline.py -q --confcutdir=tests/api tests/api
python scripts/smoke_local_tutor_transport.py
```

79 API tests passed (including nine desktop transport tests). The loopback
smoke ran the real opt-in Uvicorn factory against a freshly migrated disposable
SQLite database, performed Check Step, and verified exactly one synthetic
reasoning write. Failure-mode tests inject timeouts/connection loss; the
offscreen test uses the real QThread but an in-process HTTP adapter. No
interactive main-window screenshot comparison or physical-tablet testing ran.
No real learning data, live providers, remote rendering, deployment or Kotlin
were used.

Next: verify desktop Ask/Explain parity before routing it through HTTP. The
existing desktop orchestrator is created without a provider and can return
offline guidance; the default local API intentionally rejects ASK/EXPLAIN
without an injected provider. Do not switch the action until this difference
is handled and the existing bubble, citations and cancellation paths pass
synthetic tests. No desktop Hint action was found in the inspected dispatch.
Then proceed to owned resources/search/graph/history and durable media in order.

The later [Ask/Explain and recovery checkpoint](API_DESKTOP_GUIDANCE.md) supersedes the pending guidance work described above.
