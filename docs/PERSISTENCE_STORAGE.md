# Local persistence configuration and recovery

Set configuration before starting the process or importing storage modules.

| Setting | Behavior |
|---|---|
| `KESTREL_DATA_ROOT` | Optional root for the default SQLite database, notebook JSON files, notebook index and folder index. Default is the project directory's `storage_data`. Relative overrides resolve against the project directory, not the working directory. |
| `KESTREL_DATABASE_URL` | Existing explicit database URL override; takes precedence over the root's default database location. It does not relocate notebook JSON or assets. |

The notebook storage adapter, legacy BoardModel and SQL notebook-creation path use the same configured boards directory. Existing filenames, notebook content shapes and default locations remain compatible. The legacy BoardModel's former dependence on the launch working directory is intentionally removed.

Configuration does not move or import existing data. A new root starts a separate store. Downloads, uploaded source documents, generated media and Qdrant storage do not yet all follow this setting; their paths/overrides remain separate. This is not a complete portable asset export or cross-device synchronization feature. Do not switch a running process's environment to change stores.

## JSON writes and recovery

Notebook JSON, notebook/folder indexes and legacy board writes use a shared atomic writer. It serializes to a sibling temporary file, flushes/fsyncs it and replaces the target. Before replacing a valid existing target, it retains that target as `<filename>.bak`. A backup is the previous version, which can be older than the latest saved work. A first-ever write has no previous version to back up.

If a primary file is missing, invalid JSON or the wrong top-level type, a readable backup of the expected top-level type may be read with an explicit RuntimeWarning. Reads leave the damaged file unchanged. If neither copy can be read, StorageRecoveryError is raised instead of treating the store as empty. This can surface as an existing load/save error or prevent a list from loading; no recovery dialog or redesigned UI has been added.

Saving over an unreadable primary, or a missing primary with a backup, is refused until explicit repair. `backend.infrastructure.persistence.json_files.restore_json_backup(path, expected_type)` validates and restores a backup, preserving corrupt primary bytes as a uniquely named `.corrupt.*` file. It refuses to replace a readable primary with an older backup. Expected types are `list` for indexes and `dict` for boards. This validation covers JSON and top-level type, not every nested item or application semantic.

Explicit repair is an administrative/developer operation, not an automatic launch-time migration. Review copies and use an isolated recovery copy first. The helper returns `(restored_value, preserved_corrupt_path)`; the second value is None when the primary was missing. No repair on real user data was performed while implementing this change.

Intentional notebook deletion removes its `.bak` as well as its primary, so backup fallback does not resurrect a deliberately deleted board. `.corrupt.*` evidence is not loaded as notebook content and is not automatically purged.

## Guarantees and limits

The writer avoids in-place truncation and has tested exception paths for serialization, fsync and replace failures. It serializes operations inside one process. It does not provide a transaction across SQL, board JSON and index files, a multi-process lock, an fsync of the directory, a guarantee against every power-loss/filesystem failure or a full history archive. A process killed before cleanup can leave ignored temporary files.

If a board replacement succeeds but index replacement fails, save reports failure while the new board and previous index remain readable. An interrupted creation can still leave an unindexed board or a SQL/JSON mismatch. Cross-store inspection/reconciliation, transaction policy and concurrent/idempotent history handling remain subsequent work. Do not infer that a successful single-file recovery repairs all related stores.


## Desktop standalone notebooks

Use **Subjects → Standalone notebooks → Open**. The existing Saved Notebooks
view shows local standalone boards associated with the current desktop actor's
persisted learning sessions. It is an open-only list; rename the board while
editing it and save normally. Subject notebooks continue to be reopened from
their subject. A notebook without unambiguous local metadata and ownership
evidence is not automatically repaired or assigned to a subject.

Desktop save updates SQLite metadata and the canonical JSON/index together as
far as the existing separate stores permit. If a step fails, the UI does not
report Saved. A first-save retry reuses the pending ID in the open draft.
A failure can leave partially written files for inspection; there is no
cross-store atomicity or new schema migration.
