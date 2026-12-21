"""Loopback-only desktop transport for the opt-in owned workspace."""
import hashlib
import http.client
import json
import os
from pathlib import Path
from urllib.parse import urlencode
import uuid

from shared.contracts.owned_workspace import SubjectPage
from shared.local_file_lock import FileLockError, exclusive_file_lock


class WorkspaceClientError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class WorkspaceClient:
    def __init__(self, actor, settings):
        self.actor, self.settings = actor, settings

    def _config(self):
        expected = self.settings.get('KESTREL_API_ACTOR_ID', '').strip()
        root_value = self.settings.get('KESTREL_DATA_ROOT', '')
        root = Path(root_value).expanduser()
        try:
            port = int(self.settings.get('KESTREL_WORKSPACE_API_PORT', '8766'))
        except ValueError:
            port = 0
        if (not expected or self.actor != expected or not root_value or not root.is_absolute()
                or not root.is_dir() or not 1 <= port <= 65535):
            raise WorkspaceClientError('Configure the workspace API for the existing signed-in local actor.')
        return port, root

    def _request(self, method, route, body=None):
        port, _ = self._config()
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=8)
        try:
            headers = {'Content-Type':'application/json'} if body is not None else {}
            data = json.dumps(body).encode() if body is not None else None
            connection.request(method, '/api/v1/' + route, data, headers)
            response = connection.getresponse()
            raw = response.read(2 * 1024 * 1024 + 1)
            if len(raw) > 2 * 1024 * 1024:
                raise ValueError('oversize response')
            if response.status == 204:
                return None
            result = json.loads(raw)
            if response.status not in {200, 201}:
                messages = {404:'The requested item was not found.', 409:'This operation conflicts with existing workspace data.',
                            422:'The workspace did not accept this request.'}
                raise WorkspaceClientError(messages.get(response.status, 'The workspace operation was not completed.'),
                                           response.status)
            return result
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise WorkspaceClientError('The local workspace API did not return a usable response.') from error
        finally:
            connection.close()

    def subjects(self):
        items, after = [], None
        for _ in range(100):
            q = urlencode({'after': after}) if after else ''
            response = self._request('GET', 'subjects' + ('?' + q if q else ''))
            page = SubjectPage.model_validate(response)
            items.extend(page.items)
            if page.next_after is None:
                return items
            if after is not None and page.next_after <= after:
                break
            after = page.next_after
        raise WorkspaceClientError('The local subject list could not be paginated safely.')

    def create_subject(self, name):
        _, root = self._config()
        identity = hashlib.sha256(self.actor.encode()).hexdigest()
        path = root / f'workspace-subject-{identity}.json'
        try:
            with exclusive_file_lock(path.with_suffix('.lock')):
                if path.exists():
                    pending = json.loads(path.read_text(encoding='utf-8'))
                    if pending.get('name') != name:
                        raise WorkspaceClientError('A subject creation is pending. Retry its original name first.')
                else:
                    pending = {'request_id': uuid.uuid4().hex, 'name':name}
                    with path.open('x', encoding='utf-8') as file:
                        json.dump(pending, file)
                        file.flush()
                        os.fsync(file.fileno())
                try:
                    result = self._request('POST', 'subjects', pending)
                except WorkspaceClientError as error:
                    if error.status in {403, 409, 422}:
                        path.unlink()
                    raise
                path.unlink()
                return result
        except (OSError, ValueError, FileLockError) as error:
            raise WorkspaceClientError('Could not safely update the local subject request journal.') from error
