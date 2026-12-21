import hashlib
import json
import uuid
from sqlalchemy import text
from .api_state import ApiBoardHead, ApiBoardSnapshot, ApiRequestReceipt


class ApiStateConflict(Exception):
    pass


class ApiRequestUnresolved(Exception):
    def __init__(self, code):
        self.code = code


def normalized_request(request):
    return request.model_dump(mode='json', exclude={'created_at'})


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class ApiStateRepository:
    def __init__(self, session_factory):
        self.Session = session_factory

    @staticmethod
    def _write_lock(db):
        if db.get_bind().dialect.name == 'sqlite':
            db.execute(text('BEGIN IMMEDIATE'))

    def current_snapshot(self, actor, notebook):
        with self.Session() as db:
            head = db.get(ApiBoardHead, (actor, notebook))
            if head is None:
                return dict(snapshot_id=None, canvas_revision=None)
            snapshot = db.get(ApiBoardSnapshot, head.snapshot_id)
            return dict(snapshot_id=snapshot.id, canvas_revision=snapshot.canvas_revision)

    def publish(self, request, expected_snapshot_id):
        body = normalized_request(request)
        body.pop('snapshot_id', None)
        body.pop('expected_snapshot_id', None)
        digest = fingerprint(dict(body=body, expected_snapshot_id=expected_snapshot_id))
        with self.Session() as db:
            self._write_lock(db)
            existing = db.query(ApiBoardSnapshot).filter_by(actor_id=request.user_id, publication_id=request.request_id).first()
            if existing:
                if existing.fingerprint != digest:
                    raise ApiStateConflict()
                return dict(snapshot_id=existing.id, canvas_revision=existing.canvas_revision)
            key = (request.user_id, request.notebook_id)
            head = db.get(ApiBoardHead, key)
            if (head.snapshot_id if head else None) != expected_snapshot_id:
                raise ApiStateConflict()
            token = str(uuid.uuid4())
            snapshot = ApiBoardSnapshot(id=token, actor_id=request.user_id, notebook_id=request.notebook_id,
                session_id=request.session_id, attempt_id=request.attempt_id, publication_id=request.request_id,
                fingerprint=digest, canvas_revision=request.canvas_revision,
                context_json=json.dumps(body.get('canvas_context'), sort_keys=True))
            db.add(snapshot); db.flush()
            if head:
                head.snapshot_id = token
            else:
                db.add(ApiBoardHead(actor_id=request.user_id, notebook_id=request.notebook_id, snapshot_id=token))
            db.commit()
            return dict(snapshot_id=token, canvas_revision=request.canvas_revision)

    def begin_request(self, request, require_snapshot):
        digest = fingerprint(normalized_request(request))
        key = (request.user_id, request.request_id)
        with self.Session() as db:
            self._write_lock(db)
            receipt = db.get(ApiRequestReceipt, key)
            if receipt:
                if receipt.fingerprint != digest:
                    raise ApiStateConflict()
                if receipt.status == 'SUCCEEDED':
                    return receipt.response_json
                # Never guess whether a crashed/failed provider operation can be rerun.
                raise ApiRequestUnresolved(receipt.error_code or 'REQUEST_PENDING')
            token = getattr(request, 'snapshot_id', None)
            if require_snapshot or token:
                head = db.get(ApiBoardHead, (request.user_id, request.notebook_id))
                snapshot = db.get(ApiBoardSnapshot, token) if token else None
                if (head is None or snapshot is None or head.snapshot_id != token
                        or snapshot.actor_id != request.user_id or snapshot.notebook_id != request.notebook_id
                        or snapshot.session_id != request.session_id or snapshot.attempt_id != request.attempt_id
                        or snapshot.canvas_revision != request.canvas_revision
                        or json.loads(snapshot.context_json) != normalized_request(request).get('canvas_context')):
                    raise ApiStateConflict()
            db.add(ApiRequestReceipt(actor_id=request.user_id, request_id=request.request_id,
                notebook_id=request.notebook_id, attempt_id=request.attempt_id,
                fingerprint=digest, status='PENDING'))
            db.commit()
            return None

    def finish_request(self, request, response=None, error_code=None):
        with self.Session() as db:
            self._write_lock(db)
            receipt = db.get(ApiRequestReceipt, (request.user_id, request.request_id))
            if receipt is None or receipt.status != 'PENDING':
                raise ApiStateConflict()
            receipt.status = 'SUCCEEDED' if response is not None else 'FAILED'
            receipt.response_json = response.model_dump_json() if response is not None else None
            receipt.error_code = error_code
            db.commit()
