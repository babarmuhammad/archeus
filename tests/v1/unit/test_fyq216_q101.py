"""Q101 (owner, 20 Nov): Task.failure_class takes only the fixed list; a stored value
outside it still decodes, as 'human' (NOT_RETRYABLE: blocked, not replanned)."""

from archeus.core.domain import entities, ids


def _task(**kw):
    return entities.Task(id=ids.new_id('task'), plan_id=ids.new_id('plan'),
                         mission_id=ids.new_id('mission'), key='t1', title='t', kind='research',
                         **kw)


def test_fyq216_q101_legacy_failure_class_decodes_as_human():
    data = dict(_task().to_dict(), failure_class='old free text')
    assert entities.Task.from_dict(data).failure_class == 'human'


def test_fyq216_q101_listed_failure_class_decodes_unchanged():
    data = dict(_task(failure_class='import').to_dict())
    assert entities.Task.from_dict(data).failure_class == 'import'
