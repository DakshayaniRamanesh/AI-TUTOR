"""Owned graph snapshots, authoritative evidence and existing layout semantics."""
from sqlalchemy import select

from backend.infrastructure.persistence.database import (
    ConceptEdge, ConceptNode, GraphEvidence, GraphLayout, Material, SubjectChunk,
)
from test_owned_subjects import subjects


def test_empty_owned_graph_does_not_seed_and_global_never_includes_foreign(subjects):
    api,_,factory=subjects
    owned=api.get('/api/v1/subjects/c/graph')
    assert owned.status_code==200 and owned.json()['nodes']==[]
    assert api.get('/api/v1/subjects/b/graph').status_code==404
    global_graph=api.get('/api/v1/graph')
    assert global_graph.status_code==200,global_graph.text
    assert {n['subject_id'] for n in global_graph.json()['nodes']}=={'a','c'}
    assert global_graph.json()['layout']=={}
    with factory() as db:
        assert not list(db.scalars(select(ConceptNode)))


def test_graph_keeps_owned_edges_and_excludes_foreign_evidence(subjects):
    api,_,factory=subjects
    with factory.begin() as db:
        db.add(Material(id='private-material',subject_id='b',filename='private.pdf',file_path='synthetic'))
        db.add_all([
            ConceptNode(id='left',subject_id='a',canonical_key='left',display_name='Left',node_type='CONCEPT',
                        extraction_method='ONLINE_STRUCTURED'),
            ConceptNode(id='right',subject_id='a',canonical_key='right',display_name='Right',node_type='CONCEPT'),
            ConceptNode(id='hidden',subject_id='b',canonical_key='foreign',display_name='Hidden',node_type='CONCEPT'),
        ])
        db.flush()
        db.add_all([
            SubjectChunk(id='owned-chunk',subject_id='a',material_id='material',chunk_index=0,text='Current snippet',page_number=4),
            SubjectChunk(id='foreign-chunk',subject_id='b',material_id='private-material',chunk_index=0,text='Hidden snippet'),
            ConceptEdge(id='edge',subject_id='a',source_node_id='left',target_node_id='right',relation_type='RELATED_TO'),
        ])
        db.flush()
        db.add_all([
            GraphEvidence(id='eligible',subject_id='a',node_id='left',material_id='material',chunk_id='owned-chunk',snippet='Old snippet'),
            GraphEvidence(id='wrong-owner',subject_id='a',node_id='left',material_id='private-material',chunk_id='foreign-chunk',
                          snippet='Hidden snippet'),
        ])
    graph=api.get('/api/v1/subjects/a/graph')
    assert graph.status_code==200,graph.text
    left=next(n for n in graph.json()['nodes'] if n['id']=='left')
    assert left['evidence_counts']==1
    assert left['evidence'][0]['chunk_id']=='owned-chunk'
    assert left['evidence'][0]['page_number']==4 and left['evidence'][0]['snippet']=='Current snippet'
    assert graph.json()['edges'][0]['id']=='edge' and 'Hidden' not in graph.text
    portfolio=api.get('/api/v1/graph')
    assert portfolio.status_code==200 and 'Hidden' not in portfolio.text


def test_subject_layout_validates_node_and_replays_without_overwriting_new_position(subjects):
    api,_,factory=subjects
    with factory.begin() as db:
        db.add_all([ConceptNode(id='mine',subject_id='a',canonical_key='mine',display_name='Mine',node_type='CONCEPT'),
                    ConceptNode(id='theirs',subject_id='b',canonical_key='theirs',display_name='Private',node_type='CONCEPT')])
    base='/api/v1/subjects/a/graph/layout/'
    first={'request_id':'drag','x':1,'y':2}
    second={'request_id':'drag2','x':9,'y':8}
    assert api.put(base+'theirs',json=first).status_code==404
    assert api.put(base+'mine',json=first).status_code==204
    assert api.put(base+'mine',json={**first,'x':3}).status_code==409
    assert api.put(base+'mine',json=second).status_code==204
    assert api.put(base+'mine',json=first).status_code==204
    result=api.get('/api/v1/subjects/a/graph').json()
    assert result['layout']['mine']=={'node_id':'mine','x':9.0,'y':8.0,'pinned':True}
    with factory() as db:
        assert len(list(db.scalars(select(GraphLayout))))==1



def test_opt_in_global_graph_uses_existing_offscreen_canvas(subjects,monkeypatch):
    import time
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication
    from app.ui.views import obsidian_graph_panel as ui
    from app.workers.workspace_client import WorkspaceClient

    qt=QApplication.instance() or QApplication([])
    api,service,_=subjects
    def bridge(self,method,route,body=None):
        result=api.request(method,'/api/v1/'+route)
        assert result.status_code==200
        return result.json()
    monkeypatch.setattr(WorkspaceClient,'_request',bridge)
    monkeypatch.setattr(ui,'GraphQueryService',lambda:pytest.fail('Opt-in fell back to global SQL'))
    view=ui.ObsidianGraphPanel()
    view.workspace=WorkspaceClient('actor',{'KESTREL_API_ACTOR_ID':'actor','KESTREL_DATA_ROOT':str(service.root)})
    snapshots=[]
    monkeypatch.setattr(view.canvas,'set_snapshot',snapshots.append)
    view.load_graph()
    end=time.monotonic()+8
    while view._graph_worker is not None and time.monotonic()<end:
        QTest.qWait(10)
    assert view._graph_worker is None
    assert len(snapshots)==1 and {node.subject_id for node in snapshots[0].nodes}=={'a','c'}
    view.close()

def test_graph_canvas_drag_reaches_item_and_click_still_drills_down():
    from PyQt6.QtCore import QPoint, Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication
    from app.ui.components.graph_canvas import DraggableNode, GraphCanvas
    from shared.contracts.graph_contracts import GraphNodeDTO, GraphSnapshot

    qt = QApplication.instance() or QApplication([])
    canvas = GraphCanvas()
    canvas.resize(1050, 650)
    canvas.show()
    shot = GraphSnapshot(scope='SUBJECT', scope_id='sample', revision=1, nodes=[
        GraphNodeDTO(id='dot', subject_id='sample', canonical_key='dot', display_name='Fixture',
                     node_type='CONCEPT', extraction_mode='OFFLINE_STRUCTURAL')])
    canvas.set_snapshot(shot)
    qt.processEvents()
    item = next(obj for obj in canvas.scene.items() if isinstance(obj, DraggableNode))
    start = canvas.view.mapFromScene(item.mapToScene(item.rect().center()))
    viewport = canvas.view.viewport()
    receipt = []
    canvas.node_layout_changed.connect(lambda *values: receipt.append(values))
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=start)
    end = start + QPoint(40, 24)
    QTest.mouseMove(viewport, end)
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=end)
    assert receipt and receipt[0][:3] == ('dot', 'SUBJECT', 'sample')
    assert canvas.active_node is None
    moved = canvas.view.mapFromScene(item.mapToScene(item.rect().center()))
    QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=moved)
    assert len(receipt) == 1 and canvas.active_node == 'dot'
    canvas.close()
