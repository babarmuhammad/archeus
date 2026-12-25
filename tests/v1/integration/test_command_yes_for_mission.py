"""A shell command Archeus cannot vet asks instead of stopping the agent, and a yes covers the
same exact command for the rest of its mission (owner decision Q466)."""
import os

import pytest

from archeus.core.application import authorization
from archeus.core.application import executions as X
from archeus.core.domain import entities, ids
from archeus.core.domain.actions import ACTION_CLASSES, Action
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.execution import canonical
from v1.integration.test_execution import DONE, TOOL, ended, x  # noqa: F401
from v1.integration.test_policy import task

ONCE = 'this exact command, for this mission'
UNVETTED = 'Archeus cannot vet this command, so it asks although the rules allow it'
CLASSES = ('write_repo', 'exec')
LONG = 'npm test ' + 'a' * 5000


def _allow_all(x):
    for cls in ACTION_CLASSES:
        x.rule('USER', cls, 'ALLOW')


@pytest.fixture(params=('standard', 'allow_all'))
def profile(x, request):
    if request.param == 'allow_all':
        _allow_all(x)
    return x


def _bash(command, **more):
    return TOOL('Bash', dict({'command': command}, **more))


def _asks(x, mid, count):
    """Drive until the mission's *count*-th action approval is pending; return it."""
    def got():
        a = [a for a in x.all(entities.Approval, mission_id=mid) if a.kind == 'action']
        e = x.exe(mission_id=mid)
        return (len(a) == count and a[-1].state == 'PENDING' and e is not None
                and x.state(e.id).state == 'AWAITING_APPROVAL' and a[-1])
    return x.drive(mid, got)


def _actions(x, mid):
    return [a for a in x.all(entities.Approval, mission_id=mid) if a.kind == 'action']


def _answers(x):
    return [ev['payload']['decision'] for ev in x.events('execution.hook')]


def _finished(x, mid, key='t1'):
    return lambda: x.task_of(mid, key).state in ('COMPLETED', 'DONE', 'FAILED')


def test_a_yes_covers_the_same_command_again_and_in_another_task(profile):
    x = profile
    x.scenarios['t1'] = [_bash('npm test'), _bash('npm test'), DONE]
    x.scenarios['t2'] = [_bash('npm test'), DONE]
    mid = x.ready(task('t1', *CLASSES), task('t2', *CLASSES, depends_on=['t1']))
    a = _asks(x, mid, 1)
    assert a.presented['reusable'] == ONCE and a.presented['scope'] == ONCE
    assert a.presented['why'] == [UNVETTED]
    assert a.presented['what'][0]['command'] == 'Bash: npm test'
    first = x.exe(mission_id=mid)
    assert not first.charged
    x.decide(a)
    second = x.drive(mid, lambda: x.all(entities.Execution,
                                        task_id=x.task_of(mid, 't2').id))[0]
    x.drive(mid, ended(x, second.id))
    assert x.state(first.id).state == x.state(second.id).state == 'ENDED_OK'
    assert len(x.all(entities.Execution, task_id=first.task_id)) == 1
    assert [a.state for a in _actions(x, mid)] == ['CONSUMED']
    assert _answers(x) == ['halt', 'allow', 'allow', 'allow']


@pytest.mark.parametrize('first,second', (
    ('npm test', 'npm tesT'), ('npm test', 'npm  test'), (LONG + 'x', LONG + 'y'),
), ids=('one-character', 'one-space', 'cut-to-the-same-start'))
def test_a_different_command_asks(profile, first, second):
    x = profile
    x.scenarios['t1'] = [_bash(first), _bash(second), DONE]
    mid = x.ready(task('t1', *CLASSES))
    a = _asks(x, mid, 1)
    x.decide(a)
    assert _asks(x, mid, 2).action_hash != a.action_hash


def test_another_mission_asks(profile):
    x = profile
    x.scenarios['t1'] = [_bash('npm test'), DONE]
    mid = x.ready(task('t1', *CLASSES))
    x.decide(_asks(x, mid, 1))
    x.drive(mid, ended(x, x.exe(mission_id=mid).id))
    other = x.ready(task('t1', *CLASSES), title='N')
    assert _asks(x, other, 1).presented['reusable'] == ONCE


