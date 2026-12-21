"""Opt-in routes. Existing stateless composition is unchanged."""
from hashlib import sha256
import json
import re

from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool
from sqlalchemy.exc import SQLAlchemyError

from backend.application.media_jobs import MediaJobError
from shared.contracts.owned_media import MAX_BODY, ROOT, MediaId, SubmitMedia, normalize
from .v1 import _require_local_json, _require_local_origin

ERRORS = {
    "not_found": 404, "intent_conflict": 409, "illegal_state": 409,
    "artifact_unavailable": 410, "executor_unavailable": 503,
}


def _guard(request: Request):
    _require_local_origin(request)
    if request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
        raise HTTPException(403, "Cross-origin requests are not supported.")


def _view(row):
    payload = json.loads(row.payload)
    return {
        "job_id": row.id, "request_id": row.request_id, "kind": row.kind, "target": row.target,
        "state": row.state, "error_code": row.error_code,
        "subject_id": payload.get("subject_id"), "notebook_id": payload.get("notebook_id"),
        "session_id": payload.get("session_id"), "canvas_revision": payload.get("canvas_revision"),
        "artifacts": [{"id": key, **meta} for key, meta in json.loads(row.result or "{}").items()],
    }


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except MediaJobError as error:
        raise HTTPException(ERRORS.get(error.code, 500), error.code) from None
    except SQLAlchemyError:
        raise HTTPException(503, "media_storage_unavailable") from None


def register_media_routes(app, jobs, artifacts, configured_kinds=()):
    actor_binding = sha256(jobs.actor.encode("utf-8")).hexdigest()

    def actor_matches(request: Request):
        expected = request.headers.get("x-kestrel-media-actor")
        if expected is not None and expected != actor_binding:
            raise HTTPException(403, "media_actor_mismatch")

    boundary = [Depends(_guard), Depends(actor_matches)]

    @app.get(ROOT + "/capabilities", dependencies=boundary)
    def capabilities():
        return {"target": "local", "configured_kinds": sorted(configured_kinds),
                "provider_availability": "not_checked"}

    @app.post(ROOT + "/jobs", dependencies=[*boundary, Depends(_require_local_json)])
    async def submit(request: Request):
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > MAX_BODY:
                raise HTTPException(413, "media_input_too_large")
            raw.extend(chunk)

        def submit_sync():
            try:
                envelope = SubmitMedia.model_validate_json(raw)
                payload = normalize(envelope)
                # Reject NaN/Inf and over-deep input before persisting/canonicalizing.
                json.dumps(payload, allow_nan=False)
            except Exception:
                raise HTTPException(422, "invalid_media_input") from None
            job_id, is_new = _call(jobs.submit, envelope.request_id, envelope.kind, envelope.target, payload,
                                   accept_new=envelope.kind in configured_kinds)
            return JSONResponse(_view(_call(jobs.get, job_id)), status_code=202 if is_new else 200,
                                headers={"Cache-Control": "no-store"})

        return await run_in_threadpool(submit_sync)

    @app.get(ROOT + "/requests/{request_id}", dependencies=boundary)
    def by_request(request_id: MediaId):
        return JSONResponse(_view(_call(jobs.by_request, request_id)), headers={"Cache-Control": "no-store"})

    @app.get(ROOT + "/jobs/{job_id}", dependencies=boundary)
    def status(job_id: MediaId):
        return JSONResponse(_view(_call(jobs.get, job_id)), headers={"Cache-Control": "no-store"})

    @app.post(ROOT + "/jobs/{job_id}/cancel", dependencies=[*boundary, Depends(_require_local_json)])
    def cancel(job_id: MediaId):
        _call(jobs.cancel, job_id)
        return status(job_id)

    @app.post(ROOT + "/jobs/{job_id}/acknowledge", dependencies=[*boundary, Depends(_require_local_json)])
    def acknowledge(job_id: MediaId):
        _call(jobs.acknowledge, job_id)
        return status(job_id)



    @app.api_route(ROOT + "/jobs/{job_id}/artifacts/{artifact_id}", methods=["GET", "HEAD"], dependencies=boundary)
    def artifact(request: Request, job_id: MediaId, artifact_id: MediaId):
        data, mime, extension = _call(artifacts.read, _call(jobs.get, job_id), artifact_id)
        length = len(data)
        headers = {"Accept-Ranges": "bytes", "Cache-Control": "no-store",
                   "X-Content-Type-Options": "nosniff",
                   "Content-Disposition": f'attachment; filename="kestrel-media.{extension}"'}
        byte_range = request.headers.get("range")
        code = 200
        if byte_range:
            value = re.fullmatch(r"bytes=([0-9]{0,10})-([0-9]{0,10})", byte_range)
            if not value or not any(value.groups()):
                return Response(status_code=416, headers={"Content-Range": f"bytes */{length}"})
            first, last = value.groups()
            if first:
                start = int(first)
                end = min(length - 1, int(last)) if last else length - 1
            else:
                start, end = max(0, length - int(last)), length - 1
            if start > end:
                return Response(status_code=416, headers={"Content-Range": f"bytes */{length}"})
            headers["Content-Range"] = f"bytes {start}-{end}/{length}"
            code = 206
            data = data[start:end + 1]
        headers["Content-Length"] = str(len(data))
        return Response(data if request.method == "GET" else b"", status_code=code,
                        media_type=mime, headers=headers)
