import hashlib
import json
import uuid
from sqlalchemy import text
from .api_state import ApiBoardHead, ApiBoardSnapshot, ApiRequestReceipt
from .learning import AttemptStatus, LearningSession, ProblemAttempt, SessionStatus


RECOVERY_SOURCE = 'OWNED_TUTOR_RECOVERY'


class ApiStateConflict(Exception):
    pass


def operation_fingerprint(request):
    mode = request.tutor_mode
    if mode in {'CHECK_STEP', 'AUTO_CHECK'}:
        mode = 'STEP'
    if mode in {'ASK', 'EXPLAIN'}:
        mode = 'GUIDANCE'
    return fingerprint({
        'notebook': request.notebook_id,
        'mode': mode,
        'text': ' '.join((request.recognized_content or request.user_query or '').split()),
    })


class ApiRequestUnresolved(Exception):
    def __init__(self, code):
        self.code = code


def normalized_request(request):
    value = request.model_dump(mode='json', exclude={'created_at'})
    # Preserve pre-native receipt fingerprints when no document scope was supplied.
    if value.get('material_id') is None:
        value.pop('material_id', None)
    return value


def snapshot_descriptor(request):
    body = normalized_request(request)
    return {
        'descriptor_version': 1,
        'canvas_context': body.get('canvas_context'),
        'semantic_block_id': request.semantic_block_id,
        'group_revision': request.group_revision,
    }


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
            if head:
                previous = db.get(ApiBoardSnapshot, head.snapshot_id)
                if (previous.session_id == request.session_id
                        and previous.attempt_id == request.attempt_id
                        and request.canvas_revision < previous.canvas_revision):
                    raise ApiStateConflict()
            token = str(uuid.uuid4())
            snapshot = ApiBoardSnapshot(id=token, actor_id=request.user_id, notebook_id=request.notebook_id,
                session_id=request.session_id, attempt_id=request.attempt_id, publication_id=request.request_id,
                fingerprint=digest, canvas_revision=request.canvas_revision,
                context_json=json.dumps(snapshot_descriptor(request), sort_keys=True))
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
                if receipt.abandonment:
                    raise ApiRequestUnresolved('REQUEST_ABANDONED')
                if receipt.status == 'SUCCEEDED':
                    return receipt.response_json
                # Never guess whether a crashed/failed provider operation can be rerun.
                if receipt.status == 'PENDING':
                    raise ApiRequestUnresolved('LEGACY_REQUEST_UNCERTAIN')
                raise ApiRequestUnresolved(receipt.error_code or 'REQUEST_PENDING')
            base = db.query(ApiRequestReceipt).filter_by(actor_id=request.user_id)
            # An old PENDING receipt contains no verifiable intent key or
            # execution evidence. Switching attempts in its notebook cannot
            # establish independent work or fence the older executable.
            if base.filter_by(notebook_id=request.notebook_id, status='PENDING', abandonment=None).first():
                raise ApiRequestUnresolved('LEGACY_REQUEST_UNCERTAIN')
            if base.filter_by(attempt_id=request.attempt_id, abandonment='OUTCOME_UNCERTAIN').first():
                raise ApiRequestUnresolved('ATTEMPT_UNCERTAIN')
            intent = operation_fingerprint(request)
            matching = base.filter_by(intent_key=intent)
            if matching.filter(ApiRequestReceipt.abandonment.is_not(None)).first():
                raise ApiRequestUnresolved('REQUEST_ABANDONED')
            unresolved = ApiRequestReceipt.status.in_(('PENDING', 'QUEUED', 'RUNNING'))
            failed_unknown = (ApiRequestReceipt.status == 'FAILED') & (
                ApiRequestReceipt.error_code.is_(None) | ApiRequestReceipt.error_code.not_in(
                    ('PROVIDER_NOT_CONFIGURED', 'STALE_BEFORE_EXECUTION')))
            if matching.filter(ApiRequestReceipt.abandonment.is_(None), unresolved | failed_unknown).first():
                raise ApiRequestUnresolved('REQUEST_PENDING')
            if base.filter_by(attempt_id=request.attempt_id, abandonment=None).filter(
                    unresolved | failed_unknown).first():
                raise ApiRequestUnresolved('REQUEST_PENDING')
            token = getattr(request, 'snapshot_id', None)
            if require_snapshot or token:
                head = db.get(ApiBoardHead, (request.user_id, request.notebook_id))
                snapshot = db.get(ApiBoardSnapshot, token) if token else None
                if (head is None or snapshot is None or head.snapshot_id != token
                        or snapshot.actor_id != request.user_id or snapshot.notebook_id != request.notebook_id
                        or snapshot.session_id != request.session_id or snapshot.attempt_id != request.attempt_id
                        or snapshot.canvas_revision != request.canvas_revision
                        or json.loads(snapshot.context_json or 'null') != snapshot_descriptor(request)):
                    raise ApiStateConflict()
            db.add(ApiRequestReceipt(actor_id=request.user_id, request_id=request.request_id,
                notebook_id=request.notebook_id, attempt_id=request.attempt_id,
                fingerprint=digest, intent_key=intent, status='QUEUED'))
            db.commit()
            return None

    def read_receipt(self, request):
        """Read the matching operation without reserving or executing anything."""
        key = (request.user_id, request.request_id)
        with self.Session() as db:
            receipt = db.get(ApiRequestReceipt, key)
            if receipt is None:
                return None
            if (receipt.notebook_id != request.notebook_id or receipt.attempt_id != request.attempt_id
                    or receipt.fingerprint != fingerprint(normalized_request(request))):
                raise ApiStateConflict()
            return receipt.status, receipt.response_json, receipt.error_code, receipt.abandonment

    def mark_running(self, request):
        with self.Session() as db:
            self._write_lock(db)
            receipt = db.get(ApiRequestReceipt, (request.user_id, request.request_id))
            if receipt is None or receipt.status != 'QUEUED' or receipt.abandonment:
                raise ApiStateConflict()
            receipt.status = 'RUNNING'
            db.commit()

    def abandon_request(self, request):
        # Serialize with reservations, and require the service execution lock.
        digest = fingerprint(normalized_request(request))
        key = (request.user_id, request.request_id)
        with self.Session() as db:
            self._write_lock(db)
            receipt = db.get(ApiRequestReceipt, key)
            if receipt is None:
                receipt = ApiRequestReceipt(actor_id=request.user_id, request_id=request.request_id,
                    notebook_id=request.notebook_id, attempt_id=request.attempt_id,
                    fingerprint=digest, status='NOT_STARTED')
                db.add(receipt)
            elif receipt.fingerprint != digest:
                raise ApiStateConflict()
            elif receipt.abandonment or receipt.status == 'SUCCEEDED':
                return
            elif receipt.status == 'PENDING':
                # Previous deployments did not own the execution lock.
                raise ApiRequestUnresolved('LEGACY_REQUEST_UNCERTAIN')

            before_work = receipt.status in {'NOT_STARTED', 'QUEUED'} or (
                receipt.status == 'FAILED' and receipt.error_code in {
                    'PROVIDER_NOT_CONFIGURED', 'STALE_BEFORE_EXECUTION',
                })
            receipt.abandonment = 'BEFORE_EXECUTION' if before_work else 'OUTCOME_UNCERTAIN'
            receipt.intent_key = operation_fingerprint(request)
            db.commit()

    def continue_after_abandonment(self, request):
        """Allocate an empty attempt. Never reopen, edit, or replay the old work."""
        key = (request.user_id, request.request_id)
        with self.Session() as db:
            self._write_lock(db)
            receipt = db.get(ApiRequestReceipt, key)
            if receipt is None:
                raise ApiRequestUnresolved('RECOVERY_NOT_AVAILABLE')
            if (receipt.notebook_id != request.notebook_id or receipt.attempt_id != request.attempt_id
                    or receipt.fingerprint != fingerprint(normalized_request(request))):
                raise ApiStateConflict()
            if (receipt.abandonment != 'OUTCOME_UNCERTAIN' or receipt.status not in {'RUNNING', 'FAILED'}
                    or receipt.intent_key != operation_fingerprint(request)):
                raise ApiRequestUnresolved('RECOVERY_NOT_AVAILABLE')
            session = db.get(LearningSession, request.session_id)
            old = db.get(ProblemAttempt, request.attempt_id)
            if (session is None or session.user_id != request.user_id or session.notebook_id != request.notebook_id
                    or session.status != SessionStatus.ACTIVE or old is None or old.learning_session_id != session.id):
                raise ApiRequestUnresolved('RECOVERY_NOT_AVAILABLE')
            identity = json.dumps([request.user_id, request.notebook_id, session.id, old.id])
            replacement_id = str(uuid.uuid5(uuid.NAMESPACE_URL, 'kestrel:owned-tutor-continue:' + identity))
            replacement = db.get(ProblemAttempt, replacement_id)
            if replacement is None:
                db.add(ProblemAttempt(id=replacement_id, learning_session_id=session.id,
                                      source_type=RECOVERY_SOURCE, source_reference=old.id,
                                      status=AttemptStatus.IN_PROGRESS))
                db.commit()
            elif (replacement.learning_session_id != session.id or replacement.source_type != RECOVERY_SOURCE
                    or replacement.source_reference != old.id or replacement.status != AttemptStatus.IN_PROGRESS):
                raise ApiRequestUnresolved('RECOVERY_NOT_AVAILABLE')
            return replacement_id

    def finish_request(self, request, response=None, error_code=None):
        with self.Session() as db:
            self._write_lock(db)
            receipt = db.get(ApiRequestReceipt, (request.user_id, request.request_id))
            if receipt is None or receipt.status not in {'QUEUED', 'RUNNING'} or receipt.abandonment:
                raise ApiStateConflict()
            receipt.status = 'SUCCEEDED' if response is not None else 'FAILED'
            receipt.response_json = response.model_dump_json() if response is not None else None
            receipt.error_code = error_code
            db.commit()
