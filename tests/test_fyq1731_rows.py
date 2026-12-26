"""fyq1731: small defects from the round-52 reviews, each proven before it was fixed."""
import subprocess
from types import SimpleNamespace

import pytest

from archeus.api import auth
from archeus.cli._api import endpoints
from archeus.core import recorded
from archeus.core.application import commands, world
from archeus.core.domain.values import Ref
from archeus.core.planning import worker as PW
from archeus.core.verification import evidence
from archeus.core.world import drift
from archeus.core.world import inspection
from test_fyq1678_worker_brief import _task
from test_fyq1704_tui_shape import MISSION, _app
from v1.conftest import archeus_home  # noqa: F401 (fixture)
from v1.integration.conftest import db  # noqa: F401 (fixture)
from v1.integration.test_execution import x  # noqa: F401 (fixture)
from v1.integration.test_fyq1601_cancel_step_up import (
    PIN, _cancel_card, _confirm, _messages, _mission, core, pair)  # noqa: F401 (fixture)
from v1.unit.test_gaps_core_planning_worker import rig  # noqa: F401 (fixture)


def _planner(**planning):
    return PW.Planner(None, actor='system', calls=None, planning=SimpleNamespace(**planning))


def test_one_missions_note_error_does_not_skip_the_others(monkeypatch):
    p, noted = _planner(note_wait='note_wait'), []

    def do(command, mission_id, detail):
        if mission_id == 'a':
            raise RuntimeError('this one')
        noted.append(mission_id)

    def unreadable(seq, kind):
        raise ValueError('unreadable')

    monkeypatch.setattr(p, '_retry_gated', unreadable)
    monkeypatch.setattr(p, '_waiting', lambda kind: ['a', 'b'])
    monkeypatch.setattr(p, '_do', do)
    e = SimpleNamespace(seq=3, type='user.updated', payload={}, subject=None)
    for _ in range(PW.MAX_ATTEMPTS - 1):
        with pytest.raises(PW.consumers.Hold):
            p._handle(e)
    assert p._handle(e).startswith('quarantined: ')
    assert noted == ['b']


def test_no_wait_note_on_a_mission_that_moved_on(rig):  # noqa: F811
    mid = rig.mission_row(state='CANCELLED', planning_blocked={'kind': 'call', 'detail': 'was'})
    rig._do(rig.worker.planning.note_wait, mission_id=mid, detail='now')
    assert rig.mission().planning_blocked['detail'] == 'was'


@pytest.mark.parametrize('second', ['skip: round 1 already recorded', 'plan:moved again'])
def test_a_round_that_recorded_nothing_does_not_read_as_a_plan(monkeypatch, second):
    p = _planner()
    answers = iter([('plan:moved', 'moved')]
                   + [(second, None if second.startswith('skip') else 'moved')] * 3)
    monkeypatch.setattr(p, '_plan', lambda *a: next(answers))
    monkeypatch.setattr(p, '_note_failed', lambda *a: None)
    assert p.plan('m', 1, 'why') == 'stale: moved'


def test_a_path_with_an_invisible_character_is_not_shown_as_another_file():
    note = evidence.judging_note([('tests/test_login\u200b.py', 'changed')])
    assert 'test_login\\u200b.py (changed)' in note


def test_a_note_of_only_spaces_is_no_note(monkeypatch):
    v = SimpleNamespace(subject=Ref('mission', 'm'), execution_id=None, criterion='c', id='v',
                        state='FAILED', checks=(), criteria=(), note='  \n ')
    monkeypatch.setattr(recorded.rows, 'where', lambda *a, **k: [SimpleNamespace(entity=v)])
    assert recorded.failures(None, 'p', Ref('mission', 'm'))[4] == ''


