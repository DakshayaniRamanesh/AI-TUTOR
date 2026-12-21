"""Actor-owned learning-history reads use existing durable learning records."""
import pytest
from sqlalchemy import select

from backend.infrastructure.persistence.api_state import ApiRequestReceipt
from backend.infrastructure.persistence.database import Notebook, SubjectChunk
from backend.infrastructure.persistence.learning import (
    AttemptStatus, CanvasAnchorRecord, LearningSession, ProblemAttempt, ReasoningStep,
    SessionStatus, ValidationEvent,
)
from backend.infrastructure.persistence.repositories import MemoryRepository
from shared.contracts.tutoring import CitationChip, TutorResponse
from test_owned_subjects import subjects


BASE = '/api/v1/notebooks/board/learning-sessions'
ATTEMPTS = BASE + '/session/attempts'
PATH = ATTEMPTS + '/attempt'


@pytest.fixture
def history(subjects):
    api, service, factory = subjects
    first = MemoryRepository.request_step_id('attempt','request-1')
    with factory.begin() as db:
        db.add_all([Notebook(id='board',subject_id='a'), Notebook(id='foreign-board',subject_id='b'),
                    Notebook(id='empty-board',subject_id='a'), Notebook(id='blank-unowned',subject_id=None)])
        db.flush()
        db.add_all([
            LearningSession(id='session',user_id='actor',notebook_id='board',subject_id='a',status=SessionStatus.COMPLETED),
            LearningSession(id='foreign',user_id='other',notebook_id='foreign-board',subject_id='b'),
            LearningSession(id='wrong-owner',user_id='other',notebook_id='board',subject_id='a'),
            LearningSession(id='wrong-subject',user_id='actor',notebook_id='board',subject_id='b'),
        ])
        db.flush()
        db.add_all([ProblemAttempt(id='attempt',learning_session_id='session',status=AttemptStatus.COMPLETED),
                    ProblemAttempt(id='foreign-attempt',learning_session_id='foreign')])
        db.flush()
        db.add(SubjectChunk(id='citation-chunk',material_id='material',subject_id='a',
                            chunk_index=0,page_number=4,text='Synthetic reference'))
        db.add(ReasoningStep(id=first,attempt_id='attempt',sequence_number=1,recognized_text='2x=4',
                             validation_verdict='UNKNOWN',group_id='group',group_revision=1))
        db.flush()
        db.add(ReasoningStep(id='new-step',attempt_id='attempt',sequence_number=2,recognized_text='x=2',
                             validation_verdict='VALID',group_id='group',group_revision=2,
                             previous_step_id=first,replaces_step_id=first))
        db.add(CanvasAnchorRecord(id='anchor',reasoning_step_id=first,board_id='board',board_revision='7',
                                  item_ids='["ink"]',coordinate_space='SCENE'))
        db.add(CanvasAnchorRecord(id='foreign-anchor',reasoning_step_id=first,board_id='foreign-board',
                                  item_ids='["private"]',coordinate_space='SCENE'))
        db.add(ValidationEvent(id='event',reasoning_step_id=first,validator_name='TriStateValidator',
                               verdict='UNKNOWN',explanation='Synthetic first step'))
        response=TutorResponse(request_id='request-1',notebook_id='board',session_id='session',attempt_id='attempt',
            subject_id='a', feedback_text='Synthetic',citations=[
                CitationChip(material_id='material',chunk_id='citation-chunk',page_number=4),
                CitationChip(material_id='foreign-material',chunk_id='foreign-chunk',page_number=3),
            ])
        db.add(ApiRequestReceipt(actor_id='actor',request_id='request-1',notebook_id='board',attempt_id='attempt',
                                 fingerprint='fixture',status='SUCCEEDED',response_json=response.model_dump_json()))
        db.add(ApiRequestReceipt(actor_id='actor',request_id='request-2',notebook_id='board',attempt_id='attempt',
                                 fingerprint='fixture',status='RUNNING',abandonment='OUTCOME_UNCERTAIN'))
    return api, factory, first


def test_owned_history_reads_completed_attempt_and_exact_step_cursor(history):
    api,factory,first=history
    assert [r['id'] for r in api.get(BASE).json()['items']]==['session']
    attempt=api.get(ATTEMPTS).json()['items'][0]
    assert attempt['status']=='COMPLETED' and attempt['abandoned_outcome_uncertain']
    first_page=api.get(PATH+'/steps',params={'limit':1}).json()
    assert first_page['items'][0]['id']==first
    assert first_page['next_after']=={'sequence':1,'id':first}
    second=api.get(PATH+'/steps',params={'after_sequence':1,'after_id':first}).json()
    assert second['items'][0]['id']=='new-step'
    assert second['items'][0]['previous_step_id']==second['items'][0]['replaces_step_id']==first
    assert second['items'][0]['group_revision']==2 and second['next_after'] is None
    assert [r.id for r in MemoryRepository(factory).get_recent_steps('attempt',limit=2)]==[first,'new-step']
    assert api.get(PATH+'/steps',params={'after_sequence':1}).status_code==422


def test_owned_anchors_validations_and_request_provenance(history):
    api,_,first=history
    anchors=api.get(PATH+'/steps/'+first+'/anchors').json()['items']
    assert len(anchors)==1 and anchors[0]['item_ids']==['ink'] and anchors[0]['board_revision']=='7'
    events=api.get(PATH+'/steps/'+first+'/validations').json()['items']
    assert events[0]['verdict']=='UNKNOWN' and events[0]['explanation']=='Synthetic first step'
    receipts=api.get(PATH+'/tutor-receipts').json()['items']
    assert receipts[0]['request_id']=='request-1' and receipts[0]['step_id']==first
    assert receipts[0]['citations']==[{'material_id':'material','chunk_id':'citation-chunk','page_number':4}]
    assert receipts[1]['abandonment']=='OUTCOME_UNCERTAIN' and receipts[1]['step_id'] is None


def test_foreign_mismatched_and_missing_history_returns_same_result(history):
    api,_,_=history
    paths=[
        '/api/v1/notebooks/foreign-board/learning-sessions',
        '/api/v1/notebooks/missing/learning-sessions',
        '/api/v1/notebooks/blank-unowned/learning-sessions',
        BASE+'/wrong-subject/attempts',
        BASE+'/wrong-owner/attempts',
        ATTEMPTS+'/foreign-attempt/steps',
        PATH+'/steps/absent/anchors',
    ]
    results=[api.get(p) for p in paths]
    assert all(r.status_code==404 for r in results)
    assert all(r.json()==results[0].json() for r in results)
    assert api.get('/api/v1/notebooks/empty-board/learning-sessions').json()=={'items':[],'next_after':None}
