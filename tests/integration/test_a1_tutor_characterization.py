"""Real tutor/repository/math path; context retrieval is explicitly mocked."""
from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.services.memory.repositories import MemoryRepository
from app.services.tutoring import orchestrator as tutor_module
from app.services.tutoring.orchestrator import TutorOrchestrator
from app.storage.database import Base, User, Subject, Notebook
from app.storage.models.learning import ReasoningStep, ValidationEvent
from shared.contracts.context import ContextBundle, ContextRequest, RetrievedEvidence
from shared.contracts.reasoning import CanvasAnchor, ValidationVerdict
from shared.contracts.tutoring import FeedbackSeverity


@pytest.fixture
def tutor(tmp_path):
    engine = create_engine("sqlite:///" + str(tmp_path / "a1-only.db"))
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with factory() as db:
        db.add_all([User(id="a1-user", username="a1-user"),
            Subject(id="a1-subject", user_id="a1-user", name="Synthetic algebra"),
            Notebook(id="a1-board", subject_id="a1-subject")])
        db.commit()
    repo = MemoryRepository(session_factory=factory)
    session = repo.start_learning_session("a1-board", "a1-user", "a1-subject")
    attempt = repo.start_problem_attempt(session, problem_text="Solve 2x=4")
    builder = Mock()
    anchor = CanvasAnchor(board_id="a1-board", board_revision="7", item_ids=["a1-ink"])
    evidence = RetrievedEvidence(chunk_id="a1-chunk", material_id="a1-material",
        document_title="Synthetic notes", page_number=1, snippet="Divide both sides equally.")
    def context(request):
        return ContextBundle(request_id=request.request_id,
            current_work_text=request.user_query, canvas_anchor=anchor,
            retrieved_evidence=[evidence])
    builder.build_context.side_effect = context
    orchestrator = TutorOrchestrator(repo, builder)
    def request(text, revision=1, mode="CHECK_STEP"):
        return ContextRequest(request_id=f"a1-request-{revision}",
            user_id="a1-user", subject_id="a1-subject", notebook_id="a1-board",
            session_id=session, attempt_id=attempt, canvas_revision=7,
            semantic_block_id=f"a1-block-{revision}", group_revision=revision,
            user_query=text, tutor_mode=mode)
    yield orchestrator, repo, factory, request, anchor, evidence
    engine.dispose()


def test_first_step_is_unknown_and_persisted_with_identity(tutor):
    orchestrator, repo, factory, request, anchor, evidence = tutor
    req = request("2x=4")
    response = orchestrator.process_request(req)
    assert response.verdict is ValidationVerdict.UNKNOWN
    assert response.feedback_text == "I read: 2x=4\nFirst step captured. Write the next step and I can verify the transition."
    assert response.severity is FeedbackSeverity.INFO
    for field in ("request_id", "subject_id", "notebook_id", "session_id",
                  "attempt_id", "canvas_revision", "semantic_block_id"):
        assert getattr(response, field) == getattr(req, field)
    assert response.anchors == [anchor]
    assert response.citations[0].model_dump() == {
        "schema_version": "1.0.0", "chunk_id": evidence.chunk_id,
        "material_id": evidence.material_id, "document_title": evidence.document_title,
        "chapter": None, "section": None, "page_number": 1, "snippet": evidence.snippet}
    assert response.source_mode == "OFFLINE_LOCAL"
    assert response.spoken_text
    with factory() as db:
        step = db.query(ReasoningStep).one()
        assert step.validation_verdict == "UNKNOWN"
        assert step.group_id == req.semantic_block_id
        assert step.group_revision == req.group_revision
        assert step.previous_step_id is None
        event = db.query(ValidationEvent).one()
        assert event.reasoning_step_id == step.id
        assert event.verdict == "UNKNOWN"


def test_invalid_parse_does_not_persist_a_step(tutor):
    orchestrator, repo, factory, request, anchor, evidence = tutor
    response = orchestrator.process_request(request("x==2"))
    assert response.verdict is ValidationVerdict.UNKNOWN
    assert response.feedback_text == "I couldn't quite read that math. Could you rewrite it clearer?"
    assert response.anchors == [anchor]
    assert response.citations == []
    with factory() as db:
        assert db.query(ReasoningStep).count() == 0
        assert db.query(ValidationEvent).count() == 0