def test_a_yes_lasts_over_another_attempt_and_a_replan(profile):
    x = profile
    x.scenarios['t1'] = [_bash('npm test'), {'exit': 1}]
    mid = x.ready(task('t1', *CLASSES, max_attempts=2))
    x.decide(_asks(x, mid, 1))
    x.drive(mid, lambda: x.task_of(mid).state == 'FAILED')
    again = _replan(x, mid, 'npm test')
    x.drive(mid, ended(x, again.id))
    assert x.state(again.id).state == 'ENDED_OK'
    assert len(x.all(entities.Execution, mission_id=mid)) == 3
    assert len(_actions(x, mid)) == 1
    assert _answers(x) == ['halt', 'allow', 'allow', 'allow']


@pytest.mark.parametrize('tool,tool_input', (
    ('Bash', {'command': 'npm install'}),
    ('Bash', {'command': 'npm run deploy'}),
    ('Bash', {'command': 'shred -u notes.txt'}),
    ('Bash', {'command': 'truncate -s 0 app.py'}),
    ('Bash', {'command': 'unlink notes.txt'}),
    ('Bash', {'command': 'dd if=a.img of=b.img'}),
    ('Bash', {'command': 'pkill -f worker'}),
    ('Bash', {'command': 'shutdown now'}),
    ('Bash', {'command': 'pip3.11 install thing'}),
    ('Bash', {'command': 'make release'}),
    ('Bash', {'command': 'gh pr create'}),
    ('Bash', {'command': 'docker run thing'}),
    ('Bash', {'command': 'git push origin main'}),
    ('Bash', {'command': 'git commit -m x'}),
    ('Bash', {'command': 'bash -c ls'}),
    ('Bash', {'command': 'npm test && npm test'}),
    ('Bash', {'command': 'npm test', 'dangerouslyDisableSandbox': True}),
    ('PowerShell', {'command': 'Remove-Item notes.txt'}),
    ('PowerShell', {'command': 'npm test'}),
    ('Bash', {'command': 'tar -xf a.tar -C /tmp'}),
    ('Bash', {'command': 'sed -i s/a/b/ ../x'}),
    ('Bash', {'command': 'nc host 80'}),
    ('Bash', {'command': 'npx somepkg'}),
    ('Monitor', {'command': 'npm test'}),
    ('Bash', {'command': 'npm run dep"lo"y'}),
    ('Bash', {'command': 'npm run dep\\loy'}),
    ('Bash', {'command': 'npm run dep*'}),
    ('Bash', {'command': 'node build.js "."./out'}),
), ids=lambda v: v if isinstance(v, str) else v['command'] + ('+' * (len(v) - 1)))
def test_these_ask_every_time(x, tool, tool_input):
    _allow_all(x)
    x.scenarios['t1'] = [TOOL(tool, tool_input), TOOL(tool, tool_input), DONE]
    mid = x.ready(task('t1', *CLASSES))
    a = _asks(x, mid, 1)
    assert a.presented['reusable'] == 'single-use'
    x.decide(a)
    assert _asks(x, mid, 2).presented['reusable'] == 'single-use'


@pytest.mark.parametrize('match', ({}, {'path_glob': 'secrets/**'}), ids=('exec', 'path'))
def test_a_command_a_rule_asks_about_asks_every_time(x, match):
    x.rule('USER', 'exec', 'ASK', match=match)
    x.scenarios['t1'] = [_bash('npm test'), _bash('npm test'), DONE]
    mid = x.ready_approved(task('t1', *CLASSES))
    a = _asks(x, mid, 1)
    assert a.presented['reusable'] == 'single-use'
    x.decide(a)
    _asks(x, mid, 2)


@pytest.mark.parametrize('kind', ('other mission', 'expired', 'other class'))
def test_a_path_rule_that_does_not_apply_here_does_not_stop_the_yes(x, kind):
    other = x.ready(task('t1', 'write_repo'), title='N')
    where = {'other mission': ('MISSION', 'exec', {'scope_ref': other}),
             'expired': ('USER', 'exec', {'expires_at': '2001-01-01T00:00:00.000Z'}),
             'other class': ('USER', 'web', {})}[kind]
    level, cls, more = where
    x.rule(level, cls, 'ASK', match={'path_glob': 'secrets/**'}, **more)
    x.scenarios['t1'] = [_bash('npm test'), _bash('npm test'), DONE]
    mid = x.ready_approved(task('t1', *CLASSES))
    x.decide(_asks(x, mid, 1))
    x.drive(mid, ended(x, x.exe(mission_id=mid).id))
    assert len(_actions(x, mid)) == 1


