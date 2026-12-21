"""Opt-in cleanup of proven legacy local files and vector points, never remote stores."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from sqlalchemy import bindparam, select, text

from backend.infrastructure.persistence.database import Material, SubjectChunk
from .material_artifacts import MAX_UPLOAD
from .owned_workspace import WorkspaceError


PREFIX = "local-legacy-v1:"
COLLECTION = "kestrel-subject-brain-v1"
HEX64 = re.compile(r"[0-9a-f]{64}")
LEGACY_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}


def _unproven():
    return WorkspaceError(409, "LEGACY_OWNERSHIP_UNVERIFIED",
                          "The legacy file or index could not be verified; no cleanup was started.")


def _pending():
    return WorkspaceError(409, "RESOURCE_CLEANUP_PENDING",
                          "Legacy cleanup is incomplete. Retry the same deletion after checking the original stores.")


def _root(workspace):
    if os.environ.get("KESTREL_LEGACY_LOCAL_CLEANUP") != "exclusive" or workspace.root is None:
        raise _unproven()
    root = Path(workspace.root).resolve()
    configured = os.environ.get("QDRANT_URL")
    if configured and configured != str(root / "qdrant"):
        raise _unproven()  # Never connect remotely or fall back to memory.
    return root


def _plain(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if path.resolve() != path or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
        raise _unproven()
    return info


def _file(root, sid, filename):
    if (not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", sid)
            or not isinstance(filename, str) or not 1 <= len(filename) <= 180
            or filename != filename.strip(" .") or any(ord(c) < 32 or c in '/\\:*?"<>|' for c in filename)
            or Path(filename).suffix.lower() not in LEGACY_EXTENSIONS):
        raise _unproven()
    folder = root / "materials"
    info = _plain(folder)
    if not info or not stat.S_ISDIR(info.st_mode):
        raise _unproven()
    return folder / (sid + "_" + filename)


def _identity(info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not info.st_ino:
        raise _unproven()
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns]


def _read_file(path, size, digest, identity=None):
    info = _plain(path)
    if info is None:
        return None
    seen = _identity(info)
    if identity is not None and seen != identity:
        raise _unproven()
    with path.open("rb") as handle:
        if _identity(os.fstat(handle.fileno())) != seen:
            raise _unproven()
        data = handle.read(MAX_UPLOAD + 1)
        if (len(data) != size or hashlib.sha256(data).hexdigest() != digest
                or _identity(os.fstat(handle.fileno())) != seen):
            raise _unproven()
    return seen


@contextmanager
def _index(root, expected=None):
    from qdrant_client import QdrantClient
    from backend.infrastructure.retrieval.subject_vector_store import _LOCAL_PERSISTENT_CLIENTS

    path = root / "qdrant"
    for folder in (path, path / "collection", path / "collection" / COLLECTION):
        info = _plain(folder)
        if not info or not stat.S_ISDIR(info.st_mode):
            raise _unproven()
    metadata = path / "meta.json"
    storage = path / "collection" / COLLECTION / "storage.sqlite"
    for file in (metadata, storage):
        info = _plain(file)
        if not info or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise _unproven()
    generation = [info.st_dev, info.st_ino]  # Last verified file is collection SQLite.
    if not generation[1] or (expected is not None and expected != generation):
        raise _unproven()
    # Qdrant opens all collections declared in meta.json, not just the target.
    # Keep this path to the original single-collection embedded install.
    with metadata.open("rb") as handle:
        meta = json.loads(handle.read(65537))
    if set(meta.get("collections", {})) != {COLLECTION} or meta.get("aliases"):
        raise _unproven()
    for sidecar in (path / ".lock", *(storage.with_name(storage.name + suffix)
                                     for suffix in ("-wal", "-shm", "-journal"))):
        info = _plain(sidecar)
        if info and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
            raise _unproven()
    shared = _LOCAL_PERSISTENT_CLIENTS.get(str(path))
    client = shared if shared is not None else QdrantClient(path=str(path))
    try:
        if not client.collection_exists(COLLECTION):
            raise _unproven()
        yield client, generation
    finally:
        if shared is None:
            client.close()


def _points(client, sid, mid, chunks):
    from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue

    terms = [FieldCondition(key="material_id", match=MatchValue(value=mid))]
    if chunks:
        terms.append(FieldCondition(key="chunk_id", match=MatchAny(any=list(chunks))))
    rows, next_page = client.scroll(COLLECTION, scroll_filter=Filter(should=terms),
                                    with_vectors=False, with_payload=True, limit=4001)
    if next_page is not None or len(rows) > 4000:
        raise _unproven()
    points = {}
    for point in rows:
        fields = point.payload or {}
        cid = fields.get("chunk_id")
        if (fields.get("subject_id") != sid or fields.get("material_id") != mid
                or cid not in chunks or fields.get("content_hash") != chunks[cid]
                or not isinstance(point.id, (str, int))):
            raise _unproven()
        points[str(point.id)] = cid
    return points


def _unique_file(db, path, exclude=None):
    expected = os.path.normcase(str(path))
    for key, stored in db.execute(select(Material.id, Material.file_path)):
        if key != exclude and stored and os.path.normcase(os.path.abspath(stored)) == expected:
            raise _unproven()


def prepare(db, workspace, row):
    try:
        root = _root(workspace)
        path = _file(root, row.subject_id, row.filename)
        if (os.path.normcase(str(path)) != os.path.normcase(row.file_path)
                or row.ingestion_status not in {"READY", "PARTIAL"}
                or not row.chunk_count or not HEX64.fullmatch(row.content_hash or "")
                or not row.file_size or row.file_size > MAX_UPLOAD):
            raise _unproven()
        trigger = db.scalar(text("SELECT name FROM sqlite_master WHERE type='trigger' AND name='subject_chunks_ad'"))
        if not trigger:
            raise _unproven()
        _unique_file(db, path, exclude=row.id)
        identity = _read_file(path, row.file_size, row.content_hash)
        if identity is None:
            raise _unproven()
        entries = list(db.scalars(select(SubjectChunk).where(SubjectChunk.material_id == row.id).limit(4001)))
        if (len(entries) != row.chunk_count or len(entries) > 4000
                or any(c.subject_id != row.subject_id or not c.content_hash for c in entries)):
            raise _unproven()
        chunks = {c.id: c.content_hash for c in entries}
        with _index(root) as (client, generation):
            points = _points(client, row.subject_id, row.id, chunks)
        if row.ingestion_status == "READY" and set(points.values()) != set(chunks):
            raise _unproven()
        return PREFIX + json.dumps(dict(filename=row.filename, identity=identity,
            digest=row.content_hash, chunks=chunks, points=points, index_generation=generation), separators=(",", ":"))
    except WorkspaceError:
        raise
    except Exception as error:
        raise _unproven() from error


def verify_fts_removed(db, plan):
    ids = list(json.loads(plan[len(PREFIX):])["chunks"])
    statement = text("SELECT 1 FROM subject_chunks_fts WHERE chunk_id IN :ids LIMIT 1").bindparams(
        bindparam("ids", expanding=True))
    for offset in range(0, len(ids), 400):
        if db.scalar(statement, {"ids": ids[offset:offset + 400]}) is not None:
            raise _unproven()


def finish(db, workspace, sid, mid, receipt):
    """Run under the durable SQL write lock; retry only the original plan."""
    from qdrant_client.models import FieldCondition, Filter, HasIdCondition, MatchValue

    try:
        plan = json.loads(receipt.target_id[len(PREFIX):])
        if plan == {"done": True}:
            return
        root = _root(workspace)
        path = _file(root, sid, plan["filename"])
        _unique_file(db, path)
        if db.get(Material, mid) is not None:
            raise _unproven()
        identity = plan["identity"]
        original = _read_file(path, identity[2], plan["digest"], identity)
        with _index(root, plan["index_generation"]) as (client, _):
            remaining = _points(client, sid, mid, plan["chunks"])
            if any(plan["points"].get(point) != cid for point, cid in remaining.items()):
                raise _unproven()
            if remaining:
                ids = [int(p) if p.isdecimal() else p for p in remaining]
                client.delete(COLLECTION, points_selector=Filter(must=[
                    HasIdCondition(has_id=ids),
                    FieldCondition(key="subject_id", match=MatchValue(value=sid)),
                    FieldCondition(key="material_id", match=MatchValue(value=mid)),
                ]), wait=True)
            if _points(client, sid, mid, plan["chunks"]):
                raise _pending()
        if original is not None:
            checked = _read_file(path, identity[2], plan["digest"], identity)
            if checked is not None:
                path.unlink()
        receipt.target_id = PREFIX + '{"done":true}'
    except Exception as error:
        raise _pending() from error
