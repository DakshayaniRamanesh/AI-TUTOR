# Kestrel — Database Architecture (post-rashad2)

Updated: 20 December 2026. Current source: `main` at `270dfee57f8fea809c7d606741cb8d811534a8a8`, merged from `rashad2` (`45651ed`) and pushed to `origin/main`. Comparison baseline: `72ee982` from the 16 December audit.

**The current assessment below supersedes the original audit wherever they differ.** The original report is preserved in a collapsed historical section at the end, with its original source links and verification results. Historical findings are not claims about the merged version.

This update involved source comparison and focused checks, not a new end-to-end product certification. No further application-source fixes were made during this documentation update. See TECHNICAL_DEBT.md for the complete issue disposition and test limits.

## Current schema and persistence assessment

The earlier claim that learner_observations and graph_evidence are missing is obsolete for this merged snapshot. Both now have ORM models and migrations. GraphLayout and GraphLayoutState add layout storage; concept nodes gain canonical identity/aliases and metadata; edges now refer to source_node_id/target_node_id and relation_type while legacy name fields remain for migration compatibility.

The audit ran a fresh SQLite upgrade through all twelve revisions to **f1a2b3c4d5e6**. The tables graph_evidence, graph_layout, graph_layout_state and learner_observations were present. A subsequent empty-subject deletion succeeded, whereas it failed at the baseline. This does not certify populated cascading deletion, vector cleanup, notebook-file failures or all historical database upgrades.

