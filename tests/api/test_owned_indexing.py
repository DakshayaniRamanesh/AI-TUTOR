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


def hierarchy_pdf():
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((50, 45), 'Plant Energy', fontsize=20)
        page.insert_text((50, 72), 'Light Reactions', fontsize=15)
        page.insert_text((50, 102), 'Chlorophyll transfers absorbed light energy into chemical reactions in plants.', fontsize=10)
        other = doc.new_page()
        other.insert_text((50, 55), 'Stomata exchange gases.', fontsize=10)
        return doc.tobytes()


def test_index_builds_only_evidenced_structure_and_preserves_positions(migrated):
    api, _, factory = migrated
    item = send(api, hierarchy_pdf(), name='Plant energy.pdf', mime='application/pdf').json()
    route = BASE + '/' + item['id'] + '/index'
    graph_route = '/api/v1/subjects/c/graph'
    assert api.get(graph_route).json()['nodes'] == []
    response = api.post(route, json={'request_id': 'graph-1'})
    assert response.status_code == 200, response.text
    graph = api.get(graph_route).json()
    assert graph['build_state'] == 'PARTIAL'
    section = next(n for n in graph['nodes'] if n['display_name'] == 'Light Reactions')
    assert section['node_type'] == 'CONCEPT' and section['extraction_mode'] == 'OFFLINE_STRUCTURAL'
    assert all(e['relation_type'] == 'PART_OF' for e in graph['edges'])
    evidence = section['evidence'][0]
    assert evidence['page_number'] == 1 and evidence['material_id'] == item['id']
    for keyword, page in [('chlorophyll', 1), ('stomata', 2)]:
        hit = api.post('/api/v1/subjects/c/search', json={'query': keyword}).json()['items'][0]
        assert hit['page_number'] == page and hit['material_id'] == item['id']
    reply = api.put(graph_route + '/layout/' + section['id'],
                    json={'request_id': 'move-light', 'x': 14, 'y': 27})
    assert reply.status_code == 204, reply.text
    assert api.post(route, json={'request_id': 'graph-2'}).status_code == 200
    after = api.get(graph_route).json()
    assert after['nodes'] == graph['nodes'] and after['edges'] == graph['edges']
    assert after['layout'][section['id']]['x'] == 14
    assert api.get('/api/v1/subjects/b/graph').status_code == 404


def test_index_graph_failure_rolls_back_fts_and_retries(migrated, monkeypatch):
    from backend.application import owned_indexing
    api, _, _ = migrated
    item = send(api, hierarchy_pdf(), name='Plant energy.pdf', mime='application/pdf').json()
    route = BASE + '/' + item['id'] + '/index'
    build = owned_indexing.build_pdf_graph

    def interrupted(*args):
        build(*args)
        raise RuntimeError('synthetic interruption before SQLite commit')

    monkeypatch.setattr(owned_indexing, 'build_pdf_graph', interrupted)
    assert api.post(route, json={'request_id': 'graph-retry'}).status_code == 500
    assert api.get(BASE + '/' + item['id']).json()['ingestion_status'] == 'STORED'
    assert api.get('/api/v1/subjects/c/graph').json()['nodes'] == []
    assert api.post('/api/v1/subjects/c/search', json={'query': 'chlorophyll'}).json()['items'] == []
    monkeypatch.setattr(owned_indexing, 'build_pdf_graph', build)
    assert api.post(route, json={'request_id': 'graph-retry'}).status_code == 200


def test_parser_drift_refuses_to_replace_existing_evidence(migrated, monkeypatch):
    from backend.workspace.pdf_hierarchical_parser import PdfHierarchicalParser
    api, _, _ = migrated
    item = send(api, hierarchy_pdf(), name='Plant energy.pdf', mime='application/pdf').json()
    route = BASE + '/' + item['id'] + '/index'
    assert api.post(route, json={'request_id': 'first-index'}).status_code == 200
    before = api.get('/api/v1/subjects/c/graph').json()
    parse = PdfHierarchicalParser.parse

    def changed(*args):
        values = parse(*args)
        values[0]['text'] += ' Changed.'
        return values

    monkeypatch.setattr(PdfHierarchicalParser, 'parse', changed)
    reply = api.post(route, json={'request_id': 'changed-index'})
    assert reply.status_code == 409 and reply.json()['code'] == 'GRAPH_REBUILD_REQUIRED'
    after = api.get('/api/v1/subjects/c/graph').json()
    assert after['nodes'] == before['nodes'] and after['edges'] == before['edges']

def test_indexed_delete_removes_only_mine_and_can_retry_file_cleanup(migrated, monkeypatch):
    from pathlib import Path
    from backend.infrastructure.persistence.database import GraphEvidence

    api, service, factory = migrated
    first = send(api, hierarchy_pdf(), name='First.pdf', mime='application/pdf').json()
    other = send(api, hierarchy_pdf(), key='second-file', name='Second.pdf', mime='application/pdf').json()
    for i, item in enumerate((first, other)):
        assert api.post(BASE + '/' + item['id'] + '/index', json={'request_id': f'build-{i}'}).status_code == 200
    before = api.get('/api/v1/subjects/c/graph').json()
    shared = next(n for n in before['nodes'] if n['display_name'] == 'First.pdf')
    with factory.begin() as db:
        evidence = db.scalars(select(GraphEvidence).where(GraphEvidence.material_id == other['id'])).first()
        db.add(GraphEvidence(id='second-file-shared-evidence', subject_id='c', material_id=other['id'],
                             chunk_id=evidence.chunk_id, node_id=shared['id'], page_number=1,
                             extraction_method='OFFLINE_STRUCTURAL'))
    assert api.request('DELETE', '/api/v1/subjects/b/resources/' + first['id'],
                       json={'request_id': 'foreign'}).status_code == 404
    target = BASE + '/' + first['id']
    file = service.root / 'workspace-materials' / (first['id'] + '.pdf')
    real_unlink = Path.unlink

    def interrupted(path, *args, **kwargs):
        if path == file:
            raise PermissionError('synthetic Windows file lock')
        return real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'unlink', interrupted)
    response = api.request('DELETE', target, json={'request_id': 'delete-indexed'})
    assert response.status_code == 409 and response.json()['code'] == 'RESOURCE_CLEANUP_PENDING'
    assert file.is_file() and api.get(target).status_code == 404
    search = api.post('/api/v1/subjects/c/search', json={'query': 'chlorophyll'}).json()['items']
    assert search and {hit['material_id'] for hit in search} == {other['id']}
    graph = api.get('/api/v1/subjects/c/graph').json()
    shared = next(n for n in graph['nodes'] if n['id'] == shared['id'])
    assert [ev['material_id'] for ev in shared['evidence']] == [other['id']]
    monkeypatch.setattr(Path, 'unlink', real_unlink)
    assert api.request('DELETE', target, json={'request_id': 'delete-indexed'}).status_code == 204
    assert not file.exists() and api.get(BASE + '/' + other['id'] + '/content').status_code == 200
