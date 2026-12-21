"""Real local parser, migrated temporary SQLite, no provider execution."""
import fitz
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select

from test_owned_subjects import subjects
from test_owned_resources import BASE, send, png, pdf
from backend.infrastructure.persistence.database import SubjectChunk


@pytest.fixture
def migrated(subjects):
    api, service, factory = subjects
    with factory() as db:
        engine = db.get_bind()
    from pathlib import Path
    # Use actual migration-created FTS/triggers via a separate fresh migrated
    # database, then copy only their DDL into this ORM fixture.
    import sqlite3
    path = service.root / 'schema-reference.db'
    config = Config('alembic.ini')
    config.set_main_option('sqlalchemy.url', 'sqlite:///' + path.as_posix())
    command.upgrade(config, 'head')
    with sqlite3.connect(path) as source:
        ddl = [r[0] for r in source.execute("SELECT sql FROM sqlite_master WHERE name='subject_chunks_fts' OR type='trigger' AND name LIKE 'subject_chunks_%'")]
    with engine.begin() as connection:
        for statement in ddl:
            connection.exec_driver_sql(statement)
    return subjects


def text_pdf():
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((50,70),'Photosynthesis converts light energy into chemical energy in green plants.\n'
                         'Chlorophyll captures sunlight and supports the production of glucose.',fontsize=11)
        return doc.tobytes()


def test_pdf_index_search_and_retry_preserve_chunk_ids(migrated):
    api, service, factory = migrated
    item = send(api,text_pdf(),name='Biology.pdf',mime='application/pdf').json()
    route = BASE + '/' + item['id'] + '/index'
    response = api.post(route,json={'request_id':'index-1'})
    assert response.status_code == 200,response.text
    assert response.json()['ingestion_status'] == 'PARTIAL'
    assert response.json()['chunk_count'] > 0
    found = api.post('/api/v1/subjects/c/search',json={'query':'photosynthesis'}).json()['items']
    assert found and found[0]['material_id'] == item['id'] and found[0]['page_number'] == 1
    ids = [hit['chunk_id'] for hit in found]
    assert api.post(route,json={'request_id':'index-1'}).json() == response.json()
    assert api.post(route,json={'request_id':'index-2'}).status_code == 200
    assert [hit['chunk_id'] for hit in api.post('/api/v1/subjects/c/search',json={'query':'photosynthesis'}).json()['items']] == ids
    with factory() as db:
        assert len(list(db.scalars(select(SubjectChunk)))) == response.json()['chunk_count']


def test_image_and_empty_pdf_require_ocr_without_false_readiness(migrated):
    api, _, _ = migrated
    for key,body,name,mime in [('image',png(),'Image.png','image/png'),
                              ('blank',pdf(),'Blank.pdf','application/pdf')]:
        item = send(api,body,key=key,name=name,mime=mime).json()
        reply = api.post(BASE+'/'+item['id']+'/index',json={'request_id':'index-'+key})
        assert reply.status_code == 422 and reply.json()['code'] == 'OCR_REQUIRED'
        assert api.get(BASE+'/'+item['id']).json()['ingestion_status'] == 'STORED'


def test_foreign_index_and_changed_request_identity_rejected(migrated):
    api, _, _ = migrated
    item=send(api,text_pdf(),name='Biology.pdf',mime='application/pdf').json()
    route=BASE+'/'+item['id']+'/index'
    assert api.post('/api/v1/subjects/b/resources/'+item['id']+'/index',json={'request_id':'foreign'}).status_code==404
    assert api.post(route,json={'request_id':'upload'}).status_code==409
    assert api.get(BASE+'/'+item['id']).json()['chunk_count']==0


def test_unmigrated_fts_schema_is_not_silently_created(subjects):
    api, _, _=subjects
    item=send(api,text_pdf(),name='Biology.pdf',mime='application/pdf').json()
    reply=api.post(BASE+'/'+item['id']+'/index',json={'request_id':'index'})
    assert reply.status_code==503 and reply.json()['code']=='LEXICAL_SCHEMA_UNAVAILABLE'
    assert api.get(BASE+'/'+item['id']).json()['chunk_count']==0