Sources: [app/storage/database.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database.py#L1); [app/storage/models/learning.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/models/learning.py#L1); [app/storage/database_ops.py · delete_subject](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database_ops.py#L81); [alembic/versions/f1a2b3c4d5e6_repair_runtime_schema.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/alembic/versions/f1a2b3c4d5e6_repair_runtime_schema.py#L1).

## Migration chain

| Revision | Parent | File |
|---|---|---|
| 03d582597c20 | d061cfa82751 | [alembic/versions/03d582597c20_initial_schema.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/alembic/versions/03d582597c20_initial_schema.py#L1) |
| 2788c95f1c69 | 4996ac6ad613 | [alembic/versions/2788c95f1c69_subject_brain_ingestion.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/alembic/versions/2788c95f1c69_subject_brain_ingestion.py#L1) |
| 3660ad06ce3c | 03d582597c20 | [alembic/versions/3660ad06ce3c_add_schema_invariants.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/alembic/versions/3660ad06ce3c_add_schema_invariants.py#L1) |
| 3ed8cb85d605 | d694b2dbb8cf | [alembic/versions/3ed8cb85d605_add_aliases_json_to_conceptnode.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/alembic/versions/3ed8cb85d605_add_aliases_json_to_conceptnode.py#L1) |
| 4996ac6ad613 | 3660ad06ce3c | [alembic/versions/4996ac6ad613_add_group_id_and_group_revision_to_.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/alembic/versions/4996ac6ad613_add_group_id_and_group_revision_to_.py#L1) |
| 6f9fbf64e222 | 2788c95f1c69 | [alembic/versions/6f9fbf64e222_update_graph_models_for_phase_3_batch_.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/alembic/versions/6f9fbf64e222_update_graph_models_for_phase_3_batch_.py#L1) |
| a1b2c3d4e5f6 | 3ed8cb85d605 | [alembic/versions/a1b2c3d4e5f6_add_learner_observations.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/alembic/versions/a1b2c3d4e5f6_add_learner_observations.py#L1) |
| d061cfa82751 | None | [alembic/versions/d061cfa82751_add_reasoning_and_memory_tables.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/alembic/versions/d061cfa82751_add_reasoning_and_memory_tables.py#L1) |
| d694b2dbb8cf | 6f9fbf64e222 | [alembic/versions/d694b2dbb8cf_add_graphlayout.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/alembic/versions/d694b2dbb8cf_add_graphlayout.py#L1) |
| ecb5ad7a15e6 | febdd314c89e | [alembic/versions/ecb5ad7a15e6_add_indexes_to_subjectchunk.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/alembic/versions/ecb5ad7a15e6_add_indexes_to_subjectchunk.py#L1) |
| f1a2b3c4d5e6 | ecb5ad7a15e6 | [alembic/versions/f1a2b3c4d5e6_repair_runtime_schema.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/alembic/versions/f1a2b3c4d5e6_repair_runtime_schema.py#L1) |
| febdd314c89e | a1b2c3d4e5f6 | [alembic/versions/febdd314c89e_add_reasoning_ancestry.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/alembic/versions/febdd314c89e_add_reasoning_ancestry.py#L1) |

Read parent links to determine order; alphabetical order is not migration order. The new repair migration adds runtime graph columns/indexes and backfills legacy graph identifiers. Existing-install data migration, downgrade and concurrency behavior remain unverified.

## Changes in configuration and write paths

- DB_PATH is always defined and get_db_path() resolves a SQLite environment override; SubjectSearchService now calls that helper instead of importing an undefined constant. This fixes the baseline override/import defect for SQLite, but does not make the raw sqlite3 search implementation database-agnostic.
- Alembic respects an explicitly supplied sqlalchemy.url and enables batch rendering/FTS exclusion. The fresh migration probe supplied a disposable relative URL. The exact absolute-Windows-URL interpolation case from the baseline was not rerun; do not mark that compatibility issue universally fixed.
- MemoryRepository adds session-context binding, subject/user inference, ancestry parameters and learner-observation recording/retrieval. Its group revisions can still overwrite existing step data, and sequence allocation still uses count+1.
- delete_subject now removes sessions/attempts/steps, observations, graph evidence/layouts, chunks and resources before the subject. Merge resolution preserves main's notebook-file/index cleanup after the SQL transaction. Remote vector cleanup and atomicity across SQL/files remain unresolved.
- delete_material now invokes graph reconciliation rather than raw graph_evidence SQL. The old update_subject_knowledge_graph legacy helper still needs compatibility review against new required canonical/node-ID fields; source changes do not imply every legacy caller is safe.

Sources: [app/storage/database.py · get_db_path](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database.py#L21); [alembic/env.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/alembic/env.py#L1); [app/services/memory/repositories.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/memory/repositories.py#L1); [app/storage/database_ops.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database_ops.py#L1).

## Current graph and learning relationships

Users own subjects; subjects contain notebooks, materials, videos and graph entities. Materials own hierarchical chunks. GraphEvidence links a subject and optional material/chunk to a node or edge, with page/snippet/confidence metadata. ConceptEdge now uses node-ID FKs. Graph layout records retain scope and node positioning. Learning sessions connect user/notebook/subject; attempts contain reasoning steps, anchors and validation events. LearnerObservation stores user/subject-scoped repeated observations and supporting history IDs. ConceptMemory remains present, but a comprehensive mastery-update model is not established by these changes.

The split across SQL, board JSON/indexes, assets, Git copies, Qdrant, artifacts and job dictionaries is unchanged. Atomic JSON saves, resource ownership/authentication, durable jobs and multi-device synchronization remain open. Android should still use native local persistence and backend-owned compute/search/media; preserve new evidence/ancestry/revision semantics in its contracts.

## Current ORM declarations

These declarations supersede the fourteen-model baseline appendix. They are extracted from the merged source, including relationships and constraints; deployed schema must still be checked against migrations.

### User

[app/storage/database.py · User](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database.py#L38)

```python
class User(Base):
    __tablename__ = 'users'
    id = Column(String, primary_key=True)
    username = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    subjects = relationship('Subject', back_populates='user', cascade='all, delete-orphan')
```

### Subject

[app/storage/database.py · Subject](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database.py#L47)

```python
class Subject(Base):
    __tablename__ = 'subjects'
    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey('users.id'), nullable=False)
    name = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    user = relationship('User', back_populates='subjects')
    notebooks = relationship('Notebook', back_populates='subject', cascade='all, delete-orphan')
    materials = relationship('Material', back_populates='subject', cascade='all, delete-orphan')
    videos = relationship('Video', back_populates='subject', cascade='all, delete-orphan')
    concept_nodes = relationship('ConceptNode', cascade='all, delete-orphan')
    concept_edges = relationship('ConceptEdge', cascade='all, delete-orphan')
```

### Notebook

[app/storage/database.py · Notebook](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database.py#L62)

```python
class Notebook(Base):
    __tablename__ = 'notebooks'
    id = Column(String, primary_key=True)
    subject_id = Column(String, ForeignKey('subjects.id'), nullable=True)
    name = Column(String, default='Untitled Notebook')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    subject = relationship('Subject', back_populates='notebooks')
```

### Material

[app/storage/database.py · Material](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database.py#L73)

```python
class Material(Base):
    __tablename__ = 'materials'
    id = Column(String, primary_key=True)
    subject_id = Column(String, ForeignKey('subjects.id'), nullable=False)
    filename = Column(String, nullable=False)
    file_path = Column(String, nullable=False)
    resource_type = Column(String, default='PDF')
    mime_type = Column(String, nullable=True)
    content_hash = Column(String, nullable=True)
    file_size = Column(Integer, nullable=True)
    ingestion_status = Column(String, default='REGISTERED')
    chunk_count = Column(Integer, default=0)
    ingestion_error = Column(String, nullable=True)
    last_indexed_at = Column(DateTime, nullable=True)
    metadata_json = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    subject = relationship('Subject', back_populates='materials')
    chunks = relationship('SubjectChunk', back_populates='material', cascade='all, delete-orphan')
```

### SubjectChunk

[app/storage/database.py · SubjectChunk](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database.py#L96)

```python
class SubjectChunk(Base):
    __tablename__ = 'subject_chunks'
    __table_args__ = (Index('ix_subject_chunks_content_hash', 'content_hash'), Index('ix_subject_chunks_material_id', 'material_id'), Index('ix_subject_chunks_subject_id', 'subject_id'), Index('ix_subject_chunks_subject_content_type', 'subject_id', 'content_type'))
    id = Column(String, primary_key=True)
    subject_id = Column(String, ForeignKey('subjects.id'), nullable=False)
    material_id = Column(String, ForeignKey('materials.id'), nullable=False)
    chunk_index = Column(Integer, nullable=False)
    document_title = Column(String)
    chapter = Column(String)
    section = Column(String)
    page_number = Column(Integer)
    content_type = Column(String)
    text = Column(String)
    token_count = Column(Integer)
    content_hash = Column(String)
    parent_path = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    subject = relationship('Subject')
    material = relationship('Material', back_populates='chunks')
```

### Video

[app/storage/database.py · Video](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database.py#L126)

```python
class Video(Base):
    __tablename__ = 'videos'
    id = Column(String, primary_key=True)
    subject_id = Column(String, ForeignKey('subjects.id'), nullable=False)
    title = Column(String, nullable=False)
    video_url = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    subject = relationship('Subject', back_populates='videos')
```

### ConceptNode

[app/storage/database.py · ConceptNode](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database.py#L139)

```python
class ConceptNode(Base):
    __tablename__ = 'concept_nodes'
    id = Column(String, primary_key=True)
    subject_id = Column(String, ForeignKey('subjects.id'), nullable=False)
    canonical_key = Column(String, nullable=False)
    display_name = Column(String, nullable=False)
    node_type = Column(String, nullable=False, default='CONCEPT')
    description = Column(String)
    aliases_json = Column(String, default='[]')
    evidence_count = Column(Integer, default=0)
    extraction_method = Column(String)
    confidence = Column(Float)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
```

### ConceptEdge

[app/storage/database.py · ConceptEdge](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database.py#L154)

```python
class ConceptEdge(Base):
    __tablename__ = 'concept_edges'
    id = Column(String, primary_key=True)
    subject_id = Column(String, ForeignKey('subjects.id'), nullable=False)
    source_node_id = Column(String, ForeignKey('concept_nodes.id'), nullable=False)
    target_node_id = Column(String, ForeignKey('concept_nodes.id'), nullable=False)
    relation_type = Column(String, nullable=False)
    source_name = Column(String, nullable=True)
    target_name = Column(String, nullable=True)
    relationship_desc = Column(String, nullable=True)
    evidence_count = Column(Integer, default=0)
    extraction_method = Column(String)
    confidence = Column(Float)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
```

### GraphEvidence

[app/storage/database.py · GraphEvidence](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database.py#L173)

```python
class GraphEvidence(Base):
    __tablename__ = 'graph_evidence'
    id = Column(String, primary_key=True)
    subject_id = Column(String, ForeignKey('subjects.id'), nullable=False)
    material_id = Column(String, ForeignKey('materials.id'), nullable=True)
    chunk_id = Column(String, ForeignKey('subject_chunks.id'), nullable=True)
    node_id = Column(String, ForeignKey('concept_nodes.id'), nullable=True)
    edge_id = Column(String, ForeignKey('concept_edges.id'), nullable=True)
    page_number = Column(Integer, nullable=True)
    snippet = Column(Text, nullable=True)
    extraction_method = Column(String)
    confidence = Column(Float)
    created_at = Column(DateTime, default=datetime.utcnow)
```

### GraphLayoutState

[app/storage/database.py · GraphLayoutState](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database.py#L188)

```python
class GraphLayoutState(Base):
    __tablename__ = 'graph_layout_state'
    id = Column(String, primary_key=True)
    scope_type = Column(String, nullable=False)
    scope_id = Column(String, nullable=True)
    node_id = Column(String, nullable=False)
    x = Column(Float, nullable=False)
    y = Column(Float, nullable=False)
    pinned = Column(Boolean, default=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    graph_revision = Column(Integer, default=0)
```

### GraphLayout

[app/storage/database.py · GraphLayout](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/database.py#L214)

```python
class GraphLayout(Base):
    __tablename__ = 'graph_layout'
    id = Column(String, primary_key=True)
    node_id = Column(String, nullable=False)
    scope_type = Column(String, nullable=False)
    scope_id = Column(String, nullable=True)
    x = Column(Float, nullable=False)
    y = Column(Float, nullable=False)
    pinned = Column(Boolean, default=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
```

### LearningSession

[app/storage/models/learning.py · LearningSession](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/models/learning.py#L18)

```python
class LearningSession(Base):
    __tablename__ = 'learning_sessions'
    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey('users.id'), nullable=True)
    notebook_id = Column(String, ForeignKey('notebooks.id'), nullable=True)
    subject_id = Column(String, ForeignKey('subjects.id'), nullable=True)
    started_at = Column(DateTime, default=datetime.utcnow)
    ended_at = Column(DateTime, nullable=True)
    status = Column(SQLEnum(SessionStatus), default=SessionStatus.CREATED)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    attempts = relationship('ProblemAttempt', back_populates='session', cascade='all, delete-orphan')
    __table_args__ = (Index('ix_learning_sessions_notebook_status', 'notebook_id', 'status'),)
```

### ProblemAttempt

[app/storage/models/learning.py · ProblemAttempt](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/models/learning.py#L38)

```python
class ProblemAttempt(Base):
    __tablename__ = 'problem_attempts'
    id = Column(String, primary_key=True)
    learning_session_id = Column(String, ForeignKey('learning_sessions.id'), nullable=False)
    problem_text = Column(Text, nullable=True)
    problem_latex = Column(Text, nullable=True)
    source_type = Column(String, nullable=True)
    source_reference = Column(String, nullable=True)
    started_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    status = Column(SQLEnum(AttemptStatus), default=AttemptStatus.IN_PROGRESS)
    session = relationship('LearningSession', back_populates='attempts')
    steps = relationship('ReasoningStep', back_populates='attempt', cascade='all, delete-orphan')
    __table_args__ = (Index('ix_problem_attempts_session_status', 'learning_session_id', 'status'),)
```

### ReasoningStep

[app/storage/models/learning.py · ReasoningStep](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/models/learning.py#L59)

```python
class ReasoningStep(Base):
    __tablename__ = 'reasoning_steps'
    id = Column(String, primary_key=True)
    attempt_id = Column(String, ForeignKey('problem_attempts.id'), nullable=False)
    sequence_number = Column(Integer, nullable=False)
    recognized_text = Column(Text, nullable=False)
    recognized_latex = Column(Text, nullable=True)
    normalized_expression = Column(Text, nullable=True)
    content_type = Column(String, nullable=True)
    recognition_confidence = Column(Float, nullable=True)
    group_id = Column(String, nullable=True)
    group_revision = Column(Integer, nullable=True)
    validation_verdict = Column(String, nullable=True)
    previous_step_id = Column(String, ForeignKey('reasoning_steps.id'), nullable=True)
    replaces_step_id = Column(String, ForeignKey('reasoning_steps.id'), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    attempt = relationship('ProblemAttempt', back_populates='steps')
    anchors = relationship('CanvasAnchorRecord', back_populates='step', cascade='all, delete-orphan')
    validation_events = relationship('ValidationEvent', back_populates='step', cascade='all, delete-orphan')
    __table_args__ = (UniqueConstraint('attempt_id', 'sequence_number', name='uq_reasoning_step_attempt_seq'), Index('ix_reasoning_steps_attempt_seq', 'attempt_id', 'sequence_number'))
```

### CanvasAnchorRecord

[app/storage/models/learning.py · CanvasAnchorRecord](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/models/learning.py#L89)

```python
class CanvasAnchorRecord(Base):
    __tablename__ = 'canvas_anchor_records'
    id = Column(String, primary_key=True)
    reasoning_step_id = Column(String, ForeignKey('reasoning_steps.id'), nullable=False)
    board_id = Column(String, nullable=False)
    board_revision = Column(String, nullable=True)
    item_ids = Column(Text, nullable=False)
    bbox_snapshot = Column(Text, nullable=True)
    coordinate_space = Column(String, nullable=False)
    step = relationship('ReasoningStep', back_populates='anchors')
```

### ValidationEvent

[app/storage/models/learning.py · ValidationEvent](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/models/learning.py#L102)

```python
class ValidationEvent(Base):
    __tablename__ = 'validation_events'
    id = Column(String, primary_key=True)
    reasoning_step_id = Column(String, ForeignKey('reasoning_steps.id'), nullable=False)
    validator_name = Column(String, nullable=False)
    verdict = Column(String, nullable=False)
    explanation = Column(Text, nullable=True)
    rule_used = Column(String, nullable=True)
    structured_details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    step = relationship('ReasoningStep', back_populates='validation_events')
```

### ConceptMemory

[app/storage/models/learning.py · ConceptMemory](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/models/learning.py#L117)

```python
class ConceptMemory(Base):
    __tablename__ = 'concept_memory'
    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey('users.id'), nullable=False)
    concept_key = Column(String, nullable=False)
    encounter_count = Column(Integer, default=0)
    success_count = Column(Integer, default=0)
    struggle_count = Column(Integer, default=0)
    mastery_estimate = Column(Float, default=0.0)
    last_encountered = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
```

### LearnerObservation

[app/storage/models/learning.py · LearnerObservation](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/storage/models/learning.py#L131)

```python
class LearnerObservation(Base):
    __tablename__ = 'learner_observations'
    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey('users.id'), nullable=False)
    subject_id = Column(String, ForeignKey('subjects.id'), nullable=True)
    observation_type = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    supporting_attempt_ids_json = Column(Text, default='[]')
    supporting_step_ids_json = Column(Text, default='[]')
    occurrence_count = Column(Integer, default=1)
    status = Column(String, default='ACTIVE')
    confidence = Column(Float, default=1.0)
    first_seen = Column(DateTime, default=datetime.utcnow)
    last_seen = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    __table_args__ = (Index('ix_learner_observations_user_subject', 'user_id', 'subject_id'),)
```

<details>
<summary>Historical baseline — original 16 December audit (superseded where corrected above)</summary>

# Kestrel — Database and Persistence Architecture

Audit date: 16 December 2026. Repository: `DakshayaniRamanesh/AI-TUTOR`, branch `main`, commit `72ee98230d31db8eea44e08392f336e9a732825d` (commit date 25 September 2026). All source links are pinned to this snapshot.

This is a read-only source audit, not a production certification. “Implemented” means a concrete code path exists; it does not mean an end-to-end feature was exercised. Runtime checks and their limits are recorded in TECHNICAL_DEBT.md. No source files were changed. Proposed architecture is explicitly distinguished from existing behavior.

## Storage ownership today

Kestrel currently has several overlapping persistence systems, largely owned by the desktop installation. There is no complete backend-owned user/resource API or synchronization layer. Do not equate the `backend/` directory with authoritative server storage: its subject ingestion/search services import `app.storage` directly.

| Store | Location / configuration | Content | Durability and ownership |
|---|---|---|---|
| Relational database | Default repository-relative storage_data/kestrel.db; KESTREL_DATABASE_URL override | User/subject/resource metadata and reasoning history | Local file by default; SQLAlchemy engine/session; no remote user authorization |
| Board documents | storage_data/boards/<id>.json | Typed item dictionaries and scene metadata | Local whole-document files, separate from SQL transactions |
| Notebook index | storage_data/notebooks_index.json | Name/folder/timestamps | Separate JSON list |
| Folder index | storage_data/folders_index.json | Nested folder identity and parent IDs | Separate JSON list, max depth 10 |
| Materials | storage_data/materials/<subject>_<filename> | Copied PDFs/images | Paths in Material rows; no blob ownership API |
| Git notes repo | storage_data/git_notes_repo by default | Markdown, copied boards, commits/branches, sharing config | Independent Git store; startup can seed example content |
| Qdrant | QDRANT_URL / fallback memory | Document vectors, subject vectors, video cache | External or per-instance ephemeral fallback |
| Artifacts | backend/workspace/artifacts plus videos/pdfs/audio | Generated media, PDFs and TTS data | Local filesystem; Modal Volume in cloud code |
| Job state | Local Python dictionaries / Modal Dict | Generation progress/results | Local lost on restart; Modal state stored separately from SQL |

Sources: [app/storage/database.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database.py#L1); [app/storage/notebook_storage.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/notebook_storage.py#L1); [app/services/collaboration/git_notes_manager.py · GitNotesManager](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/collaboration/git_notes_manager.py#L28); [backend/workspace/artifact_store.py · ArtifactStore](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/artifact_store.py#L5); [backend/local_server.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L1).

## Relational entities and relationships

There are 14 ORM entity classes. Detailed columns are listed in the appendix below; ORM defaults are not necessarily database server defaults.

```mermaid
erDiagram
  users ||--o{ subjects : owns
  subjects ||--o{ notebooks : contains
  subjects ||--o{ materials : contains
  subjects ||--o{ videos : contains
  subjects ||--o{ concept_nodes : contains
  subjects ||--o{ concept_edges : contains
  materials ||--o{ subject_chunks : produces
  learning_sessions ||--o{ problem_attempts : contains
  problem_attempts ||--o{ reasoning_steps : contains
  reasoning_steps ||--o{ canvas_anchor_records : anchors
  reasoning_steps ||--o{ validation_events : validates
  users ||--o{ concept_memory : tracks
```

Learning sessions additionally have nullable foreign keys to users, notebooks, and subjects. SubjectChunk stores both subject_id and material_id. ReasoningStep stores optional self-references previous_step_id/replaces_step_id. ConceptEdge uses source_name/target_name strings, not node-ID foreign keys. CanvasAnchorRecord.board_id is a string with no foreign key to notebooks/board JSON.

| Entity | Role and practical limits |
|---|---|
| User | ID, unique username, created timestamp; no password, token, email verification, or identity-provider association |
| Subject | Required owner user_id; ORM cascades notebooks/materials/videos/concept collections |
| Notebook | Nullable subject for blank notebooks; SQL metadata only, not strokes/items/folders |
| Material | Source file path/type, MIME/hash/size, ingestion status/error/count/index timestamp; no immutable remote object ID |
| SubjectChunk | Hierarchy/page/type/text/hash/index data; relational source for FTS |
| Video | Subject-linked title and URL; no persisted generation job state |
| ConceptNode / ConceptEdge | Subject concept labels/categories/descriptions and named connections; no evidence/provenance table exists |
| LearningSession | Optional owner/notebook/subject, lifecycle status, start/end timestamps |
| ProblemAttempt | Problem text/LaTeX/source fields, session ownership, lifecycle timestamps/status |
| ReasoningStep | Sequence, recognition output/confidence/type, group identity/revision, verdict, previous/replacement links |
| CanvasAnchorRecord | Board and item IDs, optional revision/bbox snapshot, coordinate space |
| ValidationEvent | Validator name, verdict, explanation, optional rule/details |
| ConceptMemory | Encounter/success/struggle counters and mastery estimate; no active writer found in inspected application services |

Sources: [app/storage/database.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database.py#L1); [app/storage/models/learning.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/models/learning.py#L1).

The desktop SubjectsList uses `get_or_create_user("student_01")`. That is an application convenience identity, not authentication. LearningController starts sessions without passing an owner/notebook; notebook loading separately gets or creates a session/attempt tied to that notebook. These flows need an explicit ownership/lifecycle contract for mobile. [app/ui/views/subjects_list.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/views/subjects_list.py#L1); [app/controllers/learning_controller.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/controllers/learning_controller.py#L1); [app/ui/main_window.py · _on_load_notebook_requested](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/main_window.py#L1848).

## Migrations, indexes, and FTS

Migration order is determined by down_revision, not filename/date:

1. `d061cfa82751` (root): reasoning/memory tables, with existence checks. These reference users/notebooks/subjects before the later “initial schema” migration creates those tables.
2. `03d582597c20`: initial core tables and conditional creation of other missing entities.
3. `3660ad06ce3c`: session notebook/status index, attempt session/status index, reasoning attempt/sequence index and unique constraint.
4. `4996ac6ad613`: reasoning group_id/group_revision.
5. `2788c95f1c69` (head): material ingestion fields; subject_chunks; four chunk indexes; FTS5 virtual table and insert/delete/update triggers.

A fresh SQLite upgrade to head **passed** in the audit environment using a disposable relative-path database URL. This does not establish upgrades against all historical installations, downgrades, concurrent migrations, or a non-SQLite database. The Alembic environment builds a separate engine with `engine_from_config`; the SQLite connect-event pragmas attached to the application's engine do not automatically attach to that engine. [alembic/env.py · run_migrations_online](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/alembic/env.py#L57).

The application engine requests foreign_keys=ON, WAL, synchronous=NORMAL, and busy_timeout=5000. Explicit ORM session contexts are used per operation. No database-level uniqueness enforces one active session per notebook, one active attempt per session, one concept per subject/name, or one group per attempt. `(attempt_id, sequence_number)` is unique, but allocation uses row count+1; concurrent writers or gaps can collide. [app/storage/database.py · set_sqlite_pragma](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database.py#L140); [app/services/memory/repositories.py · append_reasoning_step](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/memory/repositories.py#L90).

FTS virtual columns: text, document_title, chapter, section, chunk_id UNINDEXED, subject_id UNINDEXED. Triggers copy normal rowid and content on insert/update and delete corresponding FTS row on deletion. `replace_subject_chunks` deletes and inserts chunks in a relational transaction, invoking those triggers. FTS search sanitizes the query, ORs prefix terms, joins to subject_chunks, and scopes subject_id. Its content_type filter is absent even when the vector branch receives that filter. [alembic/versions/2788c95f1c69_subject_brain_ingestion.py · upgrade](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/alembic/versions/2788c95f1c69_subject_brain_ingestion.py#L21); [backend/workspace/subject_search_service.py · _fts_search](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/subject_search_service.py#L16).

**Configuration defect:** DB_PATH is assigned only in the default database branch, but SubjectSearchService imports DB_PATH unconditionally. Setting KESTREL_DATABASE_URL therefore breaks that import instead of redirecting lexical search. This limits testing, service separation, and deployment. [app/storage/database.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database.py#L1); [backend/workspace/subject_search_service.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/subject_search_service.py#L1).

## Persistence write paths and integrity findings

### Reasoning history

`MemoryRepository` creates active sessions/attempts and appends steps. Same-group revisions can overwrite recognized text in the existing step, clear its verdict, and retain sequence position. This is not an immutable edit history; previous/replaces links are not populated by append. Validation events append separately. A crash between step and validation writes leaves a partial record. Anchors serialize item IDs as JSON text, but current repository code does not persist board_revision/bbox_snapshot from the supplied anchor dictionary. MainWindow's TutorWorker also omits anchors from its orchestrator call. [app/services/memory/repositories.py · append_reasoning_step](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/memory/repositories.py#L90); [app/services/memory/repositories.py · update_step_validation](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/memory/repositories.py#L146); [app/ui/main_window.py · _on_auto_ai_requested](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/main_window.py#L1113).

Malformed first input is assigned the initial VALID verdict, persisted, and only then produces a warning feedback response. The audit reproduced this with `2x = = 4`; stored verdict was VALID. ConceptMemory is a schema foundation, not a verified adaptive learner model.

### Deletion and graph updates

`delete_subject` explicitly deletes from learner_observations and graph_evidence, neither present in ORM models or migrations. On a fresh upgraded database the subject-delete probe failed with `no such table: learner_observations`. `delete_material` and clear-existing graph updates also reference graph_evidence. These are confirmed source/schema mismatches; file cleanup is consequently not reliable through these operations. `delete_subject` also does not explicitly remove subject vector points, so repaired SQL deletion alone would leave Qdrant cleanup to address. [app/storage/database_ops.py · delete_subject](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database_ops.py#L78); [app/storage/database_ops.py · delete_material](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database_ops.py#L157); [app/storage/database_ops.py · update_subject_knowledge_graph](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database_ops.py#L246).

### Notebook and filesystem data

`NotebookStorage.create_notebook` generates a millisecond-time ID, writes board JSON, then updates an index. `save_notebook` writes the full board and then index with ordinary file writes. No atomic replace, filesystem transaction, or write-ahead log spans them. `BoardModel` separately offers a CWD-relative storage path and time-second IDs. SQL notebook records are sometimes created separately using override_id, so JSON index/board/SQL consistency must be reconciled during import. [app/storage/notebook_storage.py · create_notebook](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/notebook_storage.py#L205); [app/storage/notebook_storage.py · save_notebook](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/notebook_storage.py#L238); [app/storage/board_model.py · BoardModel](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/board_model.py#L11); [app/storage/database_ops.py · create_notebook](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database_ops.py#L51).

Canvas dictionaries vary by item type and include Qt path elements, positions, z-order, metadata versions, raw/processed stroke points, text, images/paths, media references, widget state and sometimes executable widget_code. Transient handles/draft layers/remote cursors are excluded by scene serialization. This format is not equivalent to `shared.contracts.ink`; a translator is needed. Arbitrary saved Python code must not become trusted Android document data. [app/ui/canvas_scene.py · to_dict_list](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/canvas_scene.py#L349); [app/ui/canvas_scene.py · create_item_from_dict](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/canvas_scene.py#L527); [app/ui/items/ink_stroke.py · to_dict](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/ui/items/ink_stroke.py#L58).

## Qdrant and artifacts

Document RAG points carry material_id/chunk_index/text/page. Subject points additionally carry subject_id/material_id/chunk_id, document_title/chapter/section/page/content_type/hash. Subject queries enforce subject_id, but this is not user authorization. Points use random UUIDs; SQLite chunk IDs are content/location-derived. Separate in-memory store instances do not share vectors across ingestion and search. Failed real embeddings silently fall back to hash vectors and may still lead to a READY ingestion label. [backend/workspace/qdrant_store.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/qdrant_store.py#L1); [backend/workspace/subject_vector_store.py · ingest_chunks](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/subject_vector_store.py#L111); [backend/workspace/subject_ingestion_service.py · ingest_material](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/workspace/subject_ingestion_service.py#L35).

Local job dictionaries, artifact files, SQL Video rows and client pending-job dictionaries are separate state. Jobs have no shared durable transactional record. Modal persists job summaries in Dict and mounts artifacts Volume, but no SQL resource metadata service is included. Retention, ownership, signed access, recovery/reconciliation and interrupted-job cleanup are unresolved.

## Proposed Android/backend data split

| Data | Proposed owner | Android copy / policy |
|---|---|---|
| Canonical documents and extracted chunks | Backend per authenticated user/subject | Download selected PDFs to app-private cache; retain page/asset IDs |
| Notes/whiteboard operations | Local Room + app-private assets, with explicit synchronization later | Offline-first edits; UUIDs, document schema version, operation/revision history |
| Subject/resource/session metadata | Backend authority when shared; Room cache | Stable server IDs and tombstones; no server filesystem paths |
| Recognized results and validated steps | Backend compute/history; local pending requests | Preserve board/group/attempt/revision provenance; reject stale results |
| Qdrant vectors/cache | Backend only | No on-device Qdrant required for initial tablet |
| Lesson/scene IR and generated media | Backend; private artifact store | Media metadata and bounded downloads; native playback |
| Settings / credentials | Local preferences / Android secure storage; provider keys backend-only | Never distribute Groq/Gemini/Spaces keys in APK |

Before import, back up user data and reconcile SQL notebook IDs, index entries, board JSON, local image/video paths and Git snapshots. Preserve unsupported item payloads as inert data for export/recovery, not executable code. Define asset manifests and checksums. Migration acceptance must compare object counts, geometry, text, pressure/time, graph links and learning-history ownership across representative notebooks. No user data was imported or changed during this audit.

## ORM column appendix

The following declarations are extracted from the inspected model classes. They identify types, foreign keys, nullability/defaults and uniqueness as written; migrations remain authoritative for the actual deployed schema.

### User

Source: [app/storage/database.py · User](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database.py#L29).

```python
__tablename__ = 'users'
id = Column(String, primary_key=True)
username = Column(String, unique=True, nullable=False)
created_at = Column(DateTime, default=datetime.utcnow)
```

### Subject

Source: [app/storage/database.py · Subject](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database.py#L38).

```python
__tablename__ = 'subjects'
id = Column(String, primary_key=True)
user_id = Column(String, ForeignKey('users.id'), nullable=False)
name = Column(String, nullable=False)
created_at = Column(DateTime, default=datetime.utcnow)
```

### Notebook

Source: [app/storage/database.py · Notebook](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database.py#L53).

```python
__tablename__ = 'notebooks'
id = Column(String, primary_key=True)
subject_id = Column(String, ForeignKey('subjects.id'), nullable=True)
name = Column(String, default='Untitled Notebook')
created_at = Column(DateTime, default=datetime.utcnow)
updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
```

### Material

Source: [app/storage/database.py · Material](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database.py#L64).

```python
__tablename__ = 'materials'
id = Column(String, primary_key=True)
subject_id = Column(String, ForeignKey('subjects.id'), nullable=False)
filename = Column(String, nullable=False)
file_path = Column(String, nullable=False)
resource_type = Column(String, default='PDF')
mime_type = Column(String, nullable=True)
content_hash = Column(String, nullable=True)
file_size = Column(Integer, nullable=True)
ingestion_status = Column(String, default='REGISTERED')
chunk_count = Column(Integer, default=0)
ingestion_error = Column(String, nullable=True)
last_indexed_at = Column(DateTime, nullable=True)
metadata_json = Column(String, nullable=True)
created_at = Column(DateTime, default=datetime.utcnow)
```

### SubjectChunk

Source: [app/storage/database.py · SubjectChunk](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database.py#L87).

```python
__tablename__ = 'subject_chunks'
id = Column(String, primary_key=True)
subject_id = Column(String, ForeignKey('subjects.id'), nullable=False)
material_id = Column(String, ForeignKey('materials.id'), nullable=False)
chunk_index = Column(Integer, nullable=False)
document_title = Column(String)
chapter = Column(String)
section = Column(String)
page_number = Column(Integer)
content_type = Column(String)
text = Column(String)
token_count = Column(Integer)
content_hash = Column(String)
parent_path = Column(String)
created_at = Column(DateTime, default=datetime.utcnow)
updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
```

### Video

Source: [app/storage/database.py · Video](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database.py#L111).

```python
__tablename__ = 'videos'
id = Column(String, primary_key=True)
subject_id = Column(String, ForeignKey('subjects.id'), nullable=False)
title = Column(String, nullable=False)
video_url = Column(String, nullable=False)
created_at = Column(DateTime, default=datetime.utcnow)
```

### ConceptNode

Source: [app/storage/database.py · ConceptNode](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database.py#L121).

```python
__tablename__ = 'concept_nodes'
id = Column(String, primary_key=True)
subject_id = Column(String, ForeignKey('subjects.id'), nullable=False)
name = Column(String, nullable=False)
category = Column(String, nullable=False, default='concept')
description = Column(String)
```

### ConceptEdge

Source: [app/storage/database.py · ConceptEdge](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/database.py#L129).

```python
__tablename__ = 'concept_edges'
id = Column(String, primary_key=True)
subject_id = Column(String, ForeignKey('subjects.id'), nullable=False)
source_name = Column(String, nullable=False)
target_name = Column(String, nullable=False)
relationship_desc = Column(String)
```

### LearningSession

Source: [app/storage/models/learning.py · LearningSession](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/models/learning.py#L18).

```python
__tablename__ = 'learning_sessions'
id = Column(String, primary_key=True)
user_id = Column(String, ForeignKey('users.id'), nullable=True)
notebook_id = Column(String, ForeignKey('notebooks.id'), nullable=True)
subject_id = Column(String, ForeignKey('subjects.id'), nullable=True)
started_at = Column(DateTime, default=datetime.utcnow)
ended_at = Column(DateTime, nullable=True)
status = Column(SQLEnum(SessionStatus), default=SessionStatus.CREATED)
created_at = Column(DateTime, default=datetime.utcnow)
updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
__table_args__ = (Index('ix_learning_sessions_notebook_status', 'notebook_id', 'status'),)
```

### ProblemAttempt

Source: [app/storage/models/learning.py · ProblemAttempt](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/models/learning.py#L38).

```python
__tablename__ = 'problem_attempts'
id = Column(String, primary_key=True)
learning_session_id = Column(String, ForeignKey('learning_sessions.id'), nullable=False)
problem_text = Column(Text, nullable=True)
problem_latex = Column(Text, nullable=True)
source_type = Column(String, nullable=True)
source_reference = Column(String, nullable=True)
started_at = Column(DateTime, default=datetime.utcnow)
completed_at = Column(DateTime, nullable=True)
status = Column(SQLEnum(AttemptStatus), default=AttemptStatus.IN_PROGRESS)
__table_args__ = (Index('ix_problem_attempts_session_status', 'learning_session_id', 'status'),)
```

### ReasoningStep

Source: [app/storage/models/learning.py · ReasoningStep](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/models/learning.py#L59).

```python
__tablename__ = 'reasoning_steps'
id = Column(String, primary_key=True)
attempt_id = Column(String, ForeignKey('problem_attempts.id'), nullable=False)
sequence_number = Column(Integer, nullable=False)
recognized_text = Column(Text, nullable=False)
recognized_latex = Column(Text, nullable=True)
normalized_expression = Column(Text, nullable=True)
content_type = Column(String, nullable=True)
recognition_confidence = Column(Float, nullable=True)
group_id = Column(String, nullable=True)
group_revision = Column(Integer, nullable=True)
validation_verdict = Column(String, nullable=True)
previous_step_id = Column(String, ForeignKey('reasoning_steps.id'), nullable=True)
replaces_step_id = Column(String, ForeignKey('reasoning_steps.id'), nullable=True)
created_at = Column(DateTime, default=datetime.utcnow)
__table_args__ = (UniqueConstraint('attempt_id', 'sequence_number', name='uq_reasoning_step_attempt_seq'), Index('ix_reasoning_steps_attempt_seq', 'attempt_id', 'sequence_number'))
```

### CanvasAnchorRecord

Source: [app/storage/models/learning.py · CanvasAnchorRecord](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/models/learning.py#L89).

```python
__tablename__ = 'canvas_anchor_records'
id = Column(String, primary_key=True)
reasoning_step_id = Column(String, ForeignKey('reasoning_steps.id'), nullable=False)
board_id = Column(String, nullable=False)
board_revision = Column(String, nullable=True)
item_ids = Column(Text, nullable=False)
bbox_snapshot = Column(Text, nullable=True)
coordinate_space = Column(String, nullable=False)
```

### ValidationEvent

Source: [app/storage/models/learning.py · ValidationEvent](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/models/learning.py#L102).

```python
__tablename__ = 'validation_events'
id = Column(String, primary_key=True)
reasoning_step_id = Column(String, ForeignKey('reasoning_steps.id'), nullable=False)
validator_name = Column(String, nullable=False)
verdict = Column(String, nullable=False)
explanation = Column(Text, nullable=True)
rule_used = Column(String, nullable=True)
structured_details = Column(Text, nullable=True)
created_at = Column(DateTime, default=datetime.utcnow)
```

### ConceptMemory

Source: [app/storage/models/learning.py · ConceptMemory](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/storage/models/learning.py#L117).

```python
__tablename__ = 'concept_memory'
id = Column(String, primary_key=True)
user_id = Column(String, ForeignKey('users.id'), nullable=False)
concept_key = Column(String, nullable=False)
encounter_count = Column(Integer, default=0)
success_count = Column(Integer, default=0)
struggle_count = Column(Integer, default=0)
mastery_estimate = Column(Float, default=0.0)
last_encountered = Column(DateTime, nullable=True)
updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
```


</details>
