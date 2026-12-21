"""Legacy filesystem, FTS and real embedded Qdrant; no providers or user data."""
from contextlib import closing
import hashlib
from pathlib import Path
from uuid import uuid4

import pytest
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from backend.application.knowledge.graph_reconciliation_service import generate_canonical_key
from backend.application.legacy_resource_cleanup import COLLECTION
from backend.infrastructure.persistence.database import (
    ConceptEdge, ConceptNode, GraphEvidence, Material, SubjectChunk,
)
from backend.infrastructure.persistence.workspace_requests import WorkspaceRequest
# Register the durable state models before the base API fixture builds schema.
from backend.infrastructure.persistence.api_state import ApiRequestReceipt
from backend.infrastructure.persistence.media_jobs import MediaJob
from test_owned_indexing import migrated, text_pdf
from test_owned_subjects import subjects


@pytest.fixture
def legacy(migrated, monkeypatch):
    api, service, factory = migrated
    monkeypatch.setenv("KESTREL_LEGACY_LOCAL_CLEANUP", "exclusive")
    monkeypatch.delenv("QDRANT_URL", raising=False)
    root = service.root
    folder = root / "materials"
    folder.mkdir()
    raw = text_pdf()
    path = folder / "c_Lecture.pdf"
    path.write_bytes(raw)
    original = "legacy-indexed"
    other = "other-legacy"
    first_chunk, second_chunk = "old-first", "old-second"
    with factory.begin() as db:
        db.add_all([
            Material(id=original, subject_id="c", filename="Lecture.pdf", file_path=str(path),
                     ingestion_status="READY", chunk_count=1, content_hash=hashlib.sha256(raw).hexdigest(),
                     file_size=len(raw)),
            Material(id=other, subject_id="c", filename="Other.pdf", file_path=str(folder / "c_Other.pdf"),
                     ingestion_status="READY", chunk_count=1),
        ])
        db.flush()
        db.add_all([
            SubjectChunk(id=first_chunk, subject_id="c", material_id=original, chunk_index=0,
                         text="Photosynthesis captures sunlight.", content_hash="first-bytes", page_number=1),
            SubjectChunk(id=second_chunk, subject_id="c", material_id=other, chunk_index=0,
                         text="Mitochondria provide energy.", content_hash="other-bytes", page_number=1),
            ConceptNode(id="legacy-file-node", subject_id="c", node_type="RESOURCE",
                        display_name="Lecture.pdf", canonical_key=generate_canonical_key("c", "RESOURCE", "Lecture.pdf"),
                        extraction_method="OFFLINE_STRUCTURAL"),
            ConceptNode(id="shared-topic", subject_id="c", node_type="CONCEPT", display_name="Energy",
                        canonical_key="shared", extraction_method="OFFLINE_STRUCTURAL", evidence_count=2),
        ])
        db.flush()
        db.add(ConceptEdge(id="legacy-file-edge", subject_id="c", source_node_id="shared-topic",
                           target_node_id="legacy-file-node", relation_type="PART_OF",
                           extraction_method="OFFLINE_STRUCTURAL"))
        db.add_all([
            GraphEvidence(id="old-evidence", subject_id="c", material_id=original, node_id="shared-topic",
                          chunk_id=first_chunk, page_number=1),
            GraphEvidence(id="other-evidence", subject_id="c", material_id=other, node_id="shared-topic",
                          chunk_id=second_chunk, page_number=1),
        ])
    points = str(uuid4()), str(uuid4())
    with closing(QdrantClient(path=str(root / "qdrant"))) as qdrant:
        qdrant.create_collection(COLLECTION, vectors_config=VectorParams(size=2, distance=Distance.COSINE))
        qdrant.upsert(COLLECTION, [
            PointStruct(id=points[0], vector=[1., 0.], payload={
                "subject_id":"c", "material_id":original, "chunk_id":first_chunk, "content_hash":"first-bytes"}),
            PointStruct(id=points[1], vector=[0., 1.], payload={
                "subject_id":"c", "material_id":other, "chunk_id":second_chunk, "content_hash":"other-bytes"}),
        ])
    return api, root, factory, path, points


