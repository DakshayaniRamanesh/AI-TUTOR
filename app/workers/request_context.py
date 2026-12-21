"""Read-only identity checks for late desktop worker results."""


def context_has_changed(window, request):
    for request_field, active_field in (
        ('subject_id', 'current_subject_id'),
        ('notebook_id', '_current_notebook_id'),
        ('session_id', 'current_learning_session_id'),
        ('attempt_id', 'current_attempt_id'),
    ):
        expected = getattr(request, request_field, None)
        if expected is not None and expected != getattr(window, active_field, None):
            return True

    scene = getattr(window, 'scene', None)
    block = getattr(request, 'semantic_block_id', None)
    revision = getattr(request, 'canvas_revision', None)
    group_revision = getattr(request, 'group_revision', None)
    if block is not None and hasattr(scene, 'active_block_id') and block != scene.active_block_id:
        return True
    if revision is not None and hasattr(scene, 'revision') and revision != scene.revision:
        return True
    grouper = getattr(scene, 'stroke_grouper', None)
    if grouper is not None and block is not None and group_revision is not None:
        group = grouper.groups.get(block)
        if group is None or group.revision != group_revision:
            return True
    return False
