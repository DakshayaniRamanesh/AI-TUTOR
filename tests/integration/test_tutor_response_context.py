"""Exercise the actual stale-context predicate without constructing the GUI."""
from types import SimpleNamespace

import pytest

from app.workers.request_context import context_has_changed
from shared.contracts.context import ContextRequest


def fixture():
    request = ContextRequest(request_id='request', subject_id='subject', notebook_id='board',
                             session_id='session', attempt_id='attempt', canvas_revision=0,
                             semantic_block_id='block', group_revision=0)
    scene = SimpleNamespace(revision=0, active_block_id='block',
        stroke_grouper=SimpleNamespace(groups={'block': SimpleNamespace(revision=0)}))
    window = SimpleNamespace(current_subject_id='subject', _current_notebook_id='board',
                             current_learning_session_id='session', current_attempt_id='attempt', scene=scene)
    return request, window


def test_unchanged_context_is_current():
    request, window = fixture()
    assert not context_has_changed(window, request)


@pytest.mark.parametrize('field', [
    'current_subject_id', '_current_notebook_id', 'current_learning_session_id', 'current_attempt_id',
])
def test_identity_switch_is_stale(field):
    request, window = fixture()
    setattr(window, field, 'other')
    assert context_has_changed(window, request)


@pytest.mark.parametrize('change', ['canvas_revision', 'active_block', 'group_revision', 'reset'])
def test_canvas_and_group_changes_are_stale_even_from_revision_zero(change):
    request, window = fixture()
    if change == 'canvas_revision':
        window.scene.revision += 1
    elif change == 'active_block':
        window.scene.active_block_id = 'other'
    elif change == 'group_revision':
        window.scene.stroke_grouper.groups['block'].revision += 1
    else:
        window.scene.stroke_grouper.groups.clear()
    assert context_has_changed(window, request)
