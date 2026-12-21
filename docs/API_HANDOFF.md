# Next milestone: B0/B1 shared API

The canonical Step 2–4 implementation and subsequent local API checkpoint are on `rashad2`. Foundation commit `a3d885c07904691a0cc9f4c4f2e873c0028eaebe` and API checkpoint `d5789cadeb56b7393a367d6e2df4675c4053bb5f` are retained in its history. The temporary Codex branches have been retired. Use `rashad2` as the source baseline; main at `22bea0286416a18ad31543519b1b9720ed996cc7` does not contain this consolidation. No separate handoff ZIP is required once this branch is accessible.

Read `docs/BACKEND_CONSOLIDATION.md` and `docs/PERSISTENCE_STORAGE.md`. Canonical parser/validator live in `backend/domain/reasoning`; context/tutor/graph/recognition services are under `backend/application`; persistence, retrieval and providers are under `backend/infrastructure`. Legacy imports remain compatible.

Historical local verification: 174 passed, two strict expected failures; four schema-dropping graph tests passed separately; eight offscreen Qt checks passed. OCR was mocked in the ink pipeline. These are prior execution results, not proof of execution in the next environment. Known math limitations remain in `tests/reasoning/test_a1_known_limitations.py`.

Publication check: staging the previously untracked canonical copies exposes inherited trailing-whitespace/blank-EOF warnings in the full staged diff. Earlier tracked-only diff checks did not include those new files. They are retained here to preserve the tested source and mechanical copies; the staged whitespace check is not claimed as passing. No functional source changes were made during publication.

Implement B0/B1 on a new branch based on this branch:

1. Verify actual branch HEAD/files and inspect existing server startup dependencies. Do not repeat the full repository audit.
2. Add lightweight versioned health/capability routes without provider calls, persistence initialization, desktop imports or renderer startup.
3. Add a deterministic reasoning-validation POST endpoint using the canonical parser and validator. Preserve verdicts, explanation strings, step identity/default and UNKNOWN behavior. Do not JSON-serialize raw SymPy ASTs or duplicate math algorithms.
4. Test direct-call/HTTP equivalence, request/error contracts, headless startup and relevant regressions. Record only tests actually executed.
5. Document a loopback development launch command, limitations and rollback. Keep changes reviewable on the new branch.

No redesign, desktop HTTP cutover, Kotlin, paid providers, real-data migrations, public exposure, deployment or direct main writes. Provider and physical-device accuracy remain unverified. Existing expression parsing is not established as an untrusted-input sandbox. Authentication/ownership and further API groups need their own later boundary work.

If source access, execution or write tools are unavailable, state the exact limit. Do not fabricate applied changes or passing tests. A GitHub connection alone does not establish current file contents or execution.

For the B0/B1 implementation, see [the local API milestone](API_B0_B1.md).