def test_a_wrong_pin_on_a_message_that_is_no_card_is_not_counted(core):  # noqa: F811
    token = pair(core)
    mid, card = _cancel_card(core, 'Idle one')
    own = next(m['id'] for m in _messages(core) if m['author'] != 'archeus')
    for _ in range(auth.StepUpFailures.LIMIT):
        r = _confirm(core, token, own, 'cancel', step_up='000000')
        assert (r.status, r.json().get('error')) == (400, 'invalid_request'), r.body
    r = _confirm(core, token, own, 'cancel', step_up=PIN)
    assert (r.status, r.json().get('error')) == (400, 'invalid_request'), r.body
    r = _confirm(core, token, card, 'cancel', step_up=PIN)
    assert r.status == 200, r.body
    assert _mission(core, mid)['state'] == 'CANCELLED'


def test_a_client_whose_scopes_were_not_read_is_not_told_it_lacks_one():
    app, _ = _app(**{endpoints.sync(): None})
    assert app.can('control') is None


def test_one_malformed_row_does_not_empty_the_command_bar():
    projects = endpoints.list_projects()
    app, _ = _app(**{endpoints.list_missions(): {'missions': [MISSION, 'junk']},
                     projects: {'projects': [{'id': 'prj_1', 'name': 'Kept'}, None]}})
    app.read(endpoints.list_missions())
    app.read(projects)
    labels = [h[0] for h in app.hits('')]
    assert 'Mission: Fix it' in labels and 'Project: Kept' in labels


def _pinned(spec, unread=False):
    payload = {'files': [], 'edges': [], 'truncated': False,
               'dependencies': [{'name': 'react', 'spec': spec, 'manifest': 'package.json'}],
               'manifests_unread': ['other/package.json'] if unread else []}
    c = {'id': 'c', 'version': 1, 'statement': 's', 'constraint': {
        'kind': 'framework_pinned', 'spec': {'package': 'react', 'version': '19'}}}
    return drift.evaluate(payload, [c])[0]['status']


@pytest.mark.parametrize('spec,status', [
    ('git+https://gitlab.com/user19/repo#2.0.0', 'violated'),
    ('git+https://gitlab.com/user19/repo', 'violated'),
    ('github:user19/repo', 'violated'),
    ('git+https://gitlab.com/user12/repo#v19.2.0', 'satisfied'),
    ('react @ git+https://gitlab.com/user12/repo@v19.2.0', 'satisfied'),
    ('https://registry.example/react/-/react-19.2.0.tgz', 'satisfied'),
    ('github:user12/repo#semver:^19.0.0', 'satisfied'),
    ('npm:react@19.1.0', 'satisfied'),
    ('git+https://gitlab.com/user/react19#main', 'violated'),
    ('git+https://gitlab.com/user/repo2#v19.2.0', 'satisfied'),
    ('https://files.example/react-19.2.0.tgz', 'satisfied'),
    ('npm:@types/react@19.1.0', 'satisfied'),
    ('react @ git+https://github.com/u/repo.git@v19.2.0#egg=react', 'satisfied'),
    ('react @ https://files.example/react-19.2.0.tar.gz#sha256=ab12cd34', 'satisfied'),
])
def test_a_url_is_pinned_by_its_ref_or_file_not_its_host_or_owner(spec, status):
    assert _pinned(spec) == status


def test_an_unread_manifest_may_hold_the_pin_a_read_one_lacks():
    assert _pinned('^18.0.0', unread=True) == 'unchecked'
    assert _pinned('^19.0.0', unread=True) == 'satisfied'


def test_one_start_reads_head_once(x, monkeypatch, tmp_path):  # noqa: F811
    asked = []
    monkeypatch.setattr(x.manager.node, 'git_head', lambda d: asked.append(d) or 'a' * 40)
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    pid = x.do(world.create_project, who=x.user, name='p',
               root_paths=[str(tmp_path)],
        walked=inspection.search([str(tmp_path)]))['project']['id']
    create = commands.create_mission
    monkeypatch.setattr(commands, 'create_mission',
                        lambda tx, **kw: create(tx, project_id=pid, **kw))
    mid = x.ready(_task())
    x.drive(mid, lambda: x.exe(mission_id=mid) and x.exe(mission_id=mid).process_seq)
    assert len(asked) == 1
