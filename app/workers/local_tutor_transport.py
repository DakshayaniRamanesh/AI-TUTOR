"""Opt-in desktop step-check transport to the trusted local tutor API."""
from contextlib import contextmanager
import hashlib
import http.client
import json
import os
from pathlib import Path
import uuid

from shared.contracts.tutoring import TutorResponse


_LIMIT = 2 * 1024 * 1024
_IDENTITY_FIELDS = (
    'request_id', 'subject_id', 'notebook_id', 'session_id', 'attempt_id',
    'canvas_revision', 'semantic_block_id',
)


class TutorTransportError(Exception):
    """A safe message for the existing desktop worker error path."""


@contextmanager
def _journal_lock(path):
    """Coordinate local desktop instances without deleting a lock file."""
    try:
        handle = path.with_suffix('.lock').open('a+b')
    except OSError as error:
        raise TutorTransportError('Could not acquire the local tutor journal.') from error
    with handle:
        try:
            handle.seek(0)
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise TutorTransportError('Another Check Step operation is already using the local tutor.') from error
        yield


def _loopback_post(port, path, body):
    connection = http.client.HTTPConnection('127.0.0.1', port, timeout=8)
    try:
        connection.request('POST', path, json.dumps(body).encode('utf-8'),
                           {'Content-Type': 'application/json'})
        response = connection.getresponse()
        raw = response.read(_LIMIT + 1)
        if len(raw) > _LIMIT:
            raise ValueError('oversized reply')
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError('invalid reply')
        return response.status, data
    finally:
        connection.close()


