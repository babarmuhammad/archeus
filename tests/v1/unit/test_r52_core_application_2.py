"""R52 probes for archeus/core/application/automations.py and its entity (domain/entities.py
Automation): the name of a written automation (a line break or a control character is
refused by the other named entities, Project.name and Mission.title), the window of a
simulation (an integer of 1 to 180, not a bool or a float), and the boundaries of the
window. Fakes for the transaction and the connection only, as in
test_gaps27_app_authorization_automations_a.py.
"""

import pytest

from archeus.core.application import automations as A
from archeus.core.application import authorization, commands
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref

NOW = '2026-11-17T10:00:00.000Z'
TRIGGER = {'kind': 'event', 'type': 'mission.created', 'where': {}}
TEMPLATE = {'title': 'follow up', 'objective': 'o'}


class _Row:
    def __init__(self, entity):
        self.entity, self.version = entity, 1


class _Event:
    seq = 7


class _FakeTx:
    now = NOW

    def insert(self, entity, actor=None):
        return _Row(entity)

    def append(self, event):
        return _Event()


@pytest.fixture
def writes(monkeypatch):
    monkeypatch.setattr(authorization, '_principal', lambda tx, actor, scope: None)
    monkeypatch.setattr(commands, 'register_principal',
                        lambda tx, kind, scopes: {'id': ids.new_id('principal')})


@pytest.mark.parametrize('name', ['Nightly\n[auto] forged', 'Nightly\x85forged',
                                  'Nightly\x00'],
                         ids=['line-break', 'next-line', 'nul'])
def test_an_automation_name_is_one_line_of_text(name, writes):
    with pytest.raises(ValueError):
        A.create(_FakeTx(), actor=Ref('user_device', ids.new_id('principal')), name=name, trigger=TRIGGER,
                 template=TEMPLATE)


def test_an_automation_name_with_plain_words_is_written_in_draft(writes):
    out = A.create(_FakeTx(), actor=Ref('user_device', ids.new_id('principal')), name='Nightly docs',
                   trigger=TRIGGER, template=TEMPLATE)
    assert out['state'] == 'DRAFT' and out['seq'] == 7


@pytest.mark.parametrize('days', [0, 181, -1])
def test_a_simulation_window_outside_one_to_180_is_refused_before_any_read(days):
    class NoRead:
        def execute(self, *a):
            raise AssertionError('the store was read')
    with pytest.raises(ValueError, match='days is 1..180'):
        A.simulate(NoRead(), 'aut_1', now=NOW, days=days)


@pytest.mark.parametrize('days', [True, 1.5, 2.0],
                         ids=['bool', 'fraction', 'whole-float'])
@pytest.mark.xfail(strict=True, reason="automations.py simulate: `1 <= days <= 180` accepts a "
                                       "bool or a float; only an int is a window of days")
def test_a_simulation_window_is_an_integer_of_days(days, monkeypatch):
    monkeypatch.setattr(A, 'get_automation', lambda conn, aid, runs=0: {
        'trigger': TRIGGER, 'workspace_id': 'wsp_1', 'project_id': None})

    class Empty:
        def execute(self, *a):
            return []
    with pytest.raises(ValueError):
        A.simulate(Empty(), 'aut_1', now=NOW, days=days)


def test_a_simulation_of_a_week_reads_the_events_of_the_type_and_matches_none(monkeypatch):
    monkeypatch.setattr(A, 'get_automation', lambda conn, aid, runs=0: {
        'trigger': TRIGGER, 'workspace_id': 'wsp_1', 'project_id': None})
    seen = {}

    class Empty:
        def execute(self, sql, params=()):
            seen['sql'], seen['params'] = sql, params
            return []
    out = A.simulate(Empty(), 'aut_1', now=NOW, days=7)
    assert out == {'automation_id': 'aut_1', 'days': 7, 'examined': 0, 'matched': []}
    assert seen['params'] == (A._ago(NOW, 7 * 86400), 'mission.created')