URI = "/api/v1/subjects/c/resources/legacy-indexed"
DELETION = {"request_id": "legacy-delete"}


def indexed_points(root):
    with closing(QdrantClient(path=str(root / "qdrant"))) as client:
        return {record.id for record in client.scroll(COLLECTION, with_payload=False)[0]}


def test_legacy_cleanup_keeps_shared_graph_and_unrelated_points(legacy):
    api, root, db_factory, path, points = legacy
    assert api.get(URI).status_code == 200
    reply = api.request("DELETE", URI, json=DELETION)
    assert reply.status_code == 204, reply.text
    assert not path.exists() and indexed_points(root) == {points[1]}
    assert api.get(URI).status_code == 404
    with db_factory() as db:
        assert db.get(ConceptNode, "shared-topic").evidence_count == 1
        assert db.get(GraphEvidence, "other-evidence") and not db.get(GraphEvidence, "old-evidence")
        assert not db.get(ConceptEdge, "legacy-file-edge")
        assert not db.get(ConceptNode, "legacy-file-node")
        assert db.get(SubjectChunk, "old-second") and not db.get(SubjectChunk, "old-first")
    assert not api.post("/api/v1/subjects/c/search", json={"query":"photosynthesis"}).json()["items"]
    path.write_bytes(b"an unrelated replacement generation")
    assert api.request("DELETE", URI, json=DELETION).status_code == 204
    assert path.read_bytes() == b"an unrelated replacement generation"


