"""Owned file metadata and storage. Registration does not run ingestion."""
import hashlib
import os
from pathlib import Path
import uuid

from sqlalchemy import select

from backend.infrastructure.persistence.database import GraphEvidence, Material, SubjectChunk
from backend.infrastructure.persistence.materials import new_material
from shared.contracts.owned_workspace import ResourcePage, ResourceSummary

from .material_artifacts import MAX_UPLOAD, MIME_EXTENSIONS, artifact_root, managed_path, read_bounded
from .owned_workspace import WorkspaceError
from .workspace_deletion import has_active_media, has_uncertain_tutor, remove_indexed_pdf_derivatives, tutor_delete_guard


class OwnedResources:
    def __init__(self, workspace):
        self.workspace = workspace

    def _authorize(self, db, subject_id):
        self.workspace._authorize_actor(db)
        self.workspace._subject(db, subject_id)

    def check_subject(self, subject_id):
        with self.workspace.Session() as db:
            self._authorize(db, subject_id)

    @staticmethod
    def _resource(db, subject_id, material_id):
        row = db.scalar(select(Material).where(Material.id == material_id, Material.subject_id == subject_id))
        if row is None:
            raise WorkspaceError(404,'RESOURCE_NOT_FOUND','Resource not found.')
        return row

    @staticmethod
    def _summary(row):
        return ResourceSummary(id=row.id, subject_id=row.subject_id, filename=row.filename,
            resource_type=row.resource_type, mime_type=row.mime_type, file_size=row.file_size,
            created_at=row.created_at, ingestion_status=row.ingestion_status, chunk_count=row.chunk_count)

    def list(self, subject_id, after, limit):
        with self.workspace.Session() as db:
            self._authorize(db, subject_id)
            q = select(Material).where(Material.subject_id == subject_id)
            if after is not None:
                q = q.where(Material.id > after)
            rows = list(db.scalars(q.order_by(Material.id).limit(limit + 1)))
            return ResourcePage(items=[self._summary(row) for row in rows[:limit]],
                                next_after=rows[limit - 1].id if len(rows) > limit else None)

    def detail(self, subject_id, material_id):
        with self.workspace.Session() as db:
            self._authorize(db, subject_id)
            return self._summary(self._resource(db, subject_id, material_id))

    def _path(self, row):
        extension = MIME_EXTENSIONS.get(row.mime_type)
        folder = artifact_root(self.workspace.root)
        candidate = managed_path(folder, row.id, extension)
        if str(candidate) != row.file_path:
            raise WorkspaceError(409,'ARTIFACT_UNMANAGED',
                                 'Only workspace-managed artifacts can be accessed through this route.')
        return candidate

    def _require_file(self, row):
        path = self._path(row)
        if not path.is_file():
            raise WorkspaceError(409,'ARTIFACT_MISSING','The stored artifact is unavailable.')
        return path

    def upload(self, subject_id, request_id, filename, mime, source):
        self.check_subject(subject_id)
        stage, size, digest, kind, extension = read_bounded(source,self.workspace.root,filename,mime)
        final = material_id = None
        try:
            with self.workspace.Session() as db:
                self.workspace._begin_write(db)
                self._authorize(db, subject_id)
                value = {'subject_id':subject_id, 'filename':filename, 'mime':mime,'content':digest}
                prior = self.workspace._receipt(db, request_id, 'RESOURCE_UPLOAD', value)
                if prior is not None:
                    row = self._resource(db, subject_id, prior.target_id)
                    self._require_file(row)
                    return self._summary(row)
                row = db.scalar(select(Material).where(Material.subject_id == subject_id,
                                                       Material.filename == filename).order_by(Material.id).limit(1))
                if row is not None:
                    if row.content_hash != digest or row.mime_type != mime:
                        raise WorkspaceError(409,'RESOURCE_NAME_CONFLICT','A different resource already uses this name.')
                    self._require_file(row)
                else:
                    material_id = uuid.uuid4().hex
                    final = managed_path(artifact_root(self.workspace.root), material_id, extension)
                    # Hard-link the closed, flushed staging file into its private
                    # destination. This cannot replace an existing destination.
                    os.link(stage, final)
                    row = new_material(db, subject_id, filename, str(final), kind,
                        material_id=material_id, mime_type=mime, file_size=size,
                        content_hash=digest, ingestion_status='STORED', chunk_count=0)
                self.workspace._receipt(db, request_id, 'RESOURCE_UPLOAD', value, row.id)
                result = self._summary(row)
                db.commit()
                return result
        except Exception:
            if final is not None:
                # Only remove our own newly linked artifact after proving the DB
                # has no committed row. A failed read leaves the artifact inert.
                try:
                    with self.workspace.Session() as check:
                        if check.get(Material, material_id) is None and final.samefile(stage):
                            final.unlink()
                except OSError:
                    pass
                except Exception:
                    pass
            raise
        finally:
            try:
                stage.unlink(missing_ok=True)
            except OSError:
                pass  # inert staging artifact, never returned by the API

    def download(self, subject_id, material_id):
        with self.workspace.Session() as db:
            self._authorize(db, subject_id)
            row = self._resource(db, subject_id, material_id)
            path = self._require_file(row)
            try:
                with path.open('rb') as file:
                    data = file.read(MAX_UPLOAD + 1)
            except FileNotFoundError as error:
                raise WorkspaceError(409,'ARTIFACT_MISSING','The stored artifact is unavailable.') from error
            if (len(data) > MAX_UPLOAD or len(data) != row.file_size
                    or hashlib.sha256(data).hexdigest() != row.content_hash):
                raise WorkspaceError(409,'ARTIFACT_CHANGED','The stored artifact does not match its metadata.')
            return row.filename, row.mime_type, data

    def delete(self, subject_id, material_id, payload):
        with tutor_delete_guard(self.workspace):
            return self._delete(subject_id, material_id, payload)

    def _delete(self, subject_id, material_id, payload):
        from . import legacy_resource_cleanup as legacy

        digest = None
        deferred_legacy = False
        with self.workspace.Session() as db:
            self.workspace._begin_write(db)
            self.workspace._authorize_actor(db)
            value = {'subject_id':subject_id, 'material_id':material_id}
            prior = self.workspace._receipt(db, payload.request_id, 'RESOURCE_DELETE', value)
            if prior and prior.target_id.startswith(legacy.PREFIX):
                legacy.finish(db, self.workspace, subject_id, material_id, prior)
                db.commit()
                return
            if prior:
                # Receipt retains the exact extension for retrying file cleanup.
                recorded, _, digest = prior.target_id.partition('#')
                extension = Path(recorded).suffix
                path = managed_path(artifact_root(self.workspace.root), material_id, extension)
                if recorded != path.name:
                    raise WorkspaceError(409, 'RESOURCE_EVIDENCE_CONFLICT', 'The deletion receipt does not match its artifact.')
            else:
                self.workspace._subject(db, subject_id)
                row = self._resource(db, subject_id, material_id)
                if has_active_media(db, self.workspace.actor, material_id=material_id):
                    raise WorkspaceError(409, 'DELETION_BLOCKED_BY_WORK', 'Resolve the active or uncertain media job first.')
                indexed = (row.ingestion_status != 'STORED' or row.chunk_count
                           or db.scalar(select(SubjectChunk.id).where(SubjectChunk.material_id == material_id).limit(1))
                           or db.scalar(select(GraphEvidence.id).where(GraphEvidence.material_id == material_id).limit(1)))
                legacy_candidate = (indexed and self.workspace.root is not None
                    and os.environ.get("KESTREL_LEGACY_LOCAL_CLEANUP") == "exclusive"
                    and Path(row.file_path).parent == Path(self.workspace.root).resolve() / "materials")
                if legacy_candidate:
                    if (has_uncertain_tutor(db, self.workspace.actor, subject_id)
                            or has_active_media(db, self.workspace.actor, subject_id=subject_id)):
                        raise WorkspaceError(409, 'DELETION_BLOCKED_BY_WORK', 'Resolve active or uncertain work first.')
                    plan = legacy.prepare(db, self.workspace, row)
                    remove_indexed_pdf_derivatives(db, self.workspace.actor, row, legacy=True)
                    self.workspace._receipt(db, payload.request_id, 'RESOURCE_DELETE', value, plan)
                    deferred_legacy = True
                else:
                    if indexed:
                        remove_indexed_pdf_derivatives(db, self.workspace.actor, row)
                    path = self._path(row)
                    digest = row.content_hash
                    self.workspace._receipt(db, payload.request_id, 'RESOURCE_DELETE', value, path.name + '#' + (digest or ''))
                db.delete(row)
                if deferred_legacy:
                    db.flush()
                    legacy.verify_fts_removed(db, plan)
                db.commit()
        if deferred_legacy:
            # Same durable receipt path is exercised on first attempt and replay.
            return self._delete(subject_id, material_id, payload)
        try:
            if digest and path.is_file():
                with path.open('rb') as stream:
                    if hashlib.sha256(stream.read(MAX_UPLOAD + 1)).hexdigest() != digest:
                        raise WorkspaceError(409, 'RESOURCE_CLEANUP_PENDING',
                                             'The file no longer matches the deletion plan; it was not removed.')
            path.unlink(missing_ok=True)
        except OSError as error:
            raise WorkspaceError(409,'RESOURCE_CLEANUP_PENDING',
                                 'Metadata is deleted; retry this same request to finish file cleanup.') from error
