from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.infrastructure.persistence.database import Base, set_sqlite_pragma
from backend.infrastructure.persistence.repositories import MemoryRepository
from backend.infrastructure.persistence.learning import ReasoningStep, ValidationEvent


@pytest.fixture
def history(tmp_path):
    engine = create_engine('sqlite:///' + (tmp_path / 'history.db').as_posix())
    event.listen(engine, 'connect', set_sqlite_pragma)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    repo = MemoryRepository(factory)
    session = repo.start_learning_session()
    attempt = repo.start_problem_attempt(session)
    yield repo, factory, attempt
    engine.dispose()


def test_concurrent_appends_have_unique_order(history):
    repo, factory, attempt = history
    with ThreadPoolExecutor(max_workers=6) as workers:
        ids = list(workers.map(lambda n: repo.append_reasoning_step(attempt, f'x={n}', request_id=f'req-{n}'), range(12)))
    assert len(set(ids)) == 12
    assert [s.sequence_number for s in repo.get_recent_steps(attempt, 20)] == list(range(1,13))


def test_concurrent_request_retries_and_content_conflict(history):
    repo, factory, attempt = history
    with ThreadPoolExecutor(max_workers=4) as workers:
        ids = list(workers.map(lambda _: repo.append_reasoning_step(attempt, 'x=2', request_id='same'), range(8)))
    assert len(set(ids)) == 1
    with pytest.raises(ValueError, match='different content'):
        repo.append_reasoning_step(attempt, 'x=3', request_id='same')
    repo.update_step_validation(ids[0], 'VALID', 'Identical')
    repo.update_step_validation(ids[0], 'VALID', 'Identical')
    with factory() as db:
        assert db.query(ReasoningStep).count() == db.query(ValidationEvent).count() == 1


def test_group_revisions_keep_old_text_and_verdict(history):
    repo, factory, attempt = history
    first = repo.append_reasoning_step(attempt, 'x=3', group_id='ink', group_revision=1)
    repo.update_step_validation(first, 'INVALID', 'Incorrect')
    second = repo.append_reasoning_step(attempt, 'x=2', group_id='ink', group_revision=2)
    assert second != first
    with factory() as db:
        assert db.get(ReasoningStep, first).recognized_text == 'x=3'
        assert db.get(ReasoningStep, first).validation_verdict == 'INVALID'
        assert db.get(ReasoningStep, second).replaces_step_id == first
    assert repo.append_reasoning_step(attempt, 'x=2', group_id='ink', group_revision=2) == second


def test_sequence_after_gap_and_foreign_attempt_ancestry(history):
    repo, factory, attempt = history
    one = repo.append_reasoning_step(attempt, 'x=1')
    repo.append_reasoning_step(attempt, 'x=2')
    with factory() as db:
        db.delete(db.get(ReasoningStep, one)); db.commit()
    three = repo.append_reasoning_step(attempt, 'x=3')
    with factory() as db:
        assert db.get(ReasoningStep, three).sequence_number == 3
    other = repo.start_problem_attempt(repo.start_learning_session())
    with pytest.raises(ValueError, match='same attempt'):
        repo.append_reasoning_step(other, 'x=4', previous_step_id=three)


def test_retry_cannot_change_anchor_identity(history):
    repo,factory,attempt=history
    repo.append_reasoning_step(attempt,'x=2',request_id='anchored',anchors=[{'board_id':'first','item_ids':['ink']}])
    with pytest.raises(ValueError,match='different anchors'):
        repo.append_reasoning_step(attempt,'x=2',request_id='anchored',anchors=[{'board_id':'other','item_ids':['ink']}])