def test_corrected_step_uses_last_noninvalid_parent(tutor, monkeypatch):
    orchestrator, repo, factory, request, anchor, evidence = tutor
    real_validator = tutor_module.validate_transition
    validator = Mock(wraps=real_validator)
    monkeypatch.setattr(tutor_module, "validate_transition", validator)
    orchestrator.process_request(request("2x=4"))
    parent = repo.get_recent_steps(request("").attempt_id)[0]
    wrong = orchestrator.process_request(request("x=3", 2))
    assert wrong.verdict is ValidationVerdict.INVALID
    assert wrong.severity is FeedbackSeverity.WARNING
    correct = orchestrator.process_request(request("x=2", 3, "AUTO_CHECK"))
    assert correct.verdict is ValidationVerdict.VALID
    assert correct.feedback_text == "I read: x=2\nSolution sets are identical."
    assert correct.tutor_mode.value == "AUTO_CHECK"
    assert validator.call_count == 2
    assert all(call.kwargs["step_id"] == parent.id for call in validator.call_args_list)
    with factory() as db:
        steps = db.query(ReasoningStep).order_by(ReasoningStep.sequence_number).all()
        assert [s.validation_verdict for s in steps] == ["UNKNOWN", "INVALID", "VALID"]
        assert [s.previous_step_id for s in steps] == [None, parent.id, parent.id]
        assert steps[-1].group_revision == 3
        assert db.query(ValidationEvent).count() == 3


def test_unknown_multivariable_transition_stays_cautious(tutor):
    orchestrator, repo, factory, request, anchor, evidence = tutor
    orchestrator.process_request(request("x+y=2"))
    response = orchestrator.process_request(request("x=2-y", 2))
    assert response.verdict is ValidationVerdict.UNKNOWN
    assert "couldn't verify this transition automatically" in response.feedback_text
    assert response.severity is FeedbackSeverity.INFO
    assert response.socratic_hints == ["Can you break that down into a smaller step?"]


def test_request_retry_after_later_work_preserves_original_verdict(tutor):
    orchestrator, repo, factory, request, anchor, evidence = tutor
    first = request('2x=4')
    initial = orchestrator.process_request(first)
    orchestrator.process_request(request('x=2', 2))
    retry = orchestrator.process_request(first)
    assert retry.verdict == initial.verdict
    assert retry.feedback_text == initial.feedback_text
    with factory() as db:
        assert db.query(ReasoningStep).count() == db.query(ValidationEvent).count() == 2


def test_legacy_bridge_carries_group_and_anchor_to_real_context_and_history(tutor):
    from types import SimpleNamespace
    from backend.application.context.context_builder import ContextBuilder
    from backend.infrastructure.persistence.learning import CanvasAnchorRecord
    orchestrator,repo,factory,request,anchor,evidence=tutor
    orchestrator.context_builder=ContextBuilder(repo,
        search_service=SimpleNamespace(search=lambda **kw:[]),
        graph_service=SimpleNamespace(get_one_hop_context=lambda **kw:{}))
    req=request('2x=4')
    feedback=orchestrator.process_student_input(req.attempt_id,'2x=4',group_id='legacy-ink',
        group_revision=7,anchors=[anchor.model_dump(mode='json')],subject_id=req.subject_id,notebook_id=req.notebook_id)
    retry=orchestrator.process_student_input(req.attempt_id,'2x=4',group_id='legacy-ink',
        group_revision=7,anchors=[anchor.model_dump(mode='json')],subject_id=req.subject_id,notebook_id=req.notebook_id)
    assert feedback.verdict==retry.verdict==ValidationVerdict.UNKNOWN
    assert feedback.anchors==[anchor]
    with factory() as db:
        step=db.query(ReasoningStep).one()
        assert (step.group_id,step.group_revision)==('legacy-ink',7)
        stored=db.query(CanvasAnchorRecord).one()
        assert stored.board_id==anchor.board_id
        assert stored.board_revision==anchor.board_revision


def test_explain_uses_injected_provider_without_a_live_call(tutor):
    from types import SimpleNamespace
    orchestrator,repo,factory,request,anchor,evidence=tutor
    calls=[]
    def generate(*args,**kwargs):
        calls.append(args[0]);return 'Synthetic explanation grounded in [1].'
    orchestrator.provider=SimpleNamespace(generate_content=generate)
    response=orchestrator.process_request(request('Explain division',mode='EXPLAIN'))
    assert response.feedback_text=='Synthetic explanation grounded in [1].'
    assert response.citations[0].chunk_id==evidence.chunk_id
    assert len(calls)==1
    assert evidence.snippet in calls[0]
