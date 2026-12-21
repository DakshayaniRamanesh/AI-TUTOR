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

    def _config(self, request):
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
        if not all((request.notebook_id, request.session_id, request.attempt_id)):
            raise TutorTransportError('Open a notebook and start a learning attempt for the local tutor.')
        return port, root / ('desktop-tutor-pending-' + hashlib.sha256(owner.encode()).hexdigest() + '.json')

    def _call(self, port, path, body):
        try:
            return self.post(port, '/api/v1/' + path, body)
        except (OSError, http.client.HTTPException, ValueError) as error:
            raise TutorTransportError('The local tutor API did not return a usable response.') from error

    @staticmethod
    def _response(data, original):
        if any(data.get(key) != original.get(key) for key in (*_IDENTITY_FIELDS, 'snapshot_id')):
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

    def _poll(self, port, path, new_body):
        try:
            with path.open(encoding='utf-8') as pending:
                original = json.loads(pending.read(_LIMIT + 1))
            if not isinstance(original, dict) or original.get('user_id') != new_body.get('user_id'):
                raise ValueError('Unexpected operation owner')
        except (OSError, ValueError) as error:
            raise TutorTransportError('An earlier local tutor operation needs reconciliation. Nothing was submitted.') from error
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
        if state == 'REJECTED':
            self._clear(path)
            raise TutorTransportError('The previous local tutor operation was rejected. No new request was sent.')
        raise TutorTransportError('An earlier local tutor operation is still unresolved. Nothing was submitted.')

    def process_request(self, request):
        port, path = self._config(request)
        with _journal_lock(path):
            return self._process_locked(request, port, path)

    def _process_locked(self, request, port, path):
        body = request.model_dump(mode='json', exclude={'created_at'})
        mode = body.get('tutor_mode')
        if mode not in {'CHECK_STEP', 'AUTO_CHECK'}:
            raise TutorTransportError('Only Check Step and Auto Check are enabled for the local tutor API.')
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
            if status in {400, 403, 415, 422}:
                self._clear(path)
                raise TutorTransportError('The local tutor API rejected this request before execution.')
        except TutorTransportError:
            if not path.exists():
                raise
        # The next press polls the original operation. Never fall back to a local
        # write or submit a new ID automatically after an ambiguous outcome.
        raise TutorTransportError('The local tutor outcome is unresolved. Use Check Step to check its status.')


def select_step_processor(direct, mode, settings):
    if mode in {'CHECK_STEP', 'AUTO_CHECK'} and settings.get('KESTREL_TUTOR_TRANSPORT') == 'local-api':
        return LocalTutorTransport(settings)
    return direct