def _replan(x, mid, command):
    """The failed mission gets a new plan whose one task runs *command*; return its run."""
    x.drive(mid, lambda: x.m(mid).state == 'REPLANNING')
    old = x.task_of(mid).plan_id
    x.scenarios['t1'] = [_bash(command), DONE]
    x.propose(mid, task('t1', *CLASSES, title='again'))
    assert x.m(mid).state == 'APPROVED'
    x.do(x.missions.fire, mission_id=mid, trigger='dispatch', reason='go')
    x.do(x.work.ready_tasks, mission_id=mid)
    return x.drive(mid, lambda: [e for e in x.all(entities.Execution, mission_id=mid)
                                 if e.plan_id != old])[0]


def test_an_unvetted_deploy_the_rules_allow_still_needs_the_pin(x):
    """p9 §8.7: a deploy that asks needs the step-up, whether a rule or the cap made it ask."""
    _allow_all(x)
    x.scenarios['t1'] = [{'sleep': 30}]
    mid = x.ready_approved(task('t1', *CLASSES, 'deploy'))
    e = x.drive(mid, lambda: x.exe(mission_id=mid))
    x.drive(mid, lambda: x.state(e.id).state == 'RUNNING')
    ask = dict(policy=x.policy, execution_id=e.id, capped=True, action=Action(
        action_class='deploy', target='ship', argv=('ship',), environment='staging'))
    got = x.do(authorization.evaluate_action, **ask)
    a = x.all(entities.Approval, id=got['approval_id'])[0]
    assert (got['decision'], a.step_up, a.presented['why']) == ('ASK', True, [UNVETTED])
    assert not x.decide(a).get('replacement')
    assert x.do(authorization.evaluate_action, **ask)['decision'] == 'ALLOW'


def test_a_rejection_is_not_a_yes(profile):
    x = profile
    x.scenarios['t1'] = [_bash('npm test'), DONE]
    mid = x.ready(task('t1', *CLASSES))
    x.decide(_asks(x, mid, 1), 'reject')
    first = x.exe(mission_id=mid)
    x.drive(mid, ended(x, first.id))
    assert x.state(first.id).state == 'ENDED_REJECTED'
    again = _replan(x, mid, 'npm test')
    assert _asks(x, mid, 2).execution_id == again.id


@pytest.mark.parametrize('command', ('rm notes.txt', 'terraform destroy'))
def test_an_unvetted_destructive_command_is_still_denied(x, command):
    _allow_all(x)
    x.scenarios['t1'] = [_bash(command), DONE]
    mid = x.ready(task('t1', *CLASSES, max_attempts=1))
    x.drive(mid, lambda: x.task_of(mid).state == 'FAILED')
    assert _answers(x) == ['deny']
    assert not _actions(x, mid)


TOKEN = 'hook_' + 'x' * 43


@pytest.fixture
def remembered(profile):
    """A running execution of a mission whose `npm test` the user has approved; `serve` asks
    the hook about one more call."""
    x = profile
    x.scenarios['t1'] = [_bash('npm test'), {'sleep': 30}]
    mid = x.ready(task('t1', *CLASSES))
    x.decide(_asks(x, mid, 1))
    eid = x.exe(mission_id=mid).id
    x.drive(mid, lambda: _answers(x) == ['halt', 'allow'] and x.state(eid).state == 'RUNNING')

    def known_token(tx, actor):
        e = x.state(eid)
        tx.update(entities.Execution, eid, {'hook_token_hash': X.token_hash(TOKEN)}, actor=actor)
        X._event(tx, 'execution.hook', e, actor, {'seq': e.hook_seq, 'decision': 'test',
                                                  'reason': ''})
    x.do(known_token)

    def serve(command='npm test', *, disarmed=False, below=()):
        e = x.state(eid)
        cwd = '/'.join((e.workdir, *below))
        canon, _ = canonical.canonicalise_hook('Bash', {'command': command},
                                               {'workdir': e.workdir, 'cwd': cwd})
        return x.do(X.serve_hook, policy=x.policy, execution_id=eid, seq=e.hook_seq + 1,
                    request={'token': TOKEN, 'tool': 'Bash', 'input': {'command': command},
                             'cwd': cwd},
                    canon=canon, cwd_ok=True, branch_ok=True, disarmed=disarmed,
                    remember=X.remember_key(command, cwd, e.workdir))['decision']
    return x, mid, serve