def test_interruption_reuses_plan_after_restart_without_deleting_replacement(legacy, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.api.v1 import create_app
    from backend.application.owned_workspace import OwnedWorkspace

    api, root, db_factory, path, points = legacy
    real_unlink = Path.unlink

    def blocked(self, *args, **kwargs):
        if self == path:
            raise PermissionError("synthetic file lock")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", blocked)
    reply = api.request("DELETE", URI, json=DELETION)
    assert reply.status_code == 409 and reply.json()["code"] == "RESOURCE_CLEANUP_PENDING"
    with db_factory() as db:
        assert db.get(WorkspaceRequest, ("actor", "legacy-delete"))
        assert not db.get(Material, "legacy-indexed")
    assert indexed_points(root) == {points[1]} and path.is_file()
    monkeypatch.setattr(Path, "unlink", real_unlink)
    with TestClient(create_app(workspace_service=OwnedWorkspace(db_factory, "actor", root)),
                    base_url="http://127.0.0.1") as restarted:
        assert restarted.request("DELETE", URI, json=DELETION).status_code == 204
    assert not path.exists()


@pytest.mark.parametrize("conflict", ["foreign-vector", "wrong-filename", "remote-config", "unconfirmed", "changed-file", "stale-fts"])
def test_unverified_legacy_stays_intact(legacy, monkeypatch, conflict):
    api, root, db_factory, path, points = legacy
    if conflict == "foreign-vector":
        with closing(QdrantClient(path=str(root / "qdrant"))) as client:
            client.upsert(COLLECTION, [PointStruct(id=points[0], vector=[1., 0.], payload={
                "subject_id":"b", "material_id":"legacy-indexed", "chunk_id":"old-first", "content_hash":"first-bytes"})])
    elif conflict == "wrong-filename":
        with db_factory.begin() as db:
            db.get(Material, "legacy-indexed").file_path = str(root / "materials" / "a_Lecture.pdf")
    elif conflict == "remote-config":
        monkeypatch.setenv("QDRANT_URL", "https://example.invalid")
    elif conflict == "unconfirmed":
        monkeypatch.delenv("KESTREL_LEGACY_LOCAL_CLEANUP")
    elif conflict == "stale-fts":
        from sqlalchemy import text
        with db_factory.begin() as db:
            db.execute(text("DROP TRIGGER subject_chunks_ad"))
            db.execute(text("CREATE TRIGGER subject_chunks_ad AFTER DELETE ON subject_chunks BEGIN SELECT 1; END"))
    else:
        path.write_bytes(b"new bytes")
    reply = api.request("DELETE", URI, json=DELETION)
    assert reply.status_code == 409, reply.text
    with db_factory() as db:
        assert db.get(Material, "legacy-indexed") and db.get(SubjectChunk, "old-first")
        assert not db.get(WorkspaceRequest, ("actor", "legacy-delete"))
    assert path.is_file() and indexed_points(root) == set(points)

def test_vector_failure_leaves_durable_plan_and_refuses_reassigned_point(legacy, monkeypatch):
    api, root, db_factory, path, points = legacy
    uri = "/api/v1/subjects/b/resources/legacy-indexed"
    assert api.request("DELETE", uri, json={"request_id":"foreign"}).status_code == 404
    original = QdrantClient.delete

    def locked(*args, **kwargs):
        raise OSError("synthetic index interruption")

    monkeypatch.setattr(QdrantClient, "delete", locked)
    reply = api.request("DELETE", URI, json=DELETION)
    assert reply.status_code == 409 and reply.json()["code"] == "RESOURCE_CLEANUP_PENDING"
    assert path.is_file() and indexed_points(root) == set(points)
    assert api.get(URI).status_code == 404
    with db_factory() as db:
        assert db.get(WorkspaceRequest, ("actor", "legacy-delete"))
    monkeypatch.setattr(QdrantClient, "delete", original)
    with closing(QdrantClient(path=str(root / "qdrant"))) as client:
        client.upsert(COLLECTION, [PointStruct(id=points[0], vector=[1., 0.], payload={
            "subject_id":"c", "material_id":"other-legacy", "chunk_id":"old-first", "content_hash":"first-bytes"})])
    reply = api.request("DELETE", URI, json=DELETION)
    assert reply.status_code == 409 and reply.json()["code"] == "RESOURCE_CLEANUP_PENDING"
    assert indexed_points(root) == set(points) and path.is_file()


def test_desktop_retry_uses_original_id_after_restart_only_for_same_subject(tmp_path, monkeypatch):
    from app.workers.workspace_client import WorkspaceClient, WorkspaceClientError

    settings = {"KESTREL_API_ACTOR_ID":"actor", "KESTREL_DATA_ROOT":str(tmp_path)}
    calls = []

    def first(self, method, route, body):
        calls.append((method, route, body))
        raise WorkspaceClientError("File busy", 409, "RESOURCE_CLEANUP_PENDING")

    monkeypatch.setattr(WorkspaceClient, "_request", first)
    with pytest.raises(WorkspaceClientError, match="File busy"):
        WorkspaceClient("actor", settings).delete_resource("c", "legacy-indexed")

    def second(self, method, route, body):
        calls.append((method, route, body))
        return None

    monkeypatch.setattr(WorkspaceClient, "_request", second)
    recovered = WorkspaceClient("actor", settings)
    with pytest.raises(WorkspaceClientError, match="belongs"):
        recovered.resume_resource_deletion("other")
    recovered.resume_resource_deletion("c")
    assert len(calls) == 2 and calls[0] == calls[1]
    with pytest.raises(WorkspaceClientError, match="no pending"):
        recovered.resume_resource_deletion("c")

def test_pending_cleanup_does_not_unlink_an_identical_replacement_file(legacy, monkeypatch):
    api, root, _, path, points = legacy
    real_unlink = Path.unlink

    def locked(self, *args, **kwargs):
        if self == path:
            raise PermissionError("locked synthetic PDF")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", locked)
    reply = api.request("DELETE", URI, json=DELETION)
    assert reply.status_code == 409 and reply.json()["code"] == "RESOURCE_CLEANUP_PENDING"
    original = path.read_bytes()
    new_file = path.with_name("replacement.pdf")
    new_file.write_bytes(original)
    monkeypatch.setattr(Path, "unlink", real_unlink)
    new_file.replace(path)
    reply = api.request("DELETE", URI, json=DELETION)
    assert reply.status_code == 409 and reply.json()["code"] == "RESOURCE_CLEANUP_PENDING"
    assert path.read_bytes() == original and indexed_points(root) == {points[1]}
