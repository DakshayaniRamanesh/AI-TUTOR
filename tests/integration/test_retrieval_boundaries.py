import sqlite3
from types import SimpleNamespace

import pytest

from backend.infrastructure.retrieval.embeddings import SubjectEmbeddings, EmbeddingUnavailable
from backend.infrastructure.retrieval.subject_search_service import SubjectSearchService


def test_unavailable_embeddings_do_not_fabricate_vectors():
    embeddings = SubjectEmbeddings()
    assert not embeddings._available
    with pytest.raises(EmbeddingUnavailable):
        embeddings.embed_text('Synthetic text')


@pytest.mark.parametrize('response', [[0.1], [float('nan'), 0.0]])
def test_wrong_dimensions_and_nonfinite_embeddings_are_unavailable(response):
    client = SimpleNamespace(embed_content=lambda **kwargs: {'embedding': response})
    embeddings = SubjectEmbeddings(client=client, dimensions=2)
    with pytest.raises(EmbeddingUnavailable):
        embeddings.embed_text('Synthetic text')
    assert not embeddings._available


def test_every_search_branch_enforces_subject_and_content_type(tmp_path):
    path = tmp_path / 'search.db'
    with sqlite3.connect(path) as db:
        db.executescript('''
        CREATE TABLE materials(id TEXT, filename TEXT, subject_id TEXT);
        CREATE TABLE subject_chunks(id TEXT, subject_id TEXT, material_id TEXT,
            text TEXT, document_title TEXT, chapter TEXT, section TEXT, page_number INTEGER, content_type TEXT);
        CREATE VIRTUAL TABLE subject_chunks_fts USING fts5(chunk_id UNINDEXED, subject_id UNINDEXED,
            text, document_title, chapter, section);
        ''')
        db.execute("INSERT INTO materials VALUES ('m1','Tutorial 1.pdf','s1')")
        for cid,subject,kind in [('good','s1','worked_example'),('wrong-kind','s1','definition'),('foreign','s2','worked_example')]:
            db.execute('INSERT INTO subject_chunks VALUES (?,?,?,?,?,?,?,?,?)',
                (cid,subject,'m1','algebra tutorial','Tutorial 1','Chapter','Section',7,kind))
            db.execute('INSERT INTO subject_chunks_fts VALUES (?,?,?,?,?,?)',
                (cid,subject,'algebra tutorial','Tutorial 1','Chapter','Section'))
    vector = SimpleNamespace(embeddings=SimpleNamespace(_available=True), search=lambda *args,**kwargs: [
        {'id':'vector-leak','subject_id':'s2','content_type':'worked_example'},
        {'id':'stale-deleted-chunk','subject_id':'s1','content_type':'worked_example'},
        {'id':'vector-wrong-type','subject_id':'s1','content_type':'definition'}])
    service = SubjectSearchService(vector_store=vector, db_path=str(path))
    results = service.search('s1','Tutorial 1 algebra',content_type='worked_example')
    assert [r['id'] for r in results] == ['good']
    assert results[0]['page_number'] == 7
    assert results[0]['material_id'] == 'm1'


def test_vector_failure_keeps_lexical_results_explicit(tmp_path, monkeypatch):
    service = SubjectSearchService(vector_store=SimpleNamespace(embeddings=SimpleNamespace(_available=True)), db_path=str(tmp_path/'empty.db'))
    service.vector_store.search = lambda *args,**kwargs: (_ for _ in ()).throw(EmbeddingUnavailable('offline'))
    monkeypatch.setattr(service,'_exact_title_search',lambda *args,**kwargs: [])
    monkeypatch.setattr(service,'_fts_search',lambda *args,**kwargs: [{'id':'lexical','subject_id':'s1','content_type':'definition','material_id':'m1','source':'lexical'}])
    assert service.search('s1','synthetic')[0]['source'] == 'lexical'
