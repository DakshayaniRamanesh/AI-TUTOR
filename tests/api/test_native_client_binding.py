"""Authored for the verification bot. Disposable SQLite only; not run while coding."""
import uuid
from sqlalchemy import select
from backend.infrastructure.persistence.database import Notebook
from backend.infrastructure.persistence.learning import LearningSession, ProblemAttempt
from backend.infrastructure.persistence.api_receipts import normalized_request
from shared.contracts.context import ContextRequest, ContextBundle
from shared.contracts.tutoring import TutorMode
from backend.application.tutoring.orchestrator import TutorOrchestrator
from test_owned_subjects import subjects


def payload():
    return {'request_id': str(uuid.uuid4()), 'client_instance_id': str(uuid.uuid4()),
            'client_notebook_id': str(uuid.uuid4()), 'title': 'Synthetic Android notebook', 'subject_id': 'a'}


def test_binding_is_atomic_owned_and_replays_original_ids(subjects):
    api, _, factory = subjects
    body = payload()
    first = api.post('/api/v1/client-notebooks/bind', json=body)
    assert first.status_code == 200, first.text
    assert first.json() == api.post('/api/v1/client-notebooks/bind', json=body).json()
    bound = first.json()
    assert bound['user_id'] == 'actor' and bound['subject_id'] == 'a'
    with factory() as db:
        session = db.get(LearningSession, bound['session_id'])
        assert session.user_id == 'actor' and session.notebook_id == bound['notebook_id']
        assert db.get(ProblemAttempt, bound['attempt_id']).learning_session_id == session.id
        assert db.get(Notebook, bound['notebook_id']).subject_id == 'a'
        assert len(list(db.scalars(select(LearningSession)))) == 1
    assert api.post('/api/v1/client-notebooks/bind', json={**body, 'request_id': str(uuid.uuid4())}).status_code == 409
    assert api.post('/api/v1/client-notebooks/bind', json={**body, 'title': 'Changed intent'}).status_code == 409


def test_binding_cannot_claim_foreign_subject_or_actor(subjects):
    api, _, _ = subjects
    assert api.post('/api/v1/client-notebooks/bind', json={**payload(), 'subject_id': 'b'}).status_code == 404
    assert api.post('/api/v1/client-notebooks/bind', json={**payload(), 'user_id': 'other'}).status_code == 422
    assert api.post('/api/v1/client-notebooks/bind', json={**payload(), 'client_instance_id': '../escape'}).status_code == 422
    assert api.get('/api/v1/workspace/identity').json() == {'actor_id': 'actor'}


def test_legacy_normalization_excludes_only_new_null_document_scope():
    request = ContextRequest(request_id='legacy')
    expected = request.model_dump(mode='json', exclude={'created_at', 'material_id'})
    assert normalized_request(request) == expected
    assert normalized_request(request.model_copy(update={'material_id': 'owned-material'}))['material_id'] == 'owned-material'


def test_unconfirmed_transcription_never_enters_math_validation():
    # No repo/provider is installed: falling through would fail rather than fake a pass.
    service = object.__new__(TutorOrchestrator)
    request = ContextRequest(request_id='uncertain', tutor_mode='AUTO_CHECK', recognition_ambiguities=['Review required'])
    result = service._handle_check_step(request, ContextBundle(request_id='uncertain'), '1=1', [], [])
    assert result.verdict.value == 'UNKNOWN' and result.tutor_mode == TutorMode.AUTO_CHECK

