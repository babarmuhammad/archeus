"""Branches of core/application/executions.py that no earlier test pinned (T-gaps27 A).

Probes, by source line:
- executions.py:499-505  imports(): the seeded-import route, a clean exit only
- executions.py:649-653  _missing_import(): a seeded clean end with no import
- executions.py:464-479  _usage(): aliases, and what is refused
- executions.py:446-461  _served(): a level is never lowered, a model change at one level wins
- executions.py:96-99    charged_attempts(): a legacy row (charged None) is an attempt
- executions.py:1053-1072 _label(): the chip's words for a command (.exe, verbs, arguments)
- executions.py:1056-1064 _label(): the chip's words for a harness tool and a web action
- executions.py:1060     defect: a backslash-rooted UNC path is labelled "in the workspace"
- executions.py:433-439  defect: the progress event keeps the oldest lines when the byte cap bites
- executions.py:1287-1299 inventory(): a recorded inventory that is not an object is named, not returned

Pure functions are called directly. record_progress runs with its lifecycle load and its
event append swapped out, so only its own line selection is under test.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import entities
from archeus.infra.artifacts import store


def _action(**kw):
    base = dict(chip_host=None, argv=None, target=None, action_class='exec')
    return SimpleNamespace(**dict(base, **kw))


@pytest.mark.parametrize('state, exit_code, killed, halted, output, route', [
    ('RUNNING', 0, False, False, False, True),
    ('STARTING', 0, False, False, True, True),
    ('STARTING', 0, False, False, False, False),
    ('PAUSING', 0, False, False, True, False),
    ('RUNNING', 1, False, False, False, False),
    ('RUNNING', 0, True, False, False, False),
    ('RUNNING', 0, False, True, False, False),
])
def test_imports_takes_only_a_clean_running_end(state, exit_code, killed, halted, output, route):
    assert X.imports(state, exit_code, killed, halted, output) is route


def test_missing_import_names_why_a_seeded_clean_end_has_none():
    seeded = SimpleNamespace(seed_revision='a' * 40)
    assert X._missing_import(SimpleNamespace(seed_revision=None), None, None) is None
    assert X._missing_import(seeded, 'b' * 40, None) is None
    assert X._missing_import(seeded, None, None) == 'no import: none was made'
    assert X._missing_import(seeded, None, 'the tree was dirty') == \
        'no import: the tree was dirty'


def test_usage_maps_provider_names_and_refuses_bad_figures():
    got = X._usage({'input_tokens': 5, 'output_tokens': 7, 'cache_read_input_tokens': 2,
                    'cache_creation_input_tokens': 1, 'total_cost_usd': 0.25})
    assert got == {'tokens_in': 5, 'tokens_out': 7, 'cache_read': 2, 'cache_write': 1,
                   'cost_usd': 0.25}
    assert X._usage({'tokens_in': True, 'tokens_out': -1, 'cache_read': 2.0,
                     'cost_usd': -0.5, 'unknown': 9, 'cache_write': float('nan')}) == {}
    assert X._usage(None) == {}


def test_served_never_lowers_a_level_and_a_model_change_wins_only_at_one_level():
    levels = entities.PROVENANCE_LEVELS
    assert levels == ('REQUESTED', 'ROUTED', 'SERVED', 'BILLED')
    fresh = SimpleNamespace(served_level=None, served_model=None)
    assert X._served(fresh, {'level': 'REQUESTED', 'model': 'm1'}) == {
        'served_level': 'REQUESTED', 'served_model': 'm1'}
    assert X._served(fresh, {'level': 'SERVED', 'model': 'm1'}) == {
        'served_level': 'SERVED', 'served_model': 'm1', 'model_revision': 'm1'}
    served = SimpleNamespace(served_level='SERVED', served_model='m1')
    assert X._served(served, {'level': 'ROUTED', 'model': 'm2'}) == {}
    assert X._served(served, {'level': 'SERVED', 'model': 'm1'}) == {}
    assert X._served(served, {'level': 'SERVED', 'model': 'm2'})['model_revision'] == 'm2'
    assert X._served(served, {'level': 'FOO', 'model': 'm2'}) == {}
    assert X._served(served, {'level': 'BILLED', 'model': 'x' * 300})['served_model'] == 'x' * 200


class _Tx:
    def __init__(self, charges):
        self.rows = [SimpleNamespace(entity=SimpleNamespace(charged=c)) for c in charges]

    def where(self, entity, **eq):
        assert entity is entities.Execution and eq == {'task_id': 'task-1'}
        return self.rows


def test_charged_attempts_counts_legacy_rows_and_leaves_out_uncharged_ones():
    assert X.charged_attempts(_Tx([None, True, False, True]), 'task-1') == 3
    assert X.charged_attempts(_Tx([False]), 'task-1') == 0


@pytest.mark.parametrize('action, label', [
    (_action(argv=['C:\\Program Files\\Git\\cmd\\git.exe', 'PUSH', 'origin']), 'git push'),
    (_action(argv=['/usr/bin/NPM', 'install']), 'npm install'),
    (_action(argv=['node.EXE', 'x.js']), 'node'),
    (_action(argv=['weird.exe', 'x']), 'a program'),
    (_action(argv=['git', 'the-secret-value']), 'git'),
    (_action(argv=['git'], chip_host='example.com'), 'example.com'),
    (_action(argv=['git', 'status'], target='shell'), 'shell'),
    (_action(action_class='read', target='C:\\repo\\x.txt'), 'a file outside the workspace'),
    (_action(action_class='read', target='src/app.py'), 'a file in the workspace'),
    (_action(action_class='write_repo', target='/etc/hosts'), 'a file outside the workspace'),
    (_action(action_class='web', target='search'), 'search'),
    (_action(action_class='web', target='https://example.org/x'), ''),
    (_action(action_class='exec'), 'a tool'),
])
def test_label_names_the_tool_and_verb_and_never_an_argument(action, label):
    assert X._label(action) == label


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: executions.py:1060 a backslash-rooted UNC path is not matched as absolute, so it is labelled in the workspace')
def test_label_puts_a_backslash_rooted_path_outside_the_workspace():
    got = X._label(_action(action_class='read', target='\\\\server\\share\\notes.txt'))
    assert got == 'a file outside the workspace'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: executions.py:433-439 the byte cap keeps the oldest of the last 20 lines and drops the newest')
def test_progress_event_keeps_the_newest_output_when_the_byte_cap_bites(monkeypatch):
    lines = ['line %02d ' % i + 'x' * 140 for i in range(20)]
    events = []
    monkeypatch.setattr(X, '_event', lambda tx, type_, e, actor, payload, mission=None:
                        events.append((type_, payload)))
    monkeypatch.setattr(X.lifecycle, 'load', lambda tx, cls, id_: SimpleNamespace(
        entity=SimpleNamespace(id='ex-1', state='RUNNING', stream_offset=0, usage=None,
                               pressure=None, context=None, served_level=None,
                               served_model=None)))
    tx = SimpleNamespace(update=lambda *a, **k: None)
    X.record_progress(tx, actor=None, execution_id='ex-1', offset=100, events=20, lines=lines)
    (kind, payload), = events
    assert kind == 'execution.progress'
    assert len(payload['last']) < 20 and sum(map(len, payload['last'])) <= X.EVENT_BYTES
    assert payload['last'][-1] == lines[-1]


def test_inventory_names_a_recorded_value_that_is_not_an_object(monkeypatch):
    monkeypatch.setattr(store, 'get', lambda sha, home=None: b'[1, 2]')
    assert X.inventory('c' * 64) == {'unavailable': 'the inventory is not an object'}
    monkeypatch.setattr(store, 'get', lambda sha, home=None: b'{"sources": []}')
    assert X.inventory('c' * 64) == {'sources': []}
    assert X.inventory(None) is None