def test_the_yes_is_there(remembered):
    x, mid, serve = remembered
    assert serve() == 'allow'


def test_the_emergency_stop_still_halts(remembered):
    x, mid, serve = remembered
    assert serve(disarmed=True) == 'halt'


def test_the_same_command_in_another_folder_asks(remembered):
    x, mid, serve = remembered
    assert serve(below=('sub',)) == 'halt'
    assert len(_actions(x, mid)) == 2


@pytest.mark.parametrize('command,name', (
    ('python build.py', 'build.py'), ('python -m tools.build', 'tools/build.py'),
    ('node --require=./hook.js build.js', 'hook.js'), ('make', 'Makefile'),
    ('make -frules.mk', 'rules.mk'), ('npm run setup', 'package.json'),
    ('FOO=1 python build.py', 'build.py')))
def test_a_changed_file_the_command_runs_asks_again(tmp_path, command, name):      # Q482
    (tmp_path / 'tools').mkdir()
    (tmp_path / name).write_text('one')
    key = X.remember_key(command, str(tmp_path), str(tmp_path))
    (tmp_path / 'notes.txt').write_text('not named')
    assert X.remember_key(command, str(tmp_path), str(tmp_path)) == key
    (tmp_path / name).write_text('two')
    assert X.remember_key(command, str(tmp_path), str(tmp_path)) != key


def test_a_build_file_above_the_folder_counts_up_to_the_workspace(tmp_path):
    sub = tmp_path / 'work' / 'sub'
    sub.mkdir(parents=True)
    key = X.remember_key('npm test', str(sub), str(tmp_path / 'work'))
    (tmp_path / 'package.json').write_text('outside')
    assert X.remember_key('npm test', str(sub), str(tmp_path / 'work')) == key
    (tmp_path / 'work' / 'package.json').write_text('inside')
    assert X.remember_key('npm test', str(sub), str(tmp_path / 'work')) != key


def test_a_file_too_large_to_check_is_never_remembered(tmp_path, monkeypatch):
    (tmp_path / 'build.py').write_text('12345')
    monkeypatch.setattr(X, 'REMEMBER_BYTES', 4)
    assert X.remember_key('python build.py', str(tmp_path), str(tmp_path)) is None


def _folder_link(at, target):
    if os.name == 'nt':
        import _winapi
        _winapi.CreateJunction(str(target), str(at))
    else:
        at.symlink_to(target, target_is_directory=True)


def test_a_file_reached_through_a_link_out_of_the_workspace_is_never_read(tmp_path):
    work, out = tmp_path / 'work', tmp_path / 'out'
    work.mkdir(), out.mkdir()
    (out / 'build.py').write_text('not the project\'s')
    (work / 'in').mkdir()
    (work / 'in' / 'build.py').write_text('one')
    _folder_link(work / 'tools', out)
    _folder_link(work / 'same', work / 'in')
    for command in ('python -m tools.build', 'make tools'):
        (out / 'Makefile').write_text('x')
        assert X.remember_key(command, str(work), str(work)) is None, command
    assert X.remember_key('python -m same.build', str(work), str(work))     # stays inside


def test_a_link_to_a_network_folder_is_not_followed(tmp_path, monkeypatch):
    """Windows would log on to that machine: the link is read, and nothing behind it touched."""
    def touched(path, *a, **kw):
        raise AssertionError('looked at %s' % path)
    monkeypatch.setattr(X.folders, '_leads_away', lambda path: X.folders.NETWORK)
    for name in ('isfile', 'isdir'):
        monkeypatch.setattr(X.os.path, name, touched)
    assert X.remember_key('python build.py', str(tmp_path), str(tmp_path)) is None


