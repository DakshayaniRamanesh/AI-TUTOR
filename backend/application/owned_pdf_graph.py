"""Persist an owned PDF's observed document structure, never semantic claims."""
import json
from uuid import NAMESPACE_URL, uuid5

from backend.infrastructure.persistence.database import ConceptEdge, ConceptNode, GraphEvidence
from .owned_workspace import WorkspaceError


MODE = 'OFFLINE_STRUCTURAL'


def graph_key(*parts):
    return 'pdf_' + uuid5(NAMESPACE_URL, 'kestrel:owned-pdf:' + json.dumps(parts)).hex


def build_pdf_graph(db, subject, material, chunks):
    # Resource-local heading IDs prevent same-name sections in different files
    # from being mistaken for a shared concept or prerequisite.
    nodes, edges, evidence = {}, {}, {}

    def node(kind, label, *path):
        key = graph_key(subject.id, *path)
        nodes[key] = (kind, label)
        return key

    def part(child, parent):
        key = graph_key(subject.id, child, parent)
        edges[key] = (child, parent)
        return key

    def cite(chunk, *, node_id=None, edge_id=None):
        key = graph_key(material.id, chunk.id, node_id, edge_id)
        evidence[key] = (chunk, node_id, edge_id)

    subject_node = node('SUBJECT', subject.name, 'subject')
    resource = node('RESOURCE', material.filename, material.id, 'document')
    resource_edge = part(resource, subject_node)
    for chunk in chunks:
        cite(chunk, node_id=resource)
        cite(chunk, edge_id=resource_edge)
        parent = resource
        chapter, section = (chunk.chapter or '').strip(), (chunk.section or '').strip()
        # The legacy font-size parser emits these placeholder chapters even
        # where no actual heading was observed.
        if chapter and chapter not in {'Chapter 1', 'Unknown Chapter', 'Preface'}:
            parent = node('MODULE', chapter, material.id, 'chapter', chapter)
            cite(chunk, node_id=parent)
            cite(chunk, edge_id=part(parent, resource))
        if section:
            child = node('CONCEPT', section, material.id, 'section', chapter, section)
            cite(chunk, node_id=child)
            cite(chunk, edge_id=part(child, parent))

    # A parser/version change that would erase older structural evidence is a
    # distinct operation. Leave all old rows intact and replace via a new
    # upload; this request only enriches, never strips, earlier evidence.
    prior = db.query(GraphEvidence.id).filter_by(subject_id=subject.id, material_id=material.id,
                                                extraction_method=MODE).all()
    if any(key.startswith('pdf_') and key not in evidence for key, in prior):
        raise WorkspaceError(409, 'GRAPH_REBUILD_REQUIRED', 'Existing evidence needs an explicit replacement resource.')

    def existing(model, keys):
        # Keep below older SQLite's expression parameter limit.
        result = {}
        keys = list(keys)
        for i in range(0, len(keys), 400):
            result.update({row.id: row for row in db.query(model).filter(model.id.in_(keys[i:i+400]))})
        return result

    old_nodes = existing(ConceptNode, nodes)
    for key, (kind, label) in nodes.items():
        old = old_nodes.get(key)
        if old is None:
            old_nodes[key] = ConceptNode(id=key, subject_id=subject.id, canonical_key=key, display_name=label,
                                         node_type=kind, extraction_method=MODE)
            db.add(old_nodes[key])
        elif (old.subject_id, old.canonical_key, old.node_type) != (subject.id, key, kind):
            raise WorkspaceError(409, 'GRAPH_REBUILD_REQUIRED', 'An existing graph identity could not be verified.')
    db.flush()

    old_edges = existing(ConceptEdge, edges)
    for key, (child, parent) in edges.items():
        old = old_edges.get(key)
        if old is None:
            old_edges[key] = ConceptEdge(id=key, subject_id=subject.id, source_node_id=child,
                                        target_node_id=parent, relation_type='PART_OF', extraction_method=MODE)
            db.add(old_edges[key])
        elif (old.subject_id, old.source_node_id, old.target_node_id, old.relation_type) != (
                subject.id, child, parent, 'PART_OF'):
            raise WorkspaceError(409, 'GRAPH_REBUILD_REQUIRED', 'An existing graph edge could not be verified.')
    db.flush()

    old_evidence = existing(GraphEvidence, evidence)
    for key, (chunk, node_id, edge_id) in evidence.items():
        old = old_evidence.get(key)
        if old is None:
            db.add(GraphEvidence(id=key, subject_id=subject.id, material_id=material.id, chunk_id=chunk.id,
                                 node_id=node_id, edge_id=edge_id, page_number=chunk.page_number,
                                 snippet=chunk.text[:200], extraction_method=MODE))
        elif (old.subject_id, old.material_id, old.chunk_id, old.node_id, old.edge_id) != (
                subject.id, material.id, chunk.id, node_id, edge_id):
            raise WorkspaceError(409, 'GRAPH_REBUILD_REQUIRED', 'Existing graph evidence could not be verified.')
    db.flush()
    from sqlalchemy import func
    for column, items in [(GraphEvidence.node_id, old_nodes), (GraphEvidence.edge_id, old_edges)]:
        ids = list(items)
        for i in range(0, len(ids), 400):
            counts = dict(db.query(column, func.count(GraphEvidence.id)).filter(
                GraphEvidence.subject_id == subject.id, column.in_(ids[i:i+400])).group_by(column).all())
            for key in ids[i:i+400]:
                items[key].evidence_count = counts.get(key, 0)
