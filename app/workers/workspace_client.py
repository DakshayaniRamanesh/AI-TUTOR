"""Loopback-only desktop transport for the opt-in owned workspace."""
import hashlib
import http.client
import json
import os
from pathlib import Path
from urllib.parse import quote, urlencode
import uuid

from shared.contracts.owned_workspace import ResourcePage, SubjectPage
from shared.local_file_lock import FileLockError, exclusive_file_lock


class WorkspaceClientError(Exception):
    def __init__(self, message, status=None, code=None):
        super().__init__(message)
        self.status, self.code = status, code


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

    def _request(self, method, route, body=None, *, extra_headers=None, binary=False):
        port, _ = self._config()
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=8)
        try:
            headers = {'Content-Type':'application/json'} if body is not None else {}
            headers.update(extra_headers or {})
            data = body if isinstance(body, bytes) else (json.dumps(body).encode() if body is not None else None)
            connection.request(method, '/api/v1/' + route, data, headers)
            response = connection.getresponse()
            cap = (20 if binary else 2) * 1024 * 1024
            raw = response.read(cap + 1)
            if len(raw) > cap:
                raise ValueError('oversize response')
            if response.status == 204:
                return None
            if binary and response.status == 200:
                return raw
            result = json.loads(raw)
            if response.status not in {200, 201}:
                messages = {404:'The requested item was not found.', 409:'This operation conflicts with existing workspace data.',
                            422:'The workspace did not accept this request.'}
                code = result.get('code') if isinstance(result, dict) else None
                specific = {
                    'RESOURCE_CLEANUP_PENDING':'Metadata is deleted. Retry the same deletion to finish cleanup.',
                    'LEGACY_OWNERSHIP_UNVERIFIED':'Legacy storage ownership could not be verified. Nothing was deleted.',
                    'RESOURCE_HAS_DERIVATIVES':'Indexed resources need the existing cleanup workflow.',
                    'DELETION_BLOCKED_BY_WORK':'Resolve active or uncertain work before deleting.',
                    'RESOURCE_EVIDENCE_CONFLICT':'The resource could not be safely deleted because its evidence is inconsistent.',
                    'SUBJECT_NOT_EMPTY':'This subject has dependent records and was not deleted.',
                    'ARTIFACT_UNMANAGED':'This older file is not managed by the local workspace API.',
                    'ARTIFACT_MISSING':'The stored file is missing.',
                    'OCR_REQUIRED':'No indexable text was found. Scanned documents need OCR.',
                    'GRAPH_REBUILD_REQUIRED':'Reindexing would change existing evidence. Upload a replacement resource instead.',
                }
                raise WorkspaceClientError(specific.get(code, messages.get(response.status, 'The workspace operation was not completed.')),
                                           response.status, result.get('code') if isinstance(result, dict) else None)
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

    def subject_detail(self, subject_id):
        return self._request('GET', 'subjects/' + quote(subject_id, safe=''))

    @staticmethod
    def _resources_route(subject_id, material_id=None):
        route = 'subjects/' + quote(subject_id, safe='') + '/resources'
        return route + '/' + quote(material_id, safe='') if material_id else route

    def resources(self, subject_id):
        results, after = [], None
        for _ in range(100):
            suffix = '?' + urlencode({'after':after}) if after else ''
            page = ResourcePage.model_validate(self._request('GET',self._resources_route(subject_id)+suffix))
            results.extend(page.items)
            if page.next_after is None:
                return results
            if after is not None and page.next_after <= after:
                break
            after = page.next_after
        raise WorkspaceClientError('The resource list could not be paginated safely.')

    def _resource_journal(self):
        _, root = self._config()
        identity = hashlib.sha256(self.actor.encode()).hexdigest()
        return root / f'workspace-resources-{identity}.json'

    def _resource_mutation(self, intent, operation, *, resume_id=None):
        journal = self._resource_journal()
        try:
            with exclusive_file_lock(journal.with_suffix('.lock')):
                if journal.exists():
                    pending = json.loads(journal.read_text(encoding='utf-8'))
                    if not isinstance(pending, dict) or pending.get('intent') != intent:
                        raise WorkspaceClientError('A resource change is pending. Retry the original file or deletion first.')
                else:
                    if resume_id is not None:
                        raise WorkspaceClientError('The original pending deletion was already cleared.')
                    pending = {'intent':intent, 'request_id':uuid.uuid4().hex}
                    with journal.open('x', encoding='utf-8') as file:
                        json.dump(pending,file)
                        file.flush()
                        os.fsync(file.fileno())
                if resume_id is not None and pending.get('request_id') != resume_id:
                    raise WorkspaceClientError('The pending request changed. Nothing was submitted.')
                try:
                    result = operation(pending['request_id'])
                except WorkspaceClientError as error:
                    if error.status in {403,404,409,413,415,422} and error.code != 'RESOURCE_CLEANUP_PENDING':
                        journal.unlink()
                    raise
                journal.unlink()
                return result
        except (OSError,ValueError,KeyError,FileLockError) as error:
            raise WorkspaceClientError('Could not safely update the local resource request journal.') from error

    def upload(self, subject_id, file_path):
        path = Path(file_path)
        mime = {'.pdf':'application/pdf','.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg'}.get(path.suffix.lower())
        if not mime:
            raise WorkspaceClientError('Choose a PDF, PNG, or JPEG.')
        if any(k in path.name for k in ('"',chr(13),chr(10),chr(92))):
            raise WorkspaceClientError('Choose a plain resource filename.')
        try:
            with path.open('rb') as file:
                data = file.read(20 * 1024 * 1024 + 1)
        except OSError as error:
            raise WorkspaceClientError('The selected file could not be read.') from error
        if len(data) > 20 * 1024 * 1024:
            raise WorkspaceClientError('Resource exceeds the 20 MiB upload limit.')
        intent = ['UPLOAD',subject_id,path.name,hashlib.sha256(data).hexdigest()]
        boundary = 'kestrel-' + uuid.uuid4().hex
        prefix = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
                  f'Content-Type: {mime}\r\n\r\n').encode()
        body = prefix + data + f'\r\n--{boundary}--\r\n'.encode()
        return self._resource_mutation(intent, lambda key: self._request(
            'POST', self._resources_route(subject_id), body,
            extra_headers={'Content-Type':f'multipart/form-data; boundary={boundary}', 'Idempotency-Key':key}))

    def resource_content(self, subject_id, material_id):
        return self._request('GET',self._resources_route(subject_id,material_id)+'/content',binary=True)

    def delete_resource(self, subject_id, material_id):
        return self._resource_mutation(['DELETE',subject_id,material_id], lambda key: self._request(
            'DELETE',self._resources_route(subject_id,material_id),{'request_id':key}))

    def resume_resource_deletion(self, subject_id):
        journal = self._resource_journal()
        try:
            pending = json.loads(journal.read_text(encoding='utf-8'))
        except FileNotFoundError:
            raise WorkspaceClientError('There is no pending resource deletion.')
        except (OSError, ValueError) as error:
            raise WorkspaceClientError('Could not safely read the pending resource deletion.') from error
        intent = pending.get('intent') if isinstance(pending, dict) else None
        if (not isinstance(intent, list) or len(intent) != 3 or intent[:2] != ['DELETE', subject_id]
                or not isinstance(intent[2], str) or not isinstance(pending.get('request_id'), str)):
            raise WorkspaceClientError('No pending resource deletion belongs to this subject.')
        return self._resource_mutation(intent, lambda key: self._request(
            'DELETE',self._resources_route(subject_id,intent[2]),{'request_id':key}), resume_id=pending['request_id'])

    def delete_subject(self, subject_id):
        return self._resource_mutation(['SUBJECT_DELETE',subject_id], lambda key: self._request(
            'DELETE','subjects/'+quote(subject_id,safe=''),{'request_id':key}))

    def subject_graph(self, subject_id):
        from shared.contracts.graph_contracts import GraphSnapshot
        return GraphSnapshot.model_validate(self._request('GET','subjects/'+quote(subject_id,safe='')+'/graph'))

    def index_resource(self, subject_id, material_id):
        return self._resource_mutation(['RESOURCE_INDEX', subject_id, material_id], lambda key: self._request(
            'POST', self._resources_route(subject_id, material_id) + '/index', {'request_id': key}))

    def global_graph(self):
        from shared.contracts.graph_contracts import GraphSnapshot
        return GraphSnapshot.model_validate(self._request('GET','graph'))

    def save_layout(self, subject_id, node_id, x, y):
        route = 'subjects/'+quote(subject_id,safe='')+'/graph/layout/'+quote(node_id,safe='')
        return self._request('PUT',route,{'request_id':uuid.uuid4().hex,'x':x,'y':y})