class LocalTutorTransport:
    def __init__(self, settings, post=_loopback_post):
        self.settings = settings
        self.post = post

    def _config(self, request, *, require_context=True):
        owner = self.settings.get('KESTREL_API_ACTOR_ID', '').strip()
        root_value = self.settings.get('KESTREL_DATA_ROOT', '')
        root = Path(root_value).expanduser()
        try:
            port = int(self.settings.get('KESTREL_TUTOR_API_PORT', '8765'))
        except ValueError:
            port = 0
        if (not owner or owner != request.user_id or not root_value or not root.is_absolute()
                or not root.is_dir() or not 1 <= port <= 65535):
            raise TutorTransportError('The local tutor needs an owned actor, an explicit data root, and a valid port.')
        if require_context and not all((request.notebook_id, request.session_id, request.attempt_id)):
            raise TutorTransportError('Open a notebook and start a learning attempt for the local tutor.')
        return port, root / ('desktop-tutor-pending-' + hashlib.sha256(owner.encode()).hexdigest() + '.json')

    def _call(self, port, path, body):
        try:
            return self.post(port, '/api/v1/' + path, body)
        except (OSError, http.client.HTTPException, ValueError) as error:
            raise TutorTransportError('The local tutor API did not return a usable response.') from error

    @staticmethod
    def _response(data, original):
        if any(data.get(key) != original.get(key) for key in (*_IDENTITY_FIELDS, 'snapshot_id', 'tutor_mode')):
            raise TutorTransportError('The local tutor returned a different request context.')
        try:
            return TutorResponse.model_validate({key: value for key, value in data.items() if key != 'snapshot_id'})
        except ValueError as error:
            raise TutorTransportError('The local tutor returned an invalid result.') from error

    @staticmethod
    def _clear(path):
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            raise TutorTransportError('Could not clear the local tutor journal safely.') from error

    @staticmethod
    def _journal_payload(path, actor):
        try:
            with path.open(encoding='utf-8') as pending:
                original = json.loads(pending.read(_LIMIT + 1))
            if not isinstance(original, dict) or original.get('user_id') != actor:
                raise ValueError('Unexpected operation owner')
        except (OSError, ValueError) as error:
            raise TutorTransportError('An earlier local tutor operation needs reconciliation. Nothing was submitted.') from error
        return original

    def _poll(self, port, path, new_body):
        original = self._journal_payload(path, new_body.get('user_id'))
        status, data = self._call(port, 'tutor/status', original)
        if status != 200 or any(data.get(key) != original.get(key) for key in (
            'request_id', 'snapshot_id', 'canvas_revision', 'semantic_block_id', 'group_revision',
        )):
            raise TutorTransportError('An earlier local tutor operation is still unresolved. Nothing was submitted.')
        state = data.get('state')
        if state == 'COMPLETED' and isinstance(data.get('response'), dict):
            result = self._response(data['response'], original)
            self._clear(path)
            if {k: v for k, v in original.items() if k != 'snapshot_id'} == new_body:
                return result
            raise TutorTransportError('The previous local tutor operation completed. No new request was sent.')
        if state == 'ABANDONED':
            if data.get('abandonment') == 'OUTCOME_UNCERTAIN':
                raise TutorTransportError('Earlier work is uncertain. Open its notebook and use /abandon-tutor to start a fresh attempt.')
            self._clear(path)
            raise TutorTransportError('The previous operation was abandoned. No new request was sent.')
        if state == 'REJECTED':
            self._clear(path)
            raise TutorTransportError('The previous local tutor operation was rejected. No new request was sent.')
        raise TutorTransportError('The earlier operation is unresolved. Use /abandon-tutor to abandon it explicitly.')

    def abandon_pending(self, request):
        port, path = self._config(request, require_context=False)
        with _journal_lock(path):
            if not path.exists():
                return self._recovery_feedback(request, 'There is no pending local tutor operation.')
            original = self._journal_payload(path, request.user_id)
            status, result = self._call(port, 'tutor/abandon', original)
            if status == 409:
                detail = {
                    'REQUEST_ACTIVE_OR_LOCKED': 'The tutor may still be running. Nothing was abandoned.',
                    'LEGACY_REQUEST_UNCERTAIN': 'This older request did not track execution. It remains blocked.',
                }.get(result.get('code'), 'The prior operation could not be safely abandoned.')
                raise TutorTransportError(detail)
            if status != 200 or any(result.get(key) != original.get(key) for key in (
                'request_id', 'snapshot_id', 'canvas_revision', 'semantic_block_id', 'group_revision',
            )):
                raise TutorTransportError('Could not verify abandonment. The original journal is unchanged.')
            if result.get('state') == 'COMPLETED' and isinstance(result.get('response'), dict):
                self._response(result['response'], original)
                text = 'The earlier operation had already completed. No work was cancelled or repeated.'
            elif result.get('state') == 'ABANDONED' and result.get('abandonment') == 'BEFORE_EXECUTION':
                text = 'Abandoned before tutor work began. You can start a different request.'
            elif result.get('state') == 'ABANDONED' and result.get('abandonment') == 'OUTCOME_UNCERTAIN':
                expected = ('notebook_id', 'session_id', 'attempt_id')
                if any(getattr(request, key) != original.get(key) for key in expected[:2]):
                    return self._recovery_feedback(request,
                        'Earlier work may have occurred. Return to the original notebook and session to continue.')
                reply_status, continuation = self._call(port, 'tutor/continue', original)
                new_id = continuation.get('continuation_attempt_id')
                if (reply_status != 200 or not isinstance(new_id, str) or not new_id
                        or new_id == original.get('attempt_id')
                        or any(continuation.get(key) != original.get(key) for key in ('request_id', *expected))):
                    raise TutorTransportError('Could not verify a fresh attempt. The original journal is unchanged.')
                if request.attempt_id not in (original.get('attempt_id'), new_id):
                    raise TutorTransportError('The open attempt does not match this recovery. The original journal is unchanged.')
                self._clear(path)
                return self._recovery_feedback(request,
                    'Earlier work may have occurred; it was not cancelled or repeated. A fresh attempt is ready for different work.',
                    attempt_id=new_id)
            else:
                raise TutorTransportError('No durable abandonment was confirmed.')
            self._clear(path)
            return self._recovery_feedback(request, text)

    @staticmethod
    def _recovery_feedback(request, text, *, attempt_id=None):
        return TutorResponse(request_id=request.request_id, tutor_mode='ASK', feedback_text=text, attempt_id=attempt_id)

    def process_request(self, request):
        port, path = self._config(request)
        with _journal_lock(path):
            return self._process_locked(request, port, path)

    def _process_locked(self, request, port, path):
        body = request.model_dump(mode='json', exclude={'created_at'})
        mode = body.get('tutor_mode')
        if mode not in {'CHECK_STEP', 'AUTO_CHECK', 'ASK', 'EXPLAIN'}:
            raise TutorTransportError('This tutor action is not enabled for the local API.')
        if path.exists():
            if mode == 'AUTO_CHECK':
                raise TutorTransportError('Use Check Step to review the earlier local tutor operation.')
            return self._poll(port, path, body)

        status, head = self._call(port, 'boards/snapshots/current', body)
        expected = head.get('snapshot_id')
        if status != 200 or (expected is not None and not isinstance(expected, str)):
            raise TutorTransportError('The local tutor API could not read the current notebook snapshot.')
        publication = {**body,
            'request_id': str(uuid.uuid5(uuid.NAMESPACE_URL, f'kestrel-check-step:{request.request_id}:{expected}')),
            'expected_snapshot_id': expected}
        status, snapshot = self._call(port, 'boards/snapshots', publication)
        token = snapshot.get('snapshot_id')
        if status != 200 or not isinstance(token, str) or not token or snapshot.get('canvas_revision') != body['canvas_revision']:
            raise TutorTransportError('The local tutor did not accept this canvas revision. No tutor operation was submitted.')
        original = {**body, 'snapshot_id': token}
        try:
            # Create exclusively; another worker may have reserved the desktop journal.
            with path.open('x', encoding='utf-8') as pending:
                json.dump(original, pending)
                pending.flush()
                os.fsync(pending.fileno())
        except OSError as error:
            raise TutorTransportError('Could not record the tutor operation safely. Nothing was submitted.') from error
        try:
            status, data = self._call(port, 'tutor', original)
            if status == 200:
                result = self._response(data, original)
                self._clear(path)
                return result
            if status in {400, 403, 415, 422} or (status == 409 and data.get('code') in {
                'REQUEST_ABANDONED', 'ATTEMPT_UNCERTAIN',
            }):
                self._clear(path)
                raise TutorTransportError('The local tutor API rejected this request before execution.')
        except TutorTransportError:
            if not path.exists():
                raise
        # The next press polls the original operation. Never fall back to a local
        # write or submit a new ID automatically after an ambiguous outcome.
        raise TutorTransportError('The local tutor outcome is unresolved. Check Step can check status; /abandon-tutor requests abandonment.')


def select_step_processor(direct, mode, settings):
    if mode in {'CHECK_STEP', 'AUTO_CHECK'} and settings.get('KESTREL_TUTOR_TRANSPORT') == 'local-api':
        return LocalTutorTransport(settings)
    return direct


def select_guidance_processor(direct, mode, settings):
    if mode in {'ASK', 'EXPLAIN'} and settings.get('KESTREL_TUTOR_TRANSPORT') == 'local-api':
        return LocalTutorTransport(settings)
    return direct
