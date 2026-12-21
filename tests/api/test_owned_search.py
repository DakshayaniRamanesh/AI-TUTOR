"""Tests for the actor-scoped boundary over canonical lexical retrieval."""
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from backend.infrastructure.persistence.database import Material, SubjectChunk
from backend.infrastructure.retrieval.subject_search_service import SubjectSearchService
from test_owned_subjects import subjects


SEARCH = '/api/v1/subjects/c/search'


@pytest.fixture
def indexed(subjects):
    api, service, factory = subjects
    with factory.begin() as db:
        db.execute(text('''CREATE VIRTUAL TABLE subject_chunks_fts USING fts5(
            chunk_id UNINDEXED, subject_id UNINDEXED, text, document_title, chapter, section
        )'''))
        db.add_all([
            Material(id='m1',subject_id='c',filename='First.pdf',file_path='synthetic'),
            Material(id='m2',subject_id='c',filename='Second.pdf',file_path='synthetic'),
            Material(id='private',subject_id='b',filename='Foreign.pdf',file_path='synthetic'),
        ])
        db.flush()
        rows=[
            ('one','c','m1','A sensor reads the position','First',2),
            ('two','c','m2','A sensor measures current','Second',9),
            ('foreign','b','private','A sensor private text','Foreign',3),
            ('stale','c','m1','A different topic that was updated','First',7),
        ]
        for cid,sid,mid,body,title,page in rows:
            db.add(SubjectChunk(id=cid,subject_id=sid,material_id=mid,chunk_index=0,text=body,
                                document_title=title,page_number=page))
            db.execute(text('INSERT INTO subject_chunks_fts(chunk_id,subject_id,text,document_title) '
                            'VALUES (:c,:s,:t,:d)'),dict(c=cid,s=sid,t=body if cid!='stale' else 'sensor old',d=title))
        db.execute(text("INSERT INTO subject_chunks_fts(chunk_id,subject_id,text,document_title) "
                        "VALUES ('missing','c','sensor removed','Missing')"))
    return api, service, factory


def test_lexical_owned_results_match_canonical_ranking_and_provenance(indexed):
    api, _, factory=indexed
    response=api.post(SEARCH,json={'query':'sensor'})
    assert response.status_code==200, response.text
    found=response.json()
    with factory() as db:
        path=db.get_bind().url.database
    canonical=SubjectSearchService(db_path=path,strict_lexical=True,
        vector_store=SimpleNamespace(embeddings=SimpleNamespace(_available=False)))
    direct=canonical.search('c','sensor')
    assert [x['chunk_id'] for x in found['items']]==[x['id'] for x in direct]
    assert {x['chunk_id'] for x in found['items']}=={'one','two'}
    first=next(x for x in found['items'] if x['chunk_id']=='one')
    assert first['material_id']=='m1' and first['page_number']==2 and first['title']=='First'
    assert 'reads the position' in first['snippet']
    assert found['mode']=='lexical' and not found['vector_available']


def test_material_scope_is_applied_before_ranking_and_limit(indexed):
    api, _, _=indexed
    reply=api.post(SEARCH,json={'query':'sensor','material_id':'m2','limit':1})
    assert [x['chunk_id'] for x in reply.json()['items']]==['two']
    foreign=api.post(SEARCH,json={'query':'sensor','material_id':'private'})
    missing=api.post(SEARCH,json={'query':'sensor','material_id':'absent'})
    assert foreign.status_code==missing.status_code==404 and foreign.json()==missing.json()
    assert api.post('/api/v1/subjects/b/search',json={'query':'sensor'}).status_code==404


def test_empty_invalid_and_unavailable_are_distinct(subjects,indexed):
    api, _, _=indexed
    assert api.post(SEARCH,json={'query':'unmatched'}).json()['items']==[]
    assert api.post(SEARCH,json={'query':'   '}).status_code==422
    assert api.post(SEARCH,json={'query':'sensor','limit':26}).status_code==422
    hybrid=api.post(SEARCH,json={'query':'sensor','mode':'hybrid'}).json()
    assert hybrid['requested_mode']=='hybrid' and hybrid['mode']=='lexical' and not hybrid['vector_available']
    assert api.post(SEARCH,json={'query':'sensor','mode':'vector'}).json()['code']=='VECTOR_UNAVAILABLE'
    broken, _, _=subjects
    with subjects[2].begin() as db:
        db.execute(text('DROP TABLE subject_chunks_fts'))
    failed=broken.post(SEARCH,json={'query':'sensor'})
    assert failed.status_code==503 and failed.json()['code']=='LEXICAL_UNAVAILABLE'
    assert 'no such table' not in failed.text
