"""Owned multipart resource endpoints. Upload bytes are capped before decoding."""
from urllib.parse import quote

from fastapi import Depends, Header, Query, Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException
from starlette.formparsers import MultiPartException

from backend.application.material_artifacts import MAX_UPLOAD
from backend.application.owned_resources import OwnedResources
from backend.application.owned_workspace import WorkspaceError
from shared.contracts.owned_workspace import ResourcePage, ResourceSummary, SubjectMutation, WorkspaceId
from .v1 import _require_local_origin


class UploadLimit(MultiPartException):
    pass


def register_resource_routes(app, workspace, require_json, call):
    service = OwnedResources(workspace)
    prefix = '/api/v1/subjects/{subject_id}/resources'
    boundary = [Depends(_require_local_origin)]

    @app.get(prefix, response_model=ResourcePage, dependencies=boundary)
    def resources(subject_id: WorkspaceId, after: WorkspaceId | None = None, limit: int = Query(50, ge=1, le=100)):
        return call(service.list, subject_id, after, limit)

    @app.get(prefix + '/{material_id}', response_model=ResourceSummary, dependencies=boundary)
    def detail(subject_id: WorkspaceId, material_id: WorkspaceId):
        return call(service.detail, subject_id, material_id)

    @app.post(prefix + '/{material_id}/index', response_model=ResourceSummary,
              dependencies=[Depends(require_json)])
    def index(subject_id: WorkspaceId, material_id: WorkspaceId, payload: SubjectMutation):
        from backend.application.owned_indexing import index_resource
        return call(index_resource, workspace, subject_id, material_id, payload)

    @app.post(prefix, response_model=ResourceSummary, status_code=201, dependencies=boundary)
    async def upload(subject_id: WorkspaceId, request: Request, idempotency_key: WorkspaceId = Header()):
        authorized = await run_in_threadpool(call, service.check_subject, subject_id)
        if authorized is not None:
            return authorized
        if request.headers.get('content-type','').partition(';')[0].strip().lower() != 'multipart/form-data':
            return call(fail, 415, 'UNSUPPORTED_UPLOAD', 'Send a multipart file named file.')

        used = 0
        async def limited_receive():
            nonlocal used
            message = await request.receive()
            used += len(message.get('body', b''))
            if used > MAX_UPLOAD + 65536:
                raise UploadLimit('Resource exceeds the upload limit.')
            return message

        # A scope without an app lets the parser surface UploadLimit distinctly
        # while closing open upload handles on parser errors.
        guarded = Request({key:value for key,value in request.scope.items() if key != 'app'}, receive=limited_receive)
        try:
            async with guarded.form(max_files=1, max_fields=0, max_part_size=8192) as form:
                file = form.get('file')
                if not isinstance(file, UploadFile):
                    return call(fail, 422,'INVALID_UPLOAD','Send exactly one file named file.')
                return await run_in_threadpool(call, service.upload, subject_id, idempotency_key,
                                               file.filename, file.content_type, file.file)
        except UploadLimit:
            return call(fail,413,'UPLOAD_TOO_LARGE','Resource exceeds the 20 MiB upload limit.')
        except (MultiPartException, HTTPException, ValueError):
            return call(fail,422,'INVALID_UPLOAD','The multipart upload could not be read.')

    @app.get(prefix + '/{material_id}/content', dependencies=boundary)
    def content(subject_id: WorkspaceId, material_id: WorkspaceId):
        result = call(service.download, subject_id, material_id)
        if not isinstance(result, tuple):
            return result
        filename, mime, data = result
        return Response(data, media_type=mime, headers={
            'Content-Disposition': "attachment; filename*=UTF-8''" + quote(filename, safe=''),
            'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
        })

    @app.delete(prefix + '/{material_id}', status_code=204, dependencies=[Depends(require_json)])
    def delete(subject_id: WorkspaceId, material_id: WorkspaceId, payload: SubjectMutation):
        result = call(service.delete, subject_id, material_id, payload)
        return Response(status_code=204) if result is None else result


def fail(status, code, detail):
    raise WorkspaceError(status, code, detail)
