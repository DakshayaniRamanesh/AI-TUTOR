"""Actor-scoped read-only snapshots and existing subject layout writes."""
from sqlalchemy import select

from backend.application.knowledge.graph_layout_service import upsert_node_layout
from backend.application.knowledge.graph_query_service import GraphQueryService
from backend.infrastructure.persistence.database import ConceptNode

from .owned_workspace import WorkspaceError


class OwnedGraph:
    def __init__(self, workspace):
        self.workspace = workspace
        self.query = GraphQueryService(workspace.Session)

    def subject(self, subject_id):
        with self.workspace.Session() as db:
            self.workspace._authorize_actor(db)
            self.workspace._subject(db, subject_id)
        snapshot = self.query.get_subject_snapshot(subject_id, actor_id=self.workspace.actor)
        if any(node.id.startswith('pdf_') and node.node_type.value == 'RESOURCE' for node in snapshot.nodes):
            snapshot.build_state = 'PARTIAL'  # Explicit PDF structure, not semantic analysis.
        return snapshot

    def global_snapshot(self):
        with self.workspace.Session() as db:
            self.workspace._authorize_actor(db)
        return self.query.get_global_snapshot(actor_id=self.workspace.actor)

    def layout(self, subject_id, node_id, payload):
        with self.workspace.Session() as db:
            self.workspace._begin_write(db)
            self.workspace._authorize_actor(db)
            self.workspace._subject(db, subject_id)
            if db.scalar(select(ConceptNode.id).where(
                    ConceptNode.id == node_id, ConceptNode.subject_id == subject_id)) is None:
                raise WorkspaceError(404,'NODE_NOT_FOUND','Graph node not found.')
            intent = {'subject_id':subject_id, 'node_id':node_id, 'x':payload.x,'y':payload.y}
            if self.workspace._receipt(db,payload.request_id,'SUBJECT_LAYOUT',intent):
                return
            upsert_node_layout(db,node_id,'SUBJECT',subject_id,payload.x,payload.y,True)
            self.workspace._receipt(db,payload.request_id,'SUBJECT_LAYOUT',intent,node_id)
            db.commit()
