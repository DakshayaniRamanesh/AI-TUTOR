from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.infrastructure.persistence.database import Base, User, Subject, Material, SubjectChunk, GraphEvidence, set_sqlite_pragma
from backend.infrastructure.persistence.materials import MaterialRepository
from backend.application.knowledge.graph_reconciliation_service import GraphReconciliationService
from backend.application.knowledge.graph_query_service import GraphQueryService
from shared.contracts.graph_contracts import GraphNodeDTO, GraphEvidenceDTO, NodeType


@pytest.fixture
def material_store(tmp_path):
    engine=create_engine('sqlite:///'+(tmp_path/'materials.db').as_posix())
    event.listen(engine,'connect',set_sqlite_pragma)
    Base.metadata.create_all(engine)
    factory=sessionmaker(bind=engine)
    with factory() as db:
        db.add_all([User(id='u',username='synthetic'),Subject(id='s1',user_id='u',name='Algebra'),
            Subject(id='s2',user_id='u',name='Other'),Material(id='m',subject_id='s1',filename='Synthetic.pdf',file_path='synthetic')])
        db.commit()
    yield MaterialRepository(factory),factory,engine
    engine.dispose()


def chunk(page=3):
    return dict(id='c',chunk_index=0,document_title='Synthetic',chapter='Linear equations',
        section='Example',page_number=page,content_type='worked_example',text='2x=4',content_hash='synthetic')


def node(page=3):
    return GraphNodeDTO(id='node',subject_id='s1',canonical_key='linear',display_name='Linear equations',
        node_type=NodeType.CONCEPT,extraction_mode='ONLINE_STRUCTURED',
        evidence=[GraphEvidenceDTO(id='ev',material_id='m',chunk_id='c',page_number=page,snippet='2x=4')])


def test_reindex_preserves_provenance_and_subject_ownership(material_store):
    repo,factory,engine=material_store
    graph=GraphReconciliationService(factory);query=GraphQueryService(factory)
    repo.replace_subject_chunks('m','s1',[chunk()]);graph.reconcile_material_graph('s1','m',[node()],[])
    snapshot=query.get_subject_snapshot('s1')
    concept=next(n for n in snapshot.nodes if n.display_name=='Linear equations')
    assert concept.evidence[0].chunk_id=='c'
    assert concept.evidence[0].page_number==3
    repo.replace_subject_chunks('m','s1',[chunk(9)])
    graph.reconcile_material_graph('s1','m',[node(9)],[])
    with factory() as db:
        assert db.query(SubjectChunk).count()==1
        assert db.query(GraphEvidence).filter_by(material_id='m').one().page_number==9
    with pytest.raises(ValueError,match='requested subject'):
        repo.replace_subject_chunks('m','s2',[])
    with factory() as db:
        assert db.query(SubjectChunk).one().page_number==9
    with engine.connect() as connection:
        assert connection.exec_driver_sql('PRAGMA foreign_key_check').all()==[]


def test_material_delete_removes_source_evidence(material_store,monkeypatch):
    from app.storage import database_ops
    from backend.infrastructure.retrieval import subject_vector_store
    repo,factory,engine=material_store
    graph=GraphReconciliationService(factory)
    repo.replace_subject_chunks('m','s1',[chunk()]);graph.reconcile_material_graph('s1','m',[node()],[])
    calls=[]
    monkeypatch.setattr(database_ops,'SessionLocal',factory)
    monkeypatch.setattr(database_ops,'GraphReconciliationService',lambda:graph)
    monkeypatch.setattr(subject_vector_store,'SubjectVectorStore',lambda:SimpleNamespace(delete_by_material=lambda *args:calls.append(args)))
    assert database_ops.delete_material('m')=='synthetic'
    assert calls==[('s1','m')]
    with factory() as db:
        assert db.query(Material).count()==db.query(SubjectChunk).count()==db.query(GraphEvidence).count()==0


def test_injected_ingestion_retains_lexical_chunks_without_embeddings(material_store,tmp_path):
    from backend.workspace.subject_ingestion_service import SubjectIngestionService
    repo,factory,engine=material_store
    source=tmp_path/'synthetic-source.pdf';source.write_bytes(b'synthetic fixture; parser injected')
    vector=SimpleNamespace(embeddings=SimpleNamespace(_available=False),delete_by_material=lambda *a:None)
    service=SubjectIngestionService(repository=repo,
        pdf_parser=SimpleNamespace(parse=lambda *a:[chunk()]),vector_store=vector,
        semantic_extractor=SimpleNamespace(extract_semantic_graph=lambda *a:([],[])))
    result=service.ingest_material('m','s1',str(source),'PDF')
    assert result['status']=='PARTIAL'
    assert result['chunks_extracted']==1 and result['chunks_vectorized']==0
    result=service.ingest_material('m','s1',str(source),'PDF',force_reindex=True)
    assert result['status']=='PARTIAL'
    with factory() as db:
        assert db.query(SubjectChunk).count()==1
        assert db.get(Material,'m').ingestion_status=='PARTIAL'