def test_the_files_are_read_before_the_writer_is_asked(remembered, monkeypatch):
    x, mid, serve = remembered
    monkeypatch.setattr(X, 'remember_key', lambda *a: pytest.fail('read inside the transaction'))
    canon, _ = canonical.canonicalise_hook('Bash', {'command': 'npm test'},
                                           {'workdir': '.', 'cwd': '.'})
    e = x.state(x.exe(mission_id=mid).id)
    x.do(X.serve_hook, policy=x.policy, execution_id=e.id, seq=e.hook_seq + 1,
         request={'token': TOKEN, 'tool': 'Bash', 'input': {'command': 'npm test'}},
         canon=canon, cwd_ok=True, branch_ok=True, disarmed=False)


def test_a_yes_ends_when_the_named_file_changes(remembered):
    x, mid, serve = remembered
    path = os.path.join(x.state(x.exe(mission_id=mid).id).workdir, 'package.json')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('{}')
    assert serve() == 'halt'
    assert len(_actions(x, mid)) == 2


def test_a_file_changed_before_the_first_run_asks_again(profile):
    x = profile
    x.scenarios['t1'] = [_bash('npm test'), DONE]
    mid = x.ready(task('t1', *CLASSES))
    a = _asks(x, mid, 1)
    with open(os.path.join(x.exe(mission_id=mid).workdir, 'package.json'), 'w',
              encoding='utf-8') as f:
        f.write('{}')
    x.decide(a)
    again = _asks(x, mid, 2)
    assert again.id != a.id
    assert _actions(x, mid)[0].state not in ('APPROVED', 'CONSUMED')
    x.decide(again)
    x.drive(mid, ended(x, x.exe(mission_id=mid).id))
    assert _actions(x, mid)[1].state == 'CONSUMED'


def test_a_rule_that_now_denies_beats_the_yes(remembered):
    x, mid, serve = remembered
    x.rule('MISSION', 'exec', 'DENY', scope_ref=mid, match={'command_glob': 'npm*'})
    assert serve() == 'deny'


def test_after_the_rules_change_it_asks_again(remembered):
    x, mid, serve = remembered
    x.rule('MISSION', 'web', 'DENY', scope_ref=mid)
    assert serve() == 'halt'
    assert len(_actions(x, mid)) == 2


@pytest.mark.parametrize('when', ('later', 'same millisecond'))
def test_a_later_no_to_the_same_command_ends_the_yes(remembered, when):
    """Two runs can wait for the same command at once: one yes, then one no."""
    x, mid, serve = remembered
    (yes,) = _actions(x, mid)

    def refuse(tx, actor):
        no = entities.Approval(**dict(yes.to_dict(), id=ids.new_id('approval'), subject=yes.subject,
                                      execution_id=None, state='REJECTED', decision='reject',
                                      decided_at='2999-01-01T00:00:00.000Z' if when == 'later'
                                      else yes.decided_at))
        tx.insert(no, actor=actor)
        tx.append(new_event('approval.requested', Ref('approval', no.id), actor, payload={}))
    x.do(refuse)
    assert serve() == 'halt'


@pytest.mark.parametrize('command', ('git -C push status', 'kubectl -n delete get pods',
                                     'terraform -chdir=destroy plan'))
def test_a_verb_that_is_only_an_options_value_never_runs_unasked(profile, command):
    """Q510: judged as the verb, so at worst asked or refused - even where every class is
    allowed."""
    x = profile
    x.scenarios['t1'] = [_bash(command), DONE]
    mid = x.ready(task('t1', *CLASSES))
    x.drive(mid, lambda: _answers(x))
    assert _answers(x)[0] in ('halt', 'deny')


@pytest.mark.parametrize('command', ('npm -q i', 'npm i'))
def test_always_ask_before_installs_asks_each_time_also_behind_an_option(x, command):
    x.rule('USER', 'install', 'ASK')
    x.scenarios['t1'] = [_bash(command), _bash(command), DONE]
    mid = x.ready(task('t1', *CLASSES))
    first = _asks(x, mid, 1)
    assert first.items[0]['action']['class'] == 'install'
    assert first.presented['reusable'] == 'single-use'
    x.decide(first)
    assert _asks(x, mid, 2).id != first.id
