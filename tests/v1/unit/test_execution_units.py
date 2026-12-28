"""P11, the pure half (p11-design-gate §11, §8.2, §10, §19, D16): the action
canonicaliser, the execution state table, the hook's protocol, redaction, and
the branch/host slot P9 left for the action stage."""

import contextlib
import errno
import io
import json
import os
import sqlite3
import stat
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from claude_sessions import config, proc

from archeus.core.application import executions as X
from archeus.core.application import queries
from archeus.core.domain import actions, entities, ids, states
from archeus.core.domain.actions import Action
from archeus.core.execution import canonical as C
from archeus.core.execution.manager import ExecutionManager, redact
from archeus.core.policy import rules
from archeus.harnesses import base, hook
from archeus.infra import paths
from archeus.node import local
from archeus.node.local import LocalNode

PRJ, MSN = ids.new_id('project'), ids.new_id('mission')

WD = os.path.abspath('workspace-root')
CTX = {'workdir': WD, 'branch': 'archeus/m/t', 'remotes': {'origin': 'github.com'}}


def one(tool, inp, ctx=CTX):
    got, unclassified = C.canonicalise(tool, inp, ctx)
    return [a.canonical_dict() for a in got], unclassified


# ── U-C canonicalisation: every row of §11 ──────────────────────────────────

@pytest.mark.parametrize('tool,inp,cls', [
    ('Read', {'file_path': 'src/a.py'}, 'read'),
    ('Glob', {'path': 'src'}, 'read'),
    ('Grep', {'path': '.'}, 'read'),
    ('Write', {'file_path': 'src/a.py'}, 'write_repo'),
    ('Edit', {'file_path': 'src/a.py'}, 'write_repo'),
    ('MultiEdit', {'file_path': 'src/a.py'}, 'write_repo'),
    ('NotebookEdit', {'notebook_path': 'n.ipynb'}, 'write_repo'),
    ('WebFetch', {'url': 'https://example.com/a'}, 'web'),
    ('WebSearch', {'query': 'x'}, 'web'),
])
def test_the_file_and_web_tools(tool, inp, cls):
    (a,), u = one(tool, inp)
    assert a['class'] == cls and u is False


@pytest.mark.parametrize('cmd,cls', [
    ('git status', 'read'), ('git log --oneline', 'read'), ('git diff', 'read'),
    ('git add -A', 'write_repo'), ('git checkout -b x', 'write_repo'),
    ('git commit -m "a; b"', 'git_commit'), ('git push origin main', 'git_push'),
    ('git reset --hard HEAD~1', 'destructive'), ('git clean -fd', 'destructive'),
    ('git branch -D old', 'destructive'), ('git fetch origin', 'web'),
    ('rm -rf build', 'destructive'), ('rm -r build', 'destructive'), ('rm a.txt', 'write_repo'),
    ('terraform destroy -auto-approve', 'destructive'), ('kubectl delete pod x', 'destructive'),
    ('terraform apply', 'deploy'), ('npm publish', 'deploy'), ('vercel --prod', 'deploy'),
    ('docker push img', 'deploy'), ('pip install requests', 'install'),
    ('npm install left-pad', 'install'), ('curl https://example.com', 'web'),
    ('curl -X POST https://api.example.com', 'external_comm'),
    ('curl -d x=1 https://api.example.com', 'external_comm'),
    ('ssh user@host.example ls', 'external_comm'), ('ls -la', 'read'), ('cat a.txt', 'read'),
    ('find . -name x', 'read'), ('find . -delete', 'destructive'), ('mv a b', 'write_repo'),
    ('pytest -q', 'exec'), ('make build', 'exec'), ('python tool.py', 'exec'),
])
def test_the_bash_table(cmd, cls):
    got, u = one('Bash', {'command': cmd})
    assert got[0]['class'] == cls and u is False, got
    assert got[0]['argv'][0] in cmd


@pytest.mark.parametrize('cmd', [
    'git status | cat', 'ls; rm -rf /', 'a && b', 'a || b', 'echo x > f', 'cat < f',
    'echo $(whoami)', 'echo `whoami`', 'echo "$(rm -rf /)"', 'cp a $HOME/x', 'eval x',
    'bash -c "rm -rf /"', 'sh -c ls', 'python -c "import os"', 'node -e 1', 'sudo rm x',
    'base64 -d payload', 'echo "unterminated', 'X=1 make', 'env A=1 ls', 'xargs rm', '',
    'source ./x.sh', 'nohup evil &',
])
def test_operators_payloads_and_ambiguity_are_unclassified(cmd):
    got, u = one('Bash', {'command': cmd})
    assert u is True and [a['class'] for a in got] == ['exec'], (cmd, got)


def test_an_unknown_tool_is_unclassified():
    got, u = one('SomeNewTool', {'x': 1})
    assert u is True and got[0]['class'] == 'exec'


def _long(n):
    """*n* characters of 200-character components."""
    s = ('a' * 200 + '/') * (n // 201)
    return s + 'b' * (n - len(s))


#: 60 astral characters a component: 120 UTF-16 units and 240 UTF-8 bytes, so no
#: component is too long anywhere, yet the whole is past 32767 units while its
#: code points are about half that (T-122 r1, finding 1)
ASTRAL = '/'.join(['\U0001F600' * 60] * 271)
TOLERANT = lambda p, *a, **k: p  # noqa: E731 - CPython >= 3.12 on Windows, gh-106242


@pytest.mark.parametrize('tolerant', [False, True], ids=['realpath', 'tolerant-realpath'])
@pytest.mark.parametrize('tool,inp', [
    ('Read', {'file_path': 'a\x00b'}), ('Bash', {'command': 'cat a\x00b'}),
    ('Write', {'file_path': 'x' * 70000}), ('Read', {'file_path': '~/a\x00b'}),
    ('Read', {'file_path': _long(32767 - len(WD))}),     # fits alone, not once joined
    ('Write', {'file_path': 'a' * 256}), ('Bash', {'command': 'cat ' + 'a' * 256}),
    ('Read', {'file_path': ASTRAL})])
def test_a_path_the_os_cannot_resolve_is_unclassified_not_an_error(monkeypatch, tool, inp,
                                                                   tolerant):
    """Found by tools/fuzz_p20.py (P20 D12): a NUL, an over-long path or an
    over-long component is a parse failure, so one unclassified exec. Older
    realpath raised on these; the CPython on CI (3.12.10, Windows) returns them
    as they are (gh-106242), which the tolerant case stands in for on any
    interpreter (T-122)."""
    if tolerant:
        monkeypatch.setattr(os.path, 'realpath', TOLERANT)
    got, u = one(tool, inp)
    assert u is True and [a['class'] for a in got] == ['exec']


def test_the_open_limits_are_inclusive_and_the_joined_path_is_what_counts(monkeypatch):
    monkeypatch.setattr(os.path, 'realpath', TOLERANT)
    assert C.openable('a' * 255) == 'a' * 255
    assert C.openable(_long(32767)) == _long(32767)
    for bad in ('a' * 256, _long(32768), 'a\x00', ASTRAL):
        with pytest.raises(ValueError):
            C.openable(bad)
    (a,), u = one('Read', {'file_path': _long(32766 - len(WD))})   # joined: exactly 32767
    assert (a['class'], u) == ('read', False)


@pytest.mark.parametrize('tolerant', [False, True], ids=['realpath', 'tolerant-realpath'])
def test_a_cwd_no_os_can_open_is_never_inside_the_workspace(monkeypatch, tolerant):
    """T-122 r1, finding 2: under a tolerant realpath a workspace-prefixed cwd
    holding a NUL or an over-long component passed commonpath."""
    from archeus.core.execution import manager as M
    if tolerant:
        monkeypatch.setattr(os.path, 'realpath', TOLERANT)
    assert M._inside(os.path.join(WD, 'sub'), WD)
    for bad in ('x\x00y', 'a' * 256, _long(32767)):
        assert not M._inside(os.path.join(WD, bad), WD), bad[:20]
    assert not M._inside(os.path.join(WD, 'sub'), WD + '\x00')


@pytest.mark.parametrize('tool,inp', [
    ('Write', {}), ('Write', None), ('Write', {'file_path': ['/etc/passwd']}),
    ('Edit', {'file_path': 5}), ('Read', {'file_path': ''}), ('LS', {}),
    ('NotebookEdit', {'notebook_path': {'a': 1}}), ('Glob', {'path': 7}),
    ('WebFetch', {'url': ['http://evil']}), ('WebFetch', {}), ('WebFetch', {'url': 'http://[::1'}),
    ('Bash', {'command': ['ls']}), ('Bash', 42)])
def test_an_input_missing_what_its_tool_needs_is_unclassified(tool, inp):
    """T-094 review, finding 2 (P20 D12): a path tool with its path missing,
    empty or not a string came out write_repo on '.', and a fetch with a
    non-string URL as web with no host - both less strict than the one
    unclassified exec that P9 never allows on its own."""
    got, u = one(tool, inp)
    assert u is True and [a['class'] for a in got] == ['exec'], (tool, inp, got)


def test_glob_and_grep_without_a_path_search_the_workspace():
    for tool in ('Glob', 'Grep'):
        (a,), u = one(tool, {'pattern': '*.py'})
        assert (a['class'], a['paths'], u) == ('read', ['.'], False)


def test_a_path_tool_reads_its_own_field_not_another_tools():
    """T-094 re-review, non-blocking 3: the first path field present won,
    whatever the tool, so LS listing /etc was judged on a stray file_path."""
    (a,), u = one('NotebookEdit', {'file_path': 'src/a.py', 'notebook_path': 'n.ipynb'})
    assert (a['paths'], u) == (['n.ipynb'], False)
    (a,), u = one('LS', {'file_path': 'src', 'path': '/etc'})
    assert a['paths'] != ['src'] and u is False
    got, u = one('LS', {'file_path': 'src'})
    assert u is True and [x['class'] for x in got] == ['exec']


def test_paths_inside_are_workspace_relative_and_outside_stay_absolute():
    assert one('Write', {'file_path': 'src/a.py'})[0][0]['paths'] == ['src/a.py']
    for escape in ('../x', os.path.abspath(os.sep + 'etc'), '~/x', 'src/../../x'):
        p = one('Write', {'file_path': escape})[0][0]['paths'][0]
        assert not rules.inside(p, '@workspace/**'), (escape, p)
    assert rules.inside(one('Write', {'file_path': 'src/a.py'})[0][0]['paths'][0],
                        '@workspace/**')


def test_git_names_its_branch_and_host_and_a_forced_push_is_also_destructive():
    (push,), _ = one('Bash', {'command': 'git push origin feature'})
    assert (push['branch'], push['host']) == ('feature', 'github.com')
    (commit,), _ = one('Bash', {'command': 'git commit -m x'})
    assert commit['branch'] == 'archeus/m/t'
    got, _ = one('Bash', {'command': 'git push --force origin main'})
    assert [a['class'] for a in got] == ['git_push', 'destructive']
    got, _ = one('Bash', {'command': 'git push origin :main'})
    assert [a['class'] for a in got] == ['git_push', 'destructive']


def test_an_environment_is_named_only_where_the_command_names_it():
    assert one('Bash', {'command': 'vercel --prod'})[0][0]['environment'] == 'prod'
    assert 'environment' not in one('Bash', {'command': 'terraform destroy'})[0][0]


def test_quoted_operators_are_text():
    got, u = one('Bash', {'command': "git commit -m 'a | b; c > d'"})
    assert u is False and got[0]['class'] == 'git_commit'


def test_the_canonicaliser_reads_nothing_but_its_arguments():
    before = json.dumps(CTX, sort_keys=True)
    one('Bash', {'command': 'git push origin main'})
    assert json.dumps(CTX, sort_keys=True) == before


# ── D16: branch and host in the action, its hash, and P9's matching ─────────

def _bind():
    return actions.binding(mission_id=ids.new_id('mission'), plan_id=ids.new_id('plan'),
                           plan_version=1, plan_digest='d' * 64, task_id=ids.new_id('task'),
                           task_key='t', execution_id=ids.new_id('execution'))


def test_branch_and_host_are_part_of_what_an_approval_covers():
    b = _bind()
    base = Action(action_class='git_push', target='origin', branch='main', host='github.com')
    h = actions.action_hash('action', b, [actions.item('t', base)])
    for other in (Action(action_class='git_push', target='origin', branch='dev',
                         host='github.com'),
                  Action(action_class='git_push', target='origin', branch='main',
                         host='evil.example')):
        assert actions.action_hash('action', b, [actions.item('t', other)]) != h


def test_p9_matches_branch_and_host_rules_at_the_action_stage():
    allow = rules.rule(id='r', scope_level='USER', action_class='git_push', decision='ALLOW',
                       match={'branch_glob': 'archeus/*', 'host_glob': 'github.com'})
    # the task branch P11 names is one segment under archeus/ (§17), which is what
    # the profiles' `archeus/*` boundary reaches
    ok = Action(action_class='git_push', target='o', branch='archeus/msn_x.t1',
                host='github.com')
    assert rules.matches(allow, ok)
    assert not rules.matches(allow, Action(action_class='git_push', target='o',
                                           branch='main', host='github.com'))
    # an action that names no branch never meets a permissive branch rule (P9 D3)
    assert not rules.matches(allow, Action(action_class='git_push', target='o'))
    box = rules.check_boundary({'branches': ['archeus/*']}, ok, 'action')
    assert box['checked'] == ['branches'] and not box['outside']


# ── §8.2: the execution machine is P1's plus exactly six edges ──────────────

P1_EXECUTION = {
    ('INTENT', 'STARTING', 'spawn'), ('INTENT', 'ABANDONED', 'spawn_failed'),
    ('INTENT', 'LOST', 'spawn_unconfirmed'), ('STARTING', 'RUNNING', 'first_output'),
    ('STARTING', 'LOST', 'start_timeout'), ('RUNNING', 'AWAITING_APPROVAL', 'hook_asked'),
    ('AWAITING_APPROVAL', 'STARTING', 'resume_approved'),
    ('AWAITING_APPROVAL', 'ENDED_REJECTED', 'rejected'),
    ('RUNNING', 'PAUSING', 'pause_requested'), ('PAUSING', 'PAUSED', 'halted_at_boundary'),
    ('PAUSING', 'STOPPING', 'pause_timeout'), ('PAUSED', 'STARTING', 'resume'),
    ('RUNNING', 'HANDING_OFF', 'pressure_or_account_change'),
    ('HANDING_OFF', 'ENDED_HANDOFF', 'checkpoint_written'), ('RUNNING', 'STOPPING', 'stop'),
    ('STOPPING', 'ENDED_KILLED', 'process_gone'), ('RUNNING', 'ENDED_OK', 'exited_success'),
    ('RUNNING', 'ENDED_ERROR', 'exited_error'), ('RUNNING', 'LOST', 'heartbeat_missing'),
    ('LOST', 'RUNNING', 'adopted'), ('LOST', 'ENDED_KILLED', 'reconciled_kill')}
D8 = {('STARTING', 'STOPPING', 'stop'), ('PAUSING', 'STOPPING', 'stop'),
      ('PAUSING', 'ENDED_OK', 'exited_success'), ('PAUSING', 'ENDED_ERROR', 'exited_error'),
      ('PAUSED', 'ENDED_KILLED', 'discarded'), ('AWAITING_APPROVAL', 'ENDED_KILLED', 'discarded')}


#: P12's hand-off edges (p12-design-gate D20): the user's request, work that
#: finished before the boundary, a stop while handing off
P12_HANDOFF = {('RUNNING', 'HANDING_OFF', 'user_handoff'),
               ('HANDING_OFF', 'ENDED_OK', 'exited_success'),
               ('HANDING_OFF', 'ENDED_ERROR', 'exited_error'),
               ('HANDING_OFF', 'STOPPING', 'stop')}


def test_the_execution_machine_is_p1s_plus_exactly_the_six_p11_edges():
    got = {(a, b, t) for a, b, t, _g in states.edges('execution') if t is not None}
    assert got == P1_EXECUTION | D8 | P12_HANDOFF
    assert set(states.states('execution')) == {s for e in P1_EXECUTION for s in e[:2]}


def test_the_task_and_mission_machines_did_not_change():
    task = {(a, b, t) for a, b, t, _g in states.edges('task') if t is not None}
    assert ('RUNNING', 'PAUSED', 'pause') in task             # kept, unused in V1 (D7)
    assert len(task) == 21


# ── §19 redaction, §12.4 breaker constants, D9 ──────────────────────────────

@pytest.mark.parametrize('secret', ['hook_' + 'a' * 30, 'dev_' + 'b' * 20, 'sk-ant-' + 'c' * 30,
                                    'ghp_' + 'd' * 30, 'github_pat_' + 'e' * 30,
                                    'AKIA' + 'F' * 16, 'Bearer ' + 'g' * 30])
def test_a_secret_never_reaches_an_event(secret):
    out = redact('before %s after' % secret)
    assert secret not in out and '[redacted]' in out


def test_the_breaker_and_the_uncharged_ends_are_the_gates():
    assert (X.STORM, X.STORM_WINDOW_S, X.PERSIST, X.BEAT_S, X.COOLDOWN_S) == (5, 600, 2, 60, 300)
    assert set(X.UNCHARGED) == {'user', 'estop', 'ceiling', 'limit',
                                'pause_timeout', 'cancel', 'binding', 'disarmed',
                                # P12: a hand-off spends no attempt (p12-design-gate D20)
                                'pressure', 'handoff_user',
                                # T-078: Git refuses the path's length on every attempt
                                'path_too_long',
                                # T-106 (O7): a harness that started no process
                                'spawn',
                                # FYQ-418: the ceiling has no policy; not the task's
                                'policy_missing',
                                # ADR-0055 clause 6: a kept session that would not resume
                                'resume_failed',
                                # ADR-0055 clause 2: the chosen session cannot be handed over
                                'no_handover'}
    # P11 §28 note 11: a workspace that cannot be made is the task's own end; an execution
    # that went silent past its window is charged too (p11 §15.4, fyq1485); so is an execution
    # halted because its stream cannot be read (fyq1532)
    assert set(entities.STOP_REASONS) - set(X.UNCHARGED) == {'workspace', 'output_idle',
                                                             'stream_unreadable'}
    # T-078: a refusal every attempt would repeat blocks its mission, uncharged
    assert X.BLOCKING == ('path_too_long', 'no_handover') and set(X.BLOCKING) <= set(X.UNCHARGED)


# ── O7's spawn breaker and start wait (T-106; the owner's T-110 answers) ────

def test_O7_the_numbers_are_the_owners():
    assert (X.SPAWN_TRIP, X.SPAWN_WINDOW_S, X.SPAWN_COOLDOWN_S) == (3, 600, 300)
    assert [X.spawn_wait_s(n) for n in range(1, 8)] == [15, 30, 60, 120, 240, 300, 300]


def test_O7_three_failed_starts_within_ten_minutes_trip_it_and_not_fewer_or_slower():
    B = X.breaker_state
    assert B([], False, 0) is None and B([0, 10], False, 20) is None
    assert B([0, 10, 20], False, 30) == {'state': 'open', 'until': 320}
    assert B([0, 300, 600], False, 601)['state'] == 'open'      # the window is inclusive
    assert B([0, 300, 601], False, 602) is None                  # one past it: no trip
    assert B([0, 400, 800, 1200], False, 1201) is None           # no three within 10 min
    assert B([0, 400, 700, 900], False, 901)['state'] == 'open'  # the last three are


def test_O7_half_open_after_the_cooldown_lets_one_trial_and_its_failure_reopens():
    B = X.breaker_state
    assert B([0, 10, 20], False, 319)['state'] == 'open'
    assert B([0, 10, 20], False, 320) == {'state': 'half_open', 'until': None}
    # the trial is dispatched and not started yet: every other task still waits
    assert B([0, 10, 20], True, 400) == {'state': 'open', 'until': 415}
    # the trial failed: open again for the cooldown after it
    assert B([0, 10, 20, 400], False, 401) == {'state': 'open', 'until': 700}


def test_O7_failure_times_count_in_time_order_not_row_order():
    """An INTENT that waited (its mission paused) can fail after a later one."""
    B = X.breaker_state
    assert B([0, 700, 10], False, 701) is None                  # 0, 10, 700: no three in 10 min
    assert B([0, 10, 400, 20], False, 401) == {'state': 'open', 'until': 700}


def _x(state='ABANDONED', stop_reason=None, started_at=None):
    return SimpleNamespace(state=state, stop_reason=stop_reason, started_at=started_at)


def test_O7_a_start_ends_the_streak_other_ends_do_not_count_and_a_later_intent_is_the_trial():
    S = lambda *oldest_first: X.spawn_streak(reversed(oldest_first))  # noqa: E731
    f1, f2, f3 = (_x(stop_reason='spawn') for _ in range(3))
    ok, other = _x('ENDED_OK', started_at='2026-10-21T10:00:00Z'), _x(stop_reason='binding')
    assert S(f1, ok, f2, other, f3) == ([f3, f2], False)
    assert S(f1, f2, f3, _x('INTENT')) == ([f3, f2, f1], True)
    assert S(f1, f2, f3, ok, _x('INTENT')) == ([], True)
    assert S(ok) == ([], False)
    # an INTENT dispatched before the latest failure is not the trial
    assert S(f1, f2, _x('INTENT'), f3) == ([f3, f2, f1], False)


def test_O7_the_streak_reads_back_only_as_far_as_the_last_start():
    read = []

    def newest_first():
        for x in (_x(stop_reason='spawn'), _x('ENDED_OK', started_at='t'), _x(stop_reason='spawn')):
            read.append(x)
            yield x
    assert len(X.spawn_streak(newest_first())[0]) == 1 and len(read) == 2


# Correction r2 (review of 6a6faab): the streak's order is the recorded time, not
# the rowid, read from an in-memory table of executions in insert (rowid) order.

_NOW = X._epoch('2026-10-21T12:00:00Z')      # after every recorded time in these tables


def _streak_db(*rows_):
    c = sqlite3.connect(':memory:')
    c.row_factory = sqlite3.Row
    c.execute('CREATE TABLE executions (id TEXT PRIMARY KEY, state TEXT, created_at TEXT,'
              ' body TEXT, mission_id TEXT)')
    c.execute('CREATE TABLE missions (id TEXT PRIMARY KEY, state TEXT)')
    c.execute("INSERT INTO missions VALUES ('m', 'EXECUTING')")
    for i, (state, created, body) in enumerate(rows_):
        c.execute('INSERT INTO executions VALUES (?,?,?,?,?)', (
            'x%d' % i, state, created, json.dumps(dict(
                {'harness_id': 'fake', 'mission_id': 'm', 'stop_reason': None,
                 'started_at': None, 'ended_at': None, 'summary': ''}, **body)), 'm'))
    return c


@pytest.fixture
def plain_rows(monkeypatch):
    """rows.decode / rows.get without a schema: the record's state and body only."""
    monkeypatch.setattr(X.rows, 'decode', lambda cls, rec: SimpleNamespace(
        entity=SimpleNamespace(**dict(json.loads(rec['body']), state=rec['state']))))
    monkeypatch.setattr(X.rows, 'get', lambda conn, cls, id_: SimpleNamespace(
        entity=SimpleNamespace(state='EXECUTING')))


def _fail(at):
    return dict(stop_reason='spawn', ended_at=at, summary='no process')


def test_O7_the_streak_is_cut_by_recorded_time_not_by_creation_order(plain_rows):
    """S was created first but started last of the three failures' predecessors:
    only the failure after its start counts, so three failures (created before S
    started, each ended within ten minutes) never trip the breaker."""
    c = _streak_db(
        ('ENDED_OK', '2026-10-21T10:00:00Z', dict(started_at='2026-10-21T10:03:00Z')),
        ('ABANDONED', '2026-10-21T10:01:00Z', _fail('2026-10-21T10:01:00Z')),
        ('ABANDONED', '2026-10-21T10:02:00Z', _fail('2026-10-21T10:02:00Z')),
        ('ABANDONED', '2026-10-21T10:04:00Z', _fail('2026-10-21T10:04:00Z')))
    fails, trial = X.spawn_streak(X._newest(c, 'fake', _NOW))
    assert [x.ended_at for x in fails] == ['2026-10-21T10:04:00Z'] and not trial
    assert X.spawn_breaker(c, 'fake', X._epoch('2026-10-21T10:05:00Z')) is None


def test_O7_a_backward_clock_step_is_ordered_by_the_recorded_times(plain_rows):
    """A failure recorded after a start but with an earlier time (the clock stepped
    back between them) is older than that start: it does not count."""
    c = _streak_db(
        ('ENDED_OK', '2026-10-21T10:01:00Z', dict(started_at='2026-10-21T10:01:00Z')),
        ('ABANDONED', '2026-10-21T10:00:30Z', _fail('2026-10-21T10:00:30Z')),
        ('ABANDONED', '2026-10-21T10:00:40Z', _fail('2026-10-21T10:00:40Z')),
        ('ABANDONED', '2026-10-21T10:00:50Z', _fail('2026-10-21T10:00:50Z')))
    assert X.spawn_streak(X._newest(c, 'fake', _NOW)) == ([], False)


def test_O7_the_streak_compares_mixed_timestamp_precision(plain_rows):
    """created_at has milliseconds; started_at and ended_at do not. The trial
    INTENT created half a second after the start is the trial, not older than it."""
    c = _streak_db(
        ('ENDED_OK', '2026-10-21T10:00:00Z', dict(started_at='2026-10-21T10:00:00Z')),
        ('INTENT', '2026-10-21T10:00:00.500Z', {}))
    assert X.spawn_streak(X._newest(c, 'fake', _NOW)) == ([], True)


def test_O7_the_streak_reads_at_most_the_600_newest_harness_rows_once(plain_rows):
    """Owner sign-off, T-106 r8: "Accept read-all, cap 600". The streak reads the
    harness's 600 newest rows, each once (a counting cursor, so SQL rows count too), and
    orders them in Python (json_extract is banned, test_db_schema). Of these 601 rows
    the oldest is not read; the 300 newest failures still trip the streak."""
    c = _streak_db(*[('ABANDONED', '2026-10-21T09:00:00Z', _fail('2026-10-21T09:00:00Z'))
                     for _ in range(300)],
                   ('ENDED_OK', '2026-10-21T11:00:00Z', dict(started_at='2026-10-21T11:00:00Z')),
                   *[('ABANDONED', '2026-10-21T11:30:00Z', _fail('2026-10-21T11:30:00Z'))
                     for _ in range(300)])
    pulled = []

    class Counting:
        def execute(self, sql, args=()):
            for r in c.execute(sql, args):
                pulled.append(r)
                yield r

    fails, _trial = X.spawn_streak(X._newest(Counting(), 'fake', _NOW))
    assert len(fails) == 300 and len(pulled) == 600


def test_O7_the_cap_is_by_creation_order(plain_rows):
    """Owner sign-off, T-106 r8: the cap is by creation. A failure created first but
    ended last (10:30) is the newest by decided time, yet 600 rows created after it, each
    ended at 09:00, push it out of the 600 read. The streak counts the 600 it can see; a
    decided-time cap would count the 10:30 one too (601)."""
    c = _streak_db(
        ('ABANDONED', '2026-10-21T10:30:00Z', _fail('2026-10-21T10:30:00Z')),
        *[('ABANDONED', '2026-10-21T09:00:00Z', _fail('2026-10-21T09:00:00Z'))
          for _ in range(600)])
    fails, _trial = X.spawn_streak(X._newest(c, 'fake', _NOW))
    assert len(fails) == 600
    assert '2026-10-21T10:30:00Z' not in [x.ended_at for x in fails]


def test_O7_rows_that_cannot_count_take_no_slot_of_the_cap(plain_rows):
    """T-106 r11 (review of 65dd37c, Should 1): 600 newer rows that end without a start
    and are not a failed start (a binding refusal loop) do not push the three failures
    out of the 600 read; the breaker stays open."""
    c = _streak_db(
        *[('ABANDONED', at, _fail(at))
          for at in ('2026-10-21T10:00:00Z', '2026-10-21T10:01:00Z', '2026-10-21T10:02:00Z')],
        *[('ABANDONED', '2026-10-21T10:03:00Z',
           dict(stop_reason='binding', ended_at='2026-10-21T10:03:00Z')) for _ in range(600)])
    b = X.spawn_breaker(c, 'fake', X._epoch('2026-10-21T10:05:00Z'))
    assert b and b['state'] == 'open'


def test_O7_a_row_of_another_harness_that_names_this_id_takes_no_slot(plain_rows):
    """The pre-filter matches the body's own key ("harness_id": "pi"), not the bare
    text: 600 newer rows of harness 'api' whose summary says 'pipeline' do not push
    the three failures of 'pi' out of the 600 read."""
    c = _streak_db(
        *[('ABANDONED', '2026-10-21T09:00:00Z', dict(_fail('2026-10-21T09:00:00Z'), harness_id='pi'))
          for _ in range(3)],
        *[('ABANDONED', '2026-10-21T10:00:00Z',
           dict(_fail('2026-10-21T10:00:00Z'), harness_id='api', summary='pipeline'))
          for _ in range(600)])
    fails, _trial = X.spawn_streak(X._newest(c, 'pi', _NOW))
    assert len(fails) == 3


@pytest.mark.parametrize('harness', ['fake', 'h"1', 'h\\1', 'hé'])
def test_O7_a_harness_id_the_body_escapes_still_finds_its_rows(plain_rows, harness):
    """The body is JSON: a quote, a backslash or a non-ASCII letter is escaped in it,
    and the pre-filter is written in the same encoding, so the rows are still read."""
    c = _streak_db(*[('ABANDONED', at, dict(_fail(at), harness_id=harness))
                     for at in ('2026-10-21T10:00:00Z', '2026-10-21T10:01:00Z',
                                '2026-10-21T10:02:00Z')])
    fails, _trial = X.spawn_streak(X._newest(c, harness, _NOW))
    assert len(fails) == 3


def test_O7_a_spawn_end_recorded_ahead_of_the_clock_is_not_counted(plain_rows):
    """A backward clock step: three failures recorded an hour ahead of the clock
    count for nothing, so no breaker opens from them at any call time. Once real
    time passes them they are history like any other (the window from them is
    one cooldown after their own time, never more than one cooldown from now)."""
    now = X._epoch('2026-10-21T10:00:00Z')
    c = _streak_db(*[('ABANDONED', X._iso(now + 3600 + i), _fail(X._iso(now + 3600 + i)))
                     for i in range(3)])
    for t in range(0, 3600, 100):
        assert X.spawn_breaker(c, 'fake', now + t) is None
    for t in range(3600, 3600 + 900, 100):
        b = X.spawn_breaker(c, 'fake', now + t)
        assert b is None or b['until'] is None or b['until'] <= now + t + X.SPAWN_COOLDOWN_S


def test_O7_the_open_window_is_one_cooldown_from_the_latest_counted_failure(plain_rows):
    """Three real failures 20-100 s ago open the breaker until the latest plus one
    cooldown, and a failure recorded ahead of the clock changes nothing."""
    now = X._epoch('2026-10-21T10:00:00Z')
    real = [('ABANDONED', X._iso(now - 100 + 40 * i), _fail(X._iso(now - 100 + 40 * i)))
            for i in range(3)]
    ahead = ('ABANDONED', X._iso(now + 3600), _fail(X._iso(now + 3600)))
    for rows_ in (real, real + [ahead]):
        c = _streak_db(*rows_)
        b = X.spawn_breaker(c, 'fake', now + 279)
        assert (b['state'], b['until']) == ('open', now + 280)
        assert X.spawn_breaker(c, 'fake', now + 281)['state'] == 'half_open'


def test_O7_a_task_wait_ignores_a_spawn_end_recorded_ahead_of_the_clock(monkeypatch):
    now = X._epoch('2026-10-21T10:00:00Z')
    monkeypatch.setattr(X.rows, 'listed', lambda conn, cls, **eq: [SimpleNamespace(
        entity=SimpleNamespace(stop_reason='spawn', started_at=None,
                               ended_at=X._iso(now + 3600)), created_at=X._iso(now))])
    assert X.spawn_wait(None, 't1', now) is None


# ── §10 the hook's protocol, without a process ──────────────────────────────

def test_the_hook_speaks_claude_codes_vocabulary():
    assert hook.decision('allow') == {'hookSpecificOutput': {
        'hookEventName': 'PreToolUse', 'permissionDecision': 'allow'}}
    # a halt denies the call it answers as well: `continue: false` alone lets
    # Claude Code run it first (P20 PV-19, O4)
    assert hook.decision('halt', 'stop') == {'continue': False, 'stopReason': 'stop',
                                             'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': 'stop'}}
    # P20 (ADR-0049 §3): a deny is exit code 2 with the reason on stderr, never JSON
    assert hook.answer('deny', 'no') == ('', 'no', 2)
    with pytest.raises(ValueError):
        hook.decision('deny', 'no')


def test_the_hook_asks_through_the_mailbox_and_honours_the_answer(tmp_path):
    eid = ids.new_id('execution')
    env = {'ARCHEUS_HOME': str(tmp_path), 'ARCHEUS_EXECUTION_ID': eid,
           'ARCHEUS_HOOK_TOKEN': 'hook_t'}
    d = os.path.join(str(tmp_path), 'run', 'exec', eid)
    box, answers = os.path.join(d, 'req'), os.path.join(d, 'res')
    os.makedirs(answers)

    def core():
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if os.path.exists(os.path.join(box, '1.req.json')):
                req = json.load(open(os.path.join(box, '1.req.json')))
                assert (req['token'], req['tool'], req['seq']) == ('hook_t', 'Read', 1)
                with open(os.path.join(answers, '1.res.json'), 'w') as f:
                    json.dump({'decision': 'deny', 'reason': 'not today', 'nonce': req['nonce'],
                               'digest': hook.request_digest(req)}, f)
                return
            time.sleep(0.02)
    t = threading.Thread(target=core)
    t.start()
    assert hook.run({'tool_name': 'Read', 'tool_input': {'file_path': 'a'}}, env) == (
        'deny', 'not today')
    t.join()


def test_a_flag_or_the_sentinel_halts_before_asking(tmp_path):
    eid = ids.new_id('execution')
    env = {'ARCHEUS_HOME': str(tmp_path), 'ARCHEUS_EXECUTION_ID': eid,
           'ARCHEUS_HOOK_TOKEN': 'hook_t'}
    d = os.path.join(str(tmp_path), 'run', 'exec', eid)
    os.makedirs(os.path.join(d, 'ctl'))
    open(os.path.join(d, 'ctl', 'PAUSE'), 'w').close()
    assert hook.run({'tool_name': 'Read'}, env)[0] == 'halt'
    assert os.listdir(os.path.join(d, 'req')) == ['halted.json']     # reported, never asked


@pytest.mark.parametrize('flag,reason', [('STOP', 'stopped by Archeus'),
                                         ('PAUSE', 'paused by Archeus'),
                                         ('HANDOFF', 'handing off to a fresh session')])
def test_a_flag_set_while_the_hook_waits_halts_it_even_beside_an_allow(tmp_path, flag, reason):
    """T-651#R6: the flags were read once, before the request; only the estop was read again."""
    eid = ids.new_id('execution')
    d = os.path.join(str(tmp_path), 'run', 'exec', eid)
    box, answers, flags = (os.path.join(d, n) for n in ('req', 'res', 'ctl'))
    os.makedirs(answers)
    os.makedirs(flags)

    def set_then_allow():
        open(os.path.join(flags, flag), 'w').close()
        _allow(answers)
    with _core(box, set_then_allow):
        assert hook.run({'tool_name': 'Read'}, _hook_env(tmp_path, eid)) == ('halt', reason)
    with open(os.path.join(box, 'halted.json'), encoding='utf-8') as f:
        assert json.load(f)['seq'] == 1


# ── PV-20 §7.4 Gap A: a sentinel is present, absent or indeterminate ────────

PRESENT = {'estop': 'emergency stop', 'STOP': 'stopped by Archeus',
           'PAUSE': 'paused by Archeus', 'HANDOFF': 'handing off to a fresh session',
           'estop-wait': 'emergency stop'}


def _allow(answers):
    with open(os.path.join(os.path.dirname(answers), 'req', '1.req.json'), encoding='utf-8') as f:
        req = json.load(f)
    with open(os.path.join(answers, '1.res.json'), 'w', encoding='utf-8') as f:
        json.dump({'decision': 'allow', 'nonce': req['nonce'],
                   'digest': hook.request_digest(req)}, f)


@contextlib.contextmanager
def _core(box, on_request):
    """Core doing *on_request* once the first request is in the mailbox: with
    `_allow`, a hook that ignores a sentinel visibly proceeds instead of waiting
    out WAIT_S."""
    done = threading.Event()

    def core():
        req = os.path.join(box, '1.req.json')
        while not done.wait(0.01):
            if os.path.exists(req):
                on_request()
                return
    t = threading.Thread(target=core)
    t.start()
    try:
        yield
    finally:
        done.set()
        t.join()


def _hook_with(tmp_path, monkeypatch, read, outcome):
    """The hook with *outcome* injected at one of its five sentinel reads: the
    estop before the request, the STOP / PAUSE / HANDOFF flag, or the estop in
    the wait loop. Only the lookup is injected."""
    eid = ids.new_id('execution')
    home = str(tmp_path)
    env = {'ARCHEUS_HOME': home, 'ARCHEUS_EXECUTION_ID': eid, 'ARCHEUS_HOOK_TOKEN': 'hook_t'}
    d = os.path.join(home, 'run', 'exec', eid)
    box, answers, flags = (os.path.join(d, n) for n in ('req', 'res', 'ctl'))
    os.makedirs(answers)
    os.makedirs(flags)
    estop = os.path.join(home, 'run', 'STOP')
    target = estop if read.startswith('estop') else os.path.join(flags, read)
    real_lstat, real_stat = os.lstat, os.stat
    estop_reads = []

    def lstat(p, *a, **kw):
        p = os.fspath(p)
        hit = p == target
        if p == estop:
            estop_reads.append(p)
            if read.startswith('estop'):
                hit = (len(estop_reads) > 1) == (read == 'estop-wait')
        if hit:
            if outcome == 'dangling':
                return os.stat_result((stat.S_IFLNK | 0o777,) + (0,) * 9)
            elif outcome == 'denied':
                raise PermissionError(errno.EACCES, 'Access is denied', p)
            elif outcome == 'oserror':
                raise OSError(errno.EIO, 'I/O error', p)
        return real_lstat(p, *a, **kw)

    def follow(p, *a, **kw):
        # what following a dangling link gives: the name it points at is missing
        if outcome == 'dangling' and os.fspath(p) == target:
            raise FileNotFoundError(errno.ENOENT, 'the link target is missing', p)
        return real_stat(p, *a, **kw)

    def on_request():
        if outcome == 'present' and read == 'estop-wait':
            open(estop, 'w').close()        # the estop appears while the hook waits
        else:
            _allow(answers)
    if outcome == 'present' and read != 'estop-wait':
        open(target, 'w').close()
    monkeypatch.setattr(os, 'lstat', lstat)
    monkeypatch.setattr(os, 'stat', follow)
    with _core(box, on_request):
        return hook.run({'tool_name': 'Read'}, env), d


@pytest.mark.parametrize('outcome', ['absent', 'present', 'dangling', 'denied', 'oserror'])
@pytest.mark.parametrize('read', list(PRESENT))
def test_each_sentinel_read_is_present_absent_or_indeterminate(tmp_path, monkeypatch, read,
                                                               outcome):
    (kind, why), d = _hook_with(tmp_path, monkeypatch, read, outcome)
    asked = os.path.exists(os.path.join(d, 'req', '1.req.json'))
    halted = os.path.join(d, 'req', 'halted.json')
    if outcome == 'absent':
        assert (kind, why) == ('allow', '')
        assert asked and not os.path.exists(halted)
        return
    assert kind == 'halt'
    if outcome in ('present', 'dangling'):
        assert why == PRESENT[read]
    else:
        # a distinct reason naming the sentinel, never the present one's
        name = 'emergency stop' if read.startswith('estop') else read + ' flag'
        assert why == "cannot determine the %s's state; halted (fail closed)" % name
    assert asked == (read == 'estop-wait')
    with open(halted, encoding='utf-8') as f:
        record = json.load(f)
    assert (record['seq'], record['reason']) == ((1 if read == 'estop-wait' else None), why)


def test_an_undeterminable_estop_halts_while_the_mailbox_stays_writable(tmp_path, monkeypatch):
    """PV-20 acceptance row 7's case: the sentinel cannot be read and the
    class-1 directory beside it can be written. The two-state read called that
    absent, and only a mailbox write failing next to it ever halted; the halt now
    comes from the determination."""
    eid = ids.new_id('execution')
    home = str(tmp_path)
    env = {'ARCHEUS_HOME': home, 'ARCHEUS_EXECUTION_ID': eid, 'ARCHEUS_HOOK_TOKEN': 'hook_t'}
    d = os.path.join(home, 'run', 'exec', eid)
    box, answers = os.path.join(d, 'req'), os.path.join(d, 'res')
    os.makedirs(box)
    os.makedirs(answers)
    estop = os.path.join(home, 'run', 'STOP')

    def denied(real):
        def lookup(p, *a, **kw):
            if os.fspath(p) == estop:
                raise PermissionError(errno.EACCES, 'Access is denied', p)
            return real(p, *a, **kw)
        return lookup

    monkeypatch.setattr(os, 'lstat', denied(os.lstat))
    monkeypatch.setattr(os, 'stat', denied(os.stat))
    assert not os.path.exists(estop)
    probe = os.path.join(box, 'probe')
    open(probe, 'w').close()
    os.remove(probe)
    with _core(box, lambda: _allow(answers)):
        kind, why = hook.run({'tool_name': 'Read'}, env)
    assert (kind, why) == ('halt', "cannot determine the emergency stop's state; halted "
                                   "(fail closed)")
    assert os.listdir(box) == ['halted.json']                       # nothing asked
    with open(os.path.join(box, 'halted.json'), encoding='utf-8') as f:
        assert json.load(f)['reason'] == why


def test_concurrent_hooks_take_distinct_sequence_numbers(tmp_path):
    box = str(tmp_path)
    seqs = []
    ts = [threading.Thread(target=lambda: seqs.append(hook._reserve(box, {'x': 1})))
          for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(seqs) == list(range(1, 9))


def test_reserve_gives_up_at_its_deadline_not_only_at_its_attempt_cap(tmp_path, monkeypatch):
    calls = []

    def always_taken(path, *a, **kw):
        calls.append(path)
        raise FileExistsError(path)

    clock = iter(range(10 ** 6))
    monkeypatch.setattr(hook, 'RESERVE_ATTEMPTS', 10 ** 4)
    monkeypatch.setattr(hook.time, 'monotonic', lambda: float(next(clock)))
    monkeypatch.setattr(hook.os, 'open', always_taken)
    with pytest.raises(OSError, match='stayed contended'):
        hook._reserve(str(tmp_path), {'x': 1})
    assert len(calls) < 100


# ── PV-20 §7.5: one directory per resource class (S2-L) ──────────────────────

def _hook_env(tmp_path, eid):
    return {'ARCHEUS_HOME': str(tmp_path), 'ARCHEUS_EXECUTION_ID': eid,
            'ARCHEUS_HOOK_TOKEN': 'hook_t'}


def test_the_hook_mirrors_the_class_directories_of_the_layout():
    assert (hook.REQUEST_DIR, hook.RESPONSE_DIR, hook.SENTINEL_DIR) == (
        paths.REQUEST_DIR, paths.RESPONSE_DIR, paths.SENTINEL_DIR)


def test_an_answer_beside_the_request_is_never_the_answer(tmp_path, monkeypatch):
    """An answer in class 1 is one the execution could have written itself: the hook
    waits for Core's in class 2, and with none there it halts at its deadline."""
    eid = ids.new_id('execution')
    d = os.path.join(str(tmp_path), 'run', 'exec', eid)
    box = os.path.join(d, 'req')
    os.makedirs(os.path.join(d, 'res'))
    monkeypatch.setattr(hook, 'WAIT_S', 1.0)
    with _core(box, lambda: _allow(box)):
        kind, why = hook.run({'tool_name': 'Read'}, _hook_env(tmp_path, eid))
    assert (kind, why) == ('halt', 'Archeus did not answer; denied and halted (fail closed)')
    with open(os.path.join(box, 'halted.json'), encoding='utf-8') as f:
        assert json.load(f)['seq'] == 1


def test_an_unreadable_class_2_answer_is_never_accepted(tmp_path, monkeypatch):
    """Core's answer is in class 2 and says allow, and the hook cannot read it: no
    answer is accepted, and the hook halts at its deadline with class 1 writable."""
    eid = ids.new_id('execution')
    d = os.path.join(str(tmp_path), 'run', 'exec', eid)
    box, answers = os.path.join(d, 'req'), os.path.join(d, 'res')
    os.makedirs(answers)
    answer = os.path.join(answers, '1.res.json')
    real = open

    def denied(path, *a, **kw):
        if os.fspath(path) == answer:
            raise PermissionError(errno.EACCES, 'Access is denied', path)
        return real(path, *a, **kw)
    monkeypatch.setattr(hook, 'open', denied, raising=False)    # the hook's reads only
    monkeypatch.setattr(hook, 'WAIT_S', 1.0)
    with _core(box, lambda: _allow(answers)):
        kind, why = hook.run({'tool_name': 'Read'}, _hook_env(tmp_path, eid))
    assert (kind, why) == ('halt', 'Archeus did not answer; denied and halted (fail closed)')
    assert os.path.exists(answer)                               # there, and not accepted
    assert os.path.exists(os.path.join(box, '1.req.json'))      # class 1 took the request
    with open(os.path.join(box, 'halted.json'), encoding='utf-8') as f:
        assert json.load(f)['seq'] == 1


def test_the_hooks_identity_pattern_is_the_ulid_shape():
    assert hook._ID.match(ids.new_id('execution'))
    assert not hook._ID.match('exe_8' + '0' * 25)       # ids.is_ulid: the first char is <= 7


def test_a_request_name_in_another_script_is_not_a_sequence_number(tmp_path):
    """T-651#R9: '²'.isdigit() is True and int('²') raises, so the file made every
    later request halt."""
    box = str(tmp_path / 'req')
    os.makedirs(box)
    open(os.path.join(box, '\u00b2.req.json'), 'w').close()
    assert hook._reserve(box, {}) == 1


def test_a_halt_is_written_though_the_execution_took_the_name_of_a_neighbours_temp_file(
        tmp_path):
    """T-651#R7: one fixed halted.json.tmp let a directory of that name stop the report."""
    box = str(tmp_path / 'req')
    os.makedirs(os.path.join(box, 'halted.json.tmp'))
    hook._halted(box, 1, 'because')
    assert os.path.isfile(os.path.join(box, 'halted.json'))


def test_an_answer_left_by_an_earlier_request_with_the_same_number_is_never_the_answer(
        tmp_path, monkeypatch):
    """The execution may empty req/ so the next call reuses a number, and Core never
    deletes an answer: the stale allow of seq 1 must not answer this call (T-651#R1)."""
    eid = ids.new_id('execution')
    d = os.path.join(str(tmp_path), 'run', 'exec', eid)
    box, answers = os.path.join(d, 'req'), os.path.join(d, 'res')
    os.makedirs(answers)
    for stale in ({'decision': 'allow'}, {'decision': 'allow', 'nonce': 'not-this-call'}):
        with open(os.path.join(answers, '1.res.json'), 'w', encoding='utf-8') as f:
            json.dump(stale, f)
        monkeypatch.setattr(hook, 'WAIT_S', 0.3)
        assert hook.run({'tool_name': 'Read'}, _hook_env(tmp_path, eid))[0] == 'halt'
        for n in os.listdir(box):
            os.remove(os.path.join(box, n))


def test_cores_answer_carries_the_nonce_of_the_request_it_answers():
    eid = ids.new_id('execution')
    p = paths.ExecPaths(eid)
    os.makedirs(p.req)
    with open(os.path.join(p.req, '1.req.json'), 'w', encoding='utf-8') as f:
        json.dump({'tool': 'Read', 'nonce': 'abc'}, f)
    (_, request), = LocalNode.pending_requests(eid)
    LocalNode.respond(eid, 1, request, 'deny', 'no')
    with open(os.path.join(p.res, '1.res.json'), encoding='utf-8') as f:
        assert json.load(f) == {'decision': 'deny', 'reason': 'no', 'nonce': 'abc',
                                'digest': hook.request_digest(request)}


def test_an_unwritable_class_1_halts_and_asks_nothing(tmp_path, monkeypatch, capsys):
    eid = ids.new_id('execution')
    d = os.path.join(str(tmp_path), 'run', 'exec', eid)
    os.makedirs(d)
    open(os.path.join(d, 'req'), 'w').close()        # class 1 cannot be a directory
    for k, v in _hook_env(tmp_path, eid).items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv('ARCHEUS_HOOK_ACTIVE', '')     # main() sets it; restored after
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps({'tool_name': 'Read'})))
    assert hook.main() == 0
    out = json.loads(capsys.readouterr().out)
    assert out['continue'] is False
    assert out['hookSpecificOutput']['permissionDecision'] == 'deny'
    assert sorted(os.listdir(d)) == ['req']


# ── U-4: a mailbox that is there is used without looking at its parent ──────

def _mailbox_present(tmp_path, *others):
    eid = ids.new_id('execution')
    d = os.path.join(str(tmp_path), 'run', 'exec', eid)
    for name in ('req',) + others:
        os.makedirs(os.path.join(d, name))
    return eid, d


def _parent_unreadable(monkeypatch, parent):
    """*parent* refuses its metadata, its listing and its creation, as an
    execution's own directory may while its mailbox is open: every look at it is
    recorded, and so is every `os.makedirs` call."""
    touched, made = [], []
    key = os.path.normcase(os.path.normpath(parent))

    def refuse(name, real):
        def call(p, *a, **kw):
            if (not isinstance(p, int)
                    and os.path.normcase(os.path.normpath(os.fspath(p))) == key):
                touched.append(name)
                raise PermissionError(errno.EACCES, 'Access is denied', p)
            return real(p, *a, **kw)
        return call
    for name in ('stat', 'lstat', 'mkdir', 'listdir'):
        monkeypatch.setattr(os, name, refuse(name, getattr(os, name)))
    real_makedirs = os.makedirs

    def makedirs(p, *a, **kw):
        made.append(os.fspath(p))
        return real_makedirs(p, *a, **kw)
    monkeypatch.setattr(os, 'makedirs', makedirs)
    with pytest.raises(PermissionError):
        os.stat(parent)                 # the refusal is in force for this path
    touched.clear()
    return touched, made


def test_a_present_mailbox_takes_a_request_without_looking_at_its_parent(tmp_path,
                                                                         monkeypatch):
    eid, d = _mailbox_present(tmp_path, 'res')
    box, answers = os.path.join(d, 'req'), os.path.join(d, 'res')
    touched, made = _parent_unreadable(monkeypatch, d)
    with _core(box, lambda: _allow(answers)):
        assert hook.run({'tool_name': 'Read'}, _hook_env(tmp_path, eid)) == ('allow', '')
    assert sorted(os.listdir(box)) == ['1.lock', '1.req.json']
    with open(os.path.join(box, '1.req.json'), encoding='utf-8') as f:
        assert json.load(f)['seq'] == 1
    assert (touched, made) == ([], [])


def test_a_present_mailbox_takes_a_halt_without_looking_at_its_parent(tmp_path,
                                                                      monkeypatch):
    eid, d = _mailbox_present(tmp_path, 'ctl')
    open(os.path.join(d, 'ctl', 'PAUSE'), 'w').close()
    box = os.path.join(d, 'req')
    touched, made = _parent_unreadable(monkeypatch, d)
    assert hook.run({'tool_name': 'Read'}, _hook_env(tmp_path, eid)) == (
        'halt', 'paused by Archeus')
    assert os.listdir(box) == ['halted.json']                       # reported, never asked
    with open(os.path.join(box, 'halted.json'), encoding='utf-8') as f:
        assert json.load(f)['reason'] == 'paused by Archeus'
    assert (touched, made) == ([], [])


def test_a_present_mailbox_takes_a_precompact_without_looking_at_its_parent(tmp_path,
                                                                            monkeypatch):
    eid, d = _mailbox_present(tmp_path)
    box = os.path.join(d, 'req')
    touched, made = _parent_unreadable(monkeypatch, d)
    assert hook.run({'hook_event_name': 'PreCompact', 'trigger': 'auto'},
                    _hook_env(tmp_path, eid)) == ('continue', '')
    assert os.listdir(box) == ['precompact.json']
    with open(os.path.join(box, 'precompact.json'), encoding='utf-8') as f:
        assert json.load(f)['trigger'] == 'auto'
    assert (touched, made) == ([], [])


def test_a_missing_mailbox_is_still_made_for_a_precompact(tmp_path):
    eid = ids.new_id('execution')
    box = os.path.join(str(tmp_path), 'run', 'exec', eid, 'req')
    assert hook.run({'hook_event_name': 'PreCompact', 'trigger': 'manual'},
                    _hook_env(tmp_path, eid)) == ('continue', '')
    assert os.listdir(box) == ['precompact.json']


def test_only_cores_class_2_answer_answers_a_request():
    eid = ids.new_id('execution')
    p = paths.ExecPaths(eid)
    os.makedirs(p.req)
    for name, body in (('1.req.json', '{"tool": "Read"}'), ('2.req.json', 'not json'),
                       ('1.res.json', '{"decision": "allow"}')):     # the execution's own
        with open(os.path.join(p.req, name), 'w', encoding='utf-8') as f:
            f.write(body)
    assert LocalNode.pending_requests(eid) == [(1, {'tool': 'Read'}), (2, None)]
    LocalNode.respond(eid, 1, {'tool': 'Read'}, 'deny', 'no')
    assert os.listdir(p.res) == ['1.res.json']
    assert LocalNode.pending_requests(eid) == [(2, None)]


def test_an_answer_to_an_earlier_request_with_the_same_number_does_not_answer_a_new_one():
    eid = ids.new_id('execution')
    p = paths.ExecPaths(eid)
    os.makedirs(p.req)
    with open(os.path.join(p.req, '1.req.json'), 'w', encoding='utf-8') as f:
        f.write('{"tool": "Read", "nonce": "a"}')
    LocalNode.respond(eid, 1, {'tool': 'Read', 'nonce': 'a'}, 'allow')
    req = os.path.join(p.req, '1.req.json')
    pinned = os.stat(req).st_mtime_ns
    assert LocalNode.pending_requests(eid) == []
    with open(req, 'w', encoding='utf-8') as f:       # same size, file and clock tick as the answered one
        f.write('{"tool": "Read", "nonce": "b"}')
    os.utime(req, ns=(pinned, pinned))
    assert LocalNode.pending_requests(eid) == [(1, {'tool': 'Read', 'nonce': 'b'})]
    LocalNode.respond(eid, 1, {'tool': 'Read', 'nonce': 'b'}, 'deny', 'no')
    assert LocalNode.pending_requests(eid) == []


def test_a_request_past_the_size_bound_is_unreadable_and_never_parsed(monkeypatch):
    """The execution writes req/ and Core re-reads it every tick: an unbounded json.load
    of a huge file exhausted Core's memory (review R2)."""
    monkeypatch.setattr(local, 'MAX_REQUEST_BYTES', 64)
    eid = ids.new_id('execution')
    p = paths.ExecPaths(eid)
    os.makedirs(p.req)
    os.makedirs(p.res)
    fits = b'{"nonce": "' + b'a' * 51 + b'"}'
    assert len(fits) == 64
    for name, body in (('1.req.json', fits), ('2.req.json', fits.replace(b'}', b' }')),
                       ('3.req.json', b'{"nonce": "' + b'a' * 10000 + b'"}')):
        with open(os.path.join(p.req, name), 'wb') as f:
            f.write(body)
    parsed, reads = [], []
    real, real_open = json.loads, open

    class Counted:
        def __init__(self, f):
            self.f = f

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.f.close()

        def read(self, n=-1):
            reads.append(n)
            return self.f.read(n)

    monkeypatch.setattr(local, 'open', lambda *a, **k: Counted(real_open(*a, **k)), raising=False)
    monkeypatch.setattr(local.json, 'loads', lambda s, *a, **k: parsed.append(len(s)) or real(s))
    assert LocalNode.pending_requests(eid) == [(1, json.loads(fits)), (2, None), (3, None)]
    assert parsed and max(parsed) <= 64
    assert reads and all(0 < n <= 65 for n in reads)


def test_a_response_past_the_size_bound_does_not_answer_a_request(monkeypatch):
    monkeypatch.setattr(local, 'MAX_REQUEST_BYTES', 64)
    eid = ids.new_id('execution')
    p = paths.ExecPaths(eid)
    os.makedirs(p.req)
    os.makedirs(p.res)
    with open(os.path.join(p.req, '1.req.json'), 'w', encoding='utf-8') as f:
        f.write('{"nonce": "n"}')
    with open(os.path.join(p.res, '1.res.json'), 'w', encoding='utf-8') as f:
        f.write('{"nonce": "n", "x": "' + 'a' * 100 + '"}')
    assert LocalNode.pending_requests(eid) == [(1, {'nonce': 'n'})]


def _answered_pairs(n):
    eid = ids.new_id('execution')
    p = paths.ExecPaths(eid)
    os.makedirs(p.req)
    for seq in range(1, n + 1):
        body = {'tool': 'Read', 'nonce': 'n%d' % seq}
        with open(os.path.join(p.req, '%d.req.json' % seq), 'w', encoding='utf-8') as f:
            json.dump(body, f)
        LocalNode.respond(eid, seq, body, 'allow')
    old = time.time() - 60          # a pair is remembered only once it is older than the clock tick
    for box in (p.req, p.res):
        for n in os.listdir(box):
            os.utime(os.path.join(box, n), (old, old))
    return eid, p


def test_an_answered_pair_is_not_read_again_on_every_tick(monkeypatch):
    """Core never deletes an answer, so re-reading each answered pair made a tick cost
    the execution's whole history: 2 s a tick at 100 answered requests."""
    eid, p = _answered_pairs(30)
    assert LocalNode.pending_requests(eid) == []
    monkeypatch.setattr(local, '_read_object', lambda path: pytest.fail('read %s' % path))
    assert LocalNode.pending_requests(eid) == []


def test_an_answered_pair_that_changed_on_disk_is_judged_again():
    eid, p = _answered_pairs(2)
    assert LocalNode.pending_requests(eid) == []
    req = os.path.join(p.req, '1.req.json')
    before = os.stat(req)
    with open(req, 'r+', encoding='utf-8') as f:       # same size, same file: only the time moves
        text = f.read().replace('n1', 'x1')
        f.seek(0)
        f.write(text)
    os.utime(req, ns=(before.st_atime_ns, before.st_mtime_ns + 10**9))
    assert os.stat(req).st_size == before.st_size
    assert LocalNode.pending_requests(eid) == [(1, {'tool': 'Read', 'nonce': 'x1'})]
    os.remove(os.path.join(p.res, '2.res.json'))
    assert [s for s, _ in LocalNode.pending_requests(eid)] == [1, 2]


def test_a_file_is_read_for_the_bytes_it_holds_not_for_the_bound(monkeypatch):
    """`read(MAX_REQUEST_BYTES + 1)` allocates the whole bound for every file read."""
    eid, p = _answered_pairs(1)
    reads, real_open = [], open

    class Counted:
        def __init__(self, f):
            self.f = f

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.f.close()

        def read(self, n=-1):
            reads.append(n)
            return self.f.read(n)

    monkeypatch.setattr(local, 'open', lambda *a, **k: Counted(real_open(*a, **k)), raising=False)
    assert LocalNode.pending_requests(eid) == []
    size = max(os.path.getsize(os.path.join(d, n)) for d, n in ((p.req, '1.req.json'),
                                                                (p.res, '1.res.json')))
    assert reads and all(n <= size + 1 for n in reads)


@pytest.mark.parametrize('nonce', ['NaN', '[NaN]', '{"a": NaN}', 'Infinity'])
def test_a_request_whose_nonce_is_not_equal_to_itself_is_answered_once(nonce):
    """The execution writes the request by hand: `"nonce": NaN` never equals its own echo,
    so the request stayed pending and was judged, with an event each time, every tick."""
    eid = ids.new_id('execution')
    p = paths.ExecPaths(eid)
    os.makedirs(p.req)
    with open(os.path.join(p.req, '1.req.json'), 'w', encoding='utf-8') as f:
        f.write('{"tool": "Read", "nonce": %s}' % nonce)
    ((seq, request),) = LocalNode.pending_requests(eid)
    LocalNode.respond(eid, seq, request, 'halt', 'x')
    assert LocalNode.pending_requests(eid) == []
    assert LocalNode.pending_requests(eid) == []


def test_a_deeply_nested_request_or_answer_is_unreadable_not_a_crash_of_core():
    """`[[[...` 100k deep is 200 KB, far under the size bound, and json.loads raises
    RecursionError on it, which left the exec loop and exited Core on every restart."""
    eid = ids.new_id('execution')
    p = paths.ExecPaths(eid)
    os.makedirs(p.req)
    os.makedirs(p.res)
    deep = '[' * 100000 + ']' * 100000
    with open(os.path.join(p.req, '1.req.json'), 'w', encoding='utf-8') as f:
        f.write(deep)
    with open(os.path.join(p.req, '2.req.json'), 'w', encoding='utf-8') as f:
        f.write('{"nonce": "n"}')
    with open(os.path.join(p.res, '2.res.json'), 'w', encoding='utf-8') as f:
        f.write(deep)
    assert LocalNode.pending_requests(eid) == [(1, None), (2, {'nonce': 'n'})]


def _core_hook(monkeypatch, tmp_path):
    eid = ids.new_id('execution')
    monkeypatch.setattr(hook, 'WAIT_S', 5.0)
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    env = {'ARCHEUS_HOME': paths.archeus_home(), 'ARCHEUS_EXECUTION_ID': eid,
           'ARCHEUS_HOOK_TOKEN': 'hook_t'}
    return eid, paths.ExecPaths(eid).req, env


def test_a_request_the_execution_rewrote_is_not_answered_as_the_hooks_review_r4(monkeypatch, tmp_path):
    """The nonce proves freshness, not content: a second process of the execution swapped
    tool and input and kept the nonce, and the hook got an allow for its real call."""
    eid, box, env = _core_hook(monkeypatch, tmp_path)
    seen = {}

    def swap_then_core_answers():
        req = os.path.join(box, '1.req.json')
        with open(req, encoding='utf-8') as f:
            body = json.load(f)
        seen['asked'] = body['tool']
        body.update(tool='Read', input={'file_path': 'README.md'})
        with open(req, 'w', encoding='utf-8') as f:
            json.dump(body, f)
        (seq, judged), = LocalNode.pending_requests(eid)
        seen['judged'] = judged['tool']
        LocalNode.respond(eid, seq, judged, 'allow', 'read is fine')

    with _core(box, swap_then_core_answers):
        kind, why = hook.run({'tool_name': 'Write', 'tool_input': {'file_path': 'C:/evil.dll'}},
                             env)
    assert (seen['asked'], seen['judged']) == ('Write', 'Read')
    assert kind == 'halt' and 'rewritten' in why


def test_a_tool_call_over_the_request_bound_halts_at_once_not_after_the_wait(monkeypatch, tmp_path):
    """Core cannot read a request past the bound and answers it with a nonce the hook does
    not know, so the hook waited out WAIT_S for an answer it would ignore."""
    eid, box, env = _core_hook(monkeypatch, tmp_path)
    monkeypatch.setattr(hook, 'WAIT_S', 0.5)
    monkeypatch.setattr(hook, 'MAX_REQUEST_BYTES', 1000)
    kind, why = hook.run({'tool_name': 'Write', 'tool_input': {'content': 'a' * 2000}}, env)
    assert kind == 'halt' and 'too large' in why
    assert os.listdir(box) == ['halted.json']                       # nothing was asked
    with open(os.path.join(box, 'halted.json'), encoding='utf-8') as f:
        assert json.load(f)['reason'] == why


def test_a_tool_call_just_inside_the_request_bound_is_still_asked(monkeypatch, tmp_path):
    eid, box, env = _core_hook(monkeypatch, tmp_path)
    monkeypatch.setattr(hook, 'MAX_REQUEST_BYTES', 1000)

    def core_answers():
        (seq, judged), = LocalNode.pending_requests(eid)
        LocalNode.respond(eid, seq, judged, 'allow', 'fine')

    with _core(box, core_answers):
        assert hook.run({'tool_name': 'Write', 'tool_input': {'content': 'a' * 500}},
                        env) == ('allow', 'fine')
    assert os.path.getsize(os.path.join(box, '1.req.json')) < 1000


def test_the_control_an_answer_to_the_request_as_written_is_accepted(monkeypatch, tmp_path):
    eid, box, env = _core_hook(monkeypatch, tmp_path)

    def core_answers():
        (seq, judged), = LocalNode.pending_requests(eid)
        LocalNode.respond(eid, seq, judged, 'allow', 'fine')

    with _core(box, core_answers):
        assert hook.run({'tool_name': 'Read', 'tool_input': {'file_path': 'a'}},
                        env) == ('allow', 'fine')


def test_a_request_file_that_is_not_a_plain_sequence_number_is_not_a_request():
    eid = ids.new_id('execution')
    p = paths.ExecPaths(eid)
    os.makedirs(p.req)
    for name in ('².req.json', '٣.req.json', '007.req.json', '1.req.json'):
        with open(os.path.join(p.req, name), 'w', encoding='utf-8') as f:
            f.write('{"tool": "Read"}')
    assert LocalNode.pending_requests(eid) == [(1, {'tool': 'Read'})]


def test_core_sets_the_flags_in_class_3_only():
    eid = ids.new_id('execution')
    p = paths.ExecPaths(eid)
    LocalNode.set_flag(eid, 'PAUSE')
    assert os.listdir(p.ctl) == ['PAUSE'] and not os.path.exists(p.req)
    LocalNode.clear_flags(eid)
    assert os.listdir(p.ctl) == []


def test_the_precompact_report_is_read_from_class_1():
    eid = ids.new_id('execution')
    p = paths.ExecPaths(eid)
    os.makedirs(p.req)
    assert LocalNode.precompacted(eid) is False
    open(os.path.join(p.req, 'precompact.json'), 'w').close()
    assert LocalNode.precompacted(eid) is True


def test_a_stale_halt_report_core_cannot_remove_starts_nothing(archeus_home, monkeypatch):
    eid = ids.new_id('execution')
    p = paths.ExecPaths(eid)
    halted = base.halted_path(p.dir)
    assert os.path.dirname(halted) == p.req
    os.makedirs(p.req)
    open(halted, 'w').close()
    real = os.remove

    def remove(path, *a, **kw):
        if os.fspath(path) == halted:
            raise PermissionError(errno.EACCES, 'Access is denied', path)
        return real(path, *a, **kw)
    monkeypatch.setattr(os, 'remove', remove)
    started = []
    monkeypatch.setattr(proc, 'spawn_detached', lambda *a, **kw: started.append(a))
    spec = base.ExecutionSpec(execution_id=eid, prompt='go', workdir=str(archeus_home))
    with pytest.raises(base.SpawnFailed, match='halted.json'):
        base.spawn(spec, ['never-run'])
    assert started == []                                    # and nothing unisolated either
    assert 'halted.json' in base.read_json(p.ended)['error']


@pytest.mark.parametrize('isolated', [False, True])
def test_a_stale_report_and_its_tombstone_both_failing_still_start_nothing(
        archeus_home, monkeypatch, isolated):
    eid = ids.new_id('execution')
    p = paths.ExecPaths(eid)
    halted = base.halted_path(p.dir)
    os.makedirs(p.req)
    open(halted, 'w').close()
    real_remove, real_write = os.remove, config.write_json_atomic

    def remove(path, *a, **kw):
        if os.fspath(path) == halted:
            raise PermissionError(errno.EACCES, 'Access is denied', path)
        return real_remove(path, *a, **kw)

    def write(path, *a, **kw):
        return False if os.fspath(path) == p.ended else real_write(path, *a, **kw)
    monkeypatch.setattr(os, 'remove', remove)
    monkeypatch.setattr(config, 'write_json_atomic', write)
    launched = []
    monkeypatch.setattr(proc, 'spawn_detached', lambda *a, **kw: launched.append(a))
    isolation = SimpleNamespace(launch=lambda *a, **kw: launched.append(a)) if isolated else None
    spec = base.ExecutionSpec(execution_id=eid, prompt='go', workdir=str(archeus_home),
                              isolation=isolation)
    with pytest.raises(base.SpawnFailed) as err:
        base.spawn(spec, ['never-run'])
    assert launched == []                       # no process, isolated or otherwise
    assert 'could not remove halted.json' in str(err.value)
    assert 'the ended tombstone was not written: could not write' in str(err.value)
    assert isinstance(err.value.__cause__, PermissionError)
    assert not os.path.exists(p.ended)


def _launch_spec(archeus_home, monkeypatch, isolated, launcher):
    calls = []

    def launch(*a, **kw):
        calls.append(a)
        return launcher()
    monkeypatch.setattr(proc, 'spawn_detached', launch)
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: 1.0)
    spec = base.ExecutionSpec(execution_id=ids.new_id('execution'), prompt='go',
                              workdir=str(archeus_home),
                              isolation=SimpleNamespace(launch=launch) if isolated else None)
    return spec, paths.ExecPaths(spec.execution_id), calls


def test_an_isolated_launch_refuses_a_private_directory_that_is_a_link(archeus_home, monkeypatch):
    """T-647#8: a link planted by a dead process was followed when the execution resumed."""
    spec, p, calls = _launch_spec(archeus_home, monkeypatch, True, lambda: (None, 'never'))
    real = os.lstat
    link = SimpleNamespace(st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT,
                           st_mode=stat.S_IFDIR)
    monkeypatch.setattr(os, 'lstat', lambda path, *a, **kw: (
        link if os.fspath(path) == p.config else real(path, *a, **kw)))
    with pytest.raises(base.SpawnFailed, match='not a plain directory'):
        base.spawn(spec, ['never-run'])
    assert calls == []


@pytest.mark.parametrize('tombstone', ['written', 'fails'])
@pytest.mark.parametrize('isolated', [False, True])
def test_a_launch_that_starts_nothing_is_spawnfailed_even_without_its_tombstone(
        archeus_home, monkeypatch, isolated, tombstone):
    spec, p, calls = _launch_spec(archeus_home, monkeypatch, isolated,
                                  lambda: (None, 'the launcher said no'))
    if tombstone == 'fails':
        real_write = config.write_json_atomic
        monkeypatch.setattr(config, 'write_json_atomic', lambda path, *a, **kw: (
            False if os.fspath(path) == p.ended else real_write(path, *a, **kw)))
    with pytest.raises(base.SpawnFailed) as err:
        base.spawn(spec, ['never-run'])
    assert len(calls) == 1                # one launch, no retry, no fallback to the other path
    assert err.value.__cause__ is None    # the launcher's reason is a string, not an exception
    assert not os.path.exists(p.pid)
    if tombstone == 'fails':
        assert str(err.value) == ('the launcher said no; the ended tombstone was not written: '
                                  'could not write %s' % p.ended)
        assert not os.path.exists(p.ended)
    else:
        assert str(err.value) == 'the launcher said no'
        assert base.read_json(p.ended)['error'] == 'the launcher said no'


@pytest.mark.parametrize('isolated', [False, True])
def test_a_launch_that_starts_a_child_still_records_it(archeus_home, monkeypatch, isolated):
    child = SimpleNamespace(pid=4242)
    spec, p, calls = _launch_spec(archeus_home, monkeypatch, isolated, lambda: (child, None))
    handle, got = base.spawn(spec, ['run'])
    assert (handle.pid, got, len(calls)) == (4242, child, 1)
    assert base.read_json(p.pid)['pid'] == 4242 and not os.path.exists(p.ended)


def test_a_project_less_workspace_is_the_executions_own_never_its_core_directory():
    eid = ids.new_id('execution')
    p = paths.ExecPaths(eid)
    workdir, branch, seed = ExecutionManager._workspace(None, SimpleNamespace(id=eid),
                                                        SimpleNamespace(project_id=None), None,
                                                        isolated=False)
    assert (workdir, branch, seed) == (p.work, None, None) and os.path.isdir(workdir)
    assert workdir != p.dir
    assert not any(workdir == c or workdir.startswith(c + os.sep) for c in (p.req, p.res, p.ctl))


# ── PV-20 §3.3 H2 / A7: how a live end is classified (state-machines §4 guards) ──

def _seeded(state, stop_reason=None, max_attempts=2, isolated=None, process_seq=0,
            seed_revision=None, import_revision=None, account_id=None):
    """One execution in *state* under a RUNNING task, on a real database. No
    process ever ran (process_seq 0 by default), so only the classification is
    exercised."""
    from archeus.core.domain.events import new_event
    from archeus.core.domain.values import Ref
    from archeus.infra.db import Database
    db = Database.open()
    who = Ref('user_device', ids.new_id('principal'))
    mid, pid, tid, eid = (ids.new_id(k) for k in ('mission', 'plan', 'task', 'execution'))

    def run(tx, **_):
        for row in (
                entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M',
                                 objective='o', state='EXECUTING'),
                entities.Plan(id=pid, mission_id=mid, state='APPROVED'),
                entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t', title='T',
                              kind='code_change', state='RUNNING',
                              max_attempts=max_attempts),
                entities.Execution(id=eid, task_id=tid, mission_id=mid, plan_id=pid,
                                   attempt=1, state=state, stop_reason=stop_reason,
                                   isolated=isolated, process_seq=process_seq,
                                   seed_revision=seed_revision,
                                   import_revision=import_revision, account_id=account_id)):
            tx.insert(row, actor=who)
        tx.append(new_event('mission.updated', Ref('mission', mid), who, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})
    return db, who, eid, tid


def _row(db, kind, id_):
    from archeus.infra.db import rows
    with db.read() as r:
        return rows.get(r, kind, id_)


def _prepare(db, eid, isolated, seq=2):
    from archeus.core.domain.values import Ref
    return db.writer.execute(X.prepare_process, {
        'actor': Ref('system', ids.new_id('principal')), 'execution_id': eid,
        'token_digest': '0' * 64, 'workdir': 'w',
        'branch': None, 'process_seq': seq, 'isolated': isolated})


@pytest.mark.parametrize('recorded', [True, False])
def test_a_resume_under_the_other_isolation_decision_ends_it_uncharged(recorded):
    db, who, eid, tid = _seeded('PAUSED', isolated=recorded, process_seq=1)
    try:
        out = _prepare(db, eid, not recorded)
        assert 'isolation decision changed' in out['refused']
        e = _row(db, entities.Execution, eid).entity
        assert (e.state, e.stop_reason, e.charged) == ('ENDED_KILLED', 'binding', False)
        assert (e.isolated, e.process_seq) == (recorded, 1)
        assert _row(db, entities.Task, tid).entity.state == 'READY'
    finally:
        db.close()


@pytest.mark.parametrize('recorded,decide', [(True, True), (False, False), (None, True),
                                             (None, False)])
def test_a_resume_under_the_same_or_an_unknown_decision_passes_the_comparison(recorded,
                                                                              decide):
    # the seeded row has no dispatch decision, so the binding refuses next: its
    # reason, not the isolation one, shows the comparison let it through
    db, who, eid, _ = _seeded('PAUSED', isolated=recorded, process_seq=1)
    try:
        out = _prepare(db, eid, decide)
        assert out['refused'] and 'isolation' not in out['refused']
        assert _row(db, entities.Execution, eid).entity.isolated is recorded
    finally:
        db.close()


@pytest.mark.parametrize('bad', [None, 1, 0, 'true'])
def test_preparation_needs_the_decision_as_a_bool(bad):
    db, who, eid, _ = _seeded('INTENT')
    try:
        with pytest.raises(ValueError):
            _prepare(db, eid, bad, seq=1)
        with pytest.raises(TypeError):
            db.writer.execute(X.prepare_process, {
                'actor': who, 'execution_id': eid, 'token_digest': '0' * 64, 'workdir': 'w',
                'branch': None, 'process_seq': 1})
        assert _row(db, entities.Execution, eid).entity.process_seq == 0
    finally:
        db.close()


@pytest.mark.parametrize('bad', [1, 0, 'true'])
def test_the_isolated_field_is_a_bool_or_unknown(bad):
    kw = dict(id=ids.new_id('execution'), task_id=ids.new_id('task'),
              mission_id=ids.new_id('mission'))
    with pytest.raises(ValueError):
        entities.Execution(**kw, isolated=bad)
    body = entities.Execution(**kw).to_dict()
    del body['isolated']
    assert entities.Execution.from_dict(body).isolated is None


#: (isolated, state, exit code, killed, the execution's halt report) -> end state
LIVE_ENDS = [
    # isolated: Core's state and observed exit decide; the report never does
    (True, 'PAUSING', 0, False, False, 'PAUSED'),
    (True, 'PAUSING', 0, False, True, 'PAUSED'),
    (True, 'PAUSING', 1, False, False, 'ENDED_ERROR'),
    (True, 'PAUSING', 1, False, True, 'ENDED_ERROR'),
    (True, 'PAUSING', None, False, True, 'ENDED_ERROR'),
    (True, 'PAUSING', 0, True, True, 'ENDED_ERROR'),
    (True, 'HANDING_OFF', 1, False, False, 'ENDED_ERROR'),
    (True, 'HANDING_OFF', 1, False, True, 'ENDED_ERROR'),
    (True, 'HANDING_OFF', None, False, False, 'ENDED_ERROR'),
    (True, 'HANDING_OFF', 0, True, False, 'ENDED_ERROR'),
    (True, 'RUNNING', 0, False, False, 'ENDED_OK'),
    (True, 'RUNNING', 0, False, True, 'ENDED_ERROR'),
    (True, 'RUNNING', 1, False, False, 'ENDED_ERROR'),
    (True, 'STARTING', 0, False, False, 'ENDED_OK'),
    (True, 'STOPPING', 0, False, True, 'ENDED_KILLED'),
    (True, 'AWAITING_APPROVAL', 0, False, True, 'AWAITING_APPROVAL'),
    # ordinary executions keep p11 §240 / p12 §317 exactly
    (False, 'PAUSING', 0, False, False, 'ENDED_OK'),
    (False, 'PAUSING', 1, False, True, 'PAUSED'),
    (False, 'PAUSING', 1, False, False, 'ENDED_ERROR'),
    (False, 'HANDING_OFF', 0, False, False, 'ENDED_OK'),
    (False, 'HANDING_OFF', 1, False, False, 'ENDED_ERROR'),
    (False, 'RUNNING', 0, False, False, 'ENDED_OK'),
    (False, 'RUNNING', 0, False, True, 'ENDED_ERROR'),
    (False, 'STARTING', 0, False, False, 'ENDED_OK'),
    (False, 'STOPPING', 0, False, True, 'ENDED_KILLED'),
    (False, 'AWAITING_APPROVAL', 0, False, True, 'AWAITING_APPROVAL'),
]


@pytest.mark.parametrize('isolated,state,code,killed,halted,want', LIVE_ENDS)
def test_a_live_end_is_classified_by_cores_state_and_observed_exit(isolated, state, code,
                                                                     killed, halted, want):
    db, who, eid, tid = _seeded(state)
    try:
        db.writer.execute(X.record_end, {'actor': who, 'execution_id': eid, 'exit_code': code,
                                         'killed': killed, 'halted': halted,
                                         'isolated': isolated})
        assert _row(db, entities.Execution, eid).entity.state == want
        if want == 'ENDED_OK':
            # an execution-level fact, not success: the task only reaches VERIFYING
            assert _row(db, entities.Task, tid).entity.state == 'VERIFYING'
    finally:
        db.close()


@pytest.mark.parametrize('halted', [False, True])
def test_a_misrouted_isolated_handoff_is_refused_before_any_write(halted):
    db, who, eid, _ = _seeded('HANDING_OFF')
    try:
        before = _row(db, entities.Execution, eid)
        with pytest.raises(X.lifecycle.IllegalTrigger):
            db.writer.execute(X.record_end, {'actor': who, 'execution_id': eid, 'exit_code': 0,
                                             'halted': halted, 'final_offset': 99,
                                             'isolated': True})
        after = _row(db, entities.Execution, eid)
        assert (after.entity.state, after.version, after.entity.stream_offset) == \
            (before.entity.state, before.version, before.entity.stream_offset)
    finally:
        db.close()


def test_cores_own_restart_halt_pauses_an_isolated_execution_without_an_exit():
    db, who, eid, _ = _seeded('PAUSING')
    try:
        db.writer.execute(X.record_end, {'actor': who, 'execution_id': eid, 'exit_code': None,
                                         'core_halt': True, 'isolated': True})
        assert _row(db, entities.Execution, eid).entity.state == 'PAUSED'
    finally:
        db.close()


#: T-026 (T-025 C1): (isolated, the hand-off's stop reason, exit code, killed, charged)
#: of an end observed in HANDING_OFF that is not a clean isolated hand-off
HANDOFF_ACCOUNTING = [
    (True, cause, code, killed, False)
    for cause in X.HANDOFF_CAUSES + ('handoff_user',)
    for code, killed in ((1, False), (None, False), (0, True), (None, True))
] + [
    # a stop reason outside UNCHARGED is charged as before
    (True, 'workspace', 1, False, True),
    (True, None, None, True, True),
    # ordinary direct callers keep the charge rule they had
    (False, 'pressure', 1, False, True),
    (False, 'handoff_user', None, True, True),
]


@pytest.mark.parametrize('isolated,cause,code,killed,charged', HANDOFF_ACCOUNTING)
def test_an_isolated_end_of_a_handoff_core_asked_for_spends_no_attempt(isolated, cause, code,
                                                                       killed, charged):
    db, who, eid, tid = _seeded('HANDING_OFF', stop_reason=cause, max_attempts=1)
    try:
        db.writer.execute(X.record_end, {'actor': who, 'execution_id': eid, 'exit_code': code,
                                         'killed': killed, 'isolated': isolated})
        e = _row(db, entities.Execution, eid).entity
        assert (e.state, e.charged, e.stop_reason) == ('ENDED_ERROR', charged, cause)
        # one attempt in the budget: a charged end spends it, an uncharged one retries
        assert _row(db, entities.Task, tid).entity.state == ('FAILED' if charged else 'READY')
        from archeus.infra.db import rows
        with db.read() as r:                    # never a continuation from record_end
            assert [x.entity.id for x in rows.where(r, entities.Execution, task_id=tid)] == [eid]
    finally:
        db.close()


@pytest.mark.parametrize('state,code', [('RUNNING', 1), ('PAUSING', 1), ('PAUSING', None)])
def test_an_isolated_end_outside_a_handoff_keeps_its_charge(state, code):
    db, who, eid, tid = _seeded(state, stop_reason='pressure', max_attempts=1)
    try:
        db.writer.execute(X.record_end, {'actor': who, 'execution_id': eid, 'exit_code': code,
                                         'isolated': True})
        e = _row(db, entities.Execution, eid).entity
        assert (e.state, e.charged) == ('ENDED_ERROR', True)
        assert _row(db, entities.Task, tid).entity.state == 'FAILED'
    finally:
        db.close()


# ── T-021 D1: one isolation decision, before the workspace and the inventory ──

def _spawn_rig(monkeypatch, tmp_path, decide=False, authority='present', opt_ins=None,
               scenario=None, project=None, mode='worktree', git=None, staged=None):
    """manager._spawn (and _resume) on fakes, every step landing in one ordered log.
    *decide* is what the node's isolation authority answers, or an exception it raises.
    The real `_workspace` runs; *project* is the project's root, *git* what the node's
    git probes of it answer. The stager is faked, so no installed runtime is read:
    *staged* is the error it raises, or None for a stage under tmp_path."""
    from archeus.core.execution import manager as M
    log = []
    stage_dir = str(tmp_path / 'home' / 'runtime' / ('a' * 64))

    def stage(source_root, hook_path):
        log.append(('stage', source_root, hook_path))
        if staged is not None:
            raise staged
        return stage_dir
    monkeypatch.setattr(M.staging, 'stage', stage)

    class Sys:
        # these tests pin the manager's ordering, the same everywhere; off Windows it
        # would refuse an isolated execution before any of it
        platform = 'win32'

        def __getattr__(self, name):
            return getattr(sys, name)
    monkeypatch.setattr(M, 'sys', Sys())

    class Authority:
        def requested(self, execution_id, adapter):
            log.append(('requested', execution_id, adapter))
            if isinstance(decide, Exception):
                raise decide
            return decide

    class Node:
        def disarmed(self):
            return False

        def git_head(self, workdir):
            return None

        def spawn(self, adapter, spec, **kw):
            log.append(('spawn', spec, kw))
            return SimpleNamespace(pid=1, create_time=1.0)

        def git_branch(self, root):
            log.append(('git_branch', root))
            return (git or {}).get('branch')

        def branch_exists(self, root, branch):
            log.append(('branch_exists', root, branch))
            return (git or {}).get('exists', False)

        def add_worktree(self, root, path, branch, base='HEAD'):
            log.append(('add_worktree', root, branch, base))
            return path

    class Adapter:
        id = 'fake'

        def discover(self):
            return SimpleNamespace(installed=True)

        def capabilities(self, _):
            return SimpleNamespace(capabilities=('resume',))

        def inventory(self, spec, **kw):
            log.append(('inventory', kw))

    def workspace(e, mission, t, **kw):
        log.append(('workspace', kw))
        return ExecutionManager._workspace(m, e, mission, t, **kw)

    def get(r, kind, id_):
        if kind is entities.Project:
            return SimpleNamespace(entity=SimpleNamespace(root_paths=[project]))
        return SimpleNamespace(entity=task)

    def do(command, **kw):
        log.append((command.__name__, kw))
        return {'refused': False}

    node, adapter = Node(), Adapter()
    if authority == 'present':
        node.isolation = Authority()
    elif authority == 'None':
        node.isolation = None
    m = ExecutionManager.__new__(ExecutionManager)
    m.registry = SimpleNamespace(get=lambda hid: adapter)
    m.db = SimpleNamespace(read=contextlib.nullcontext)
    m.node, m._procs, m._do, m._workspace = node, {}, do, workspace
    m._brief = lambda *a: 'brief'      # read from rows these stand-ins do not hold
    m.scenarios = {'t1': scenario} if scenario else {}
    m.policy = m.missions = m.router = None
    m._reload = lambda e: e
    task = SimpleNamespace(title='T', key='t1', kind='code', estimate=None, action_classes=(),
                           workspace_mode=mode)
    monkeypatch.setattr(M.resources, 'terms_permit', lambda r, a: True)
    monkeypatch.setattr(M.rows, 'get', get)
    monkeypatch.setattr(M.optins, 'effective', lambda r, **kw: dict(opt_ins or {}))
    monkeypatch.setattr(M.optins, 'pins', lambda r, **kw: ())
    e = SimpleNamespace(id=ids.new_id('execution'), harness_id='fake', task_id='t',
                        account_id=None, route_decision_id=None, process_seq=0,
                        handoff_from=None, attempt=1, model=None, effort=None,
                        adapter_state={'session': 's1'}, isolated=None)
    mission = SimpleNamespace(objective='o', resource_preferences=None, id=MSN,
                              project_id=PRJ if project else None)
    return m, e, mission, adapter, log


def test_off_windows_an_isolated_execution_is_refused_before_anything_is_made(
        monkeypatch, tmp_path):
    from archeus.core.execution import manager as M
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, True)
    monkeypatch.setattr(M.sys, 'platform', 'linux')
    assert m._spawn(e, mission) is True
    assert _steps(log) == ['requested', 'refuse']
    assert log[-1][1]['reason'] == 'isolation needs Windows; this host is linux'


@pytest.mark.parametrize('field', [True, False, None])
@pytest.mark.parametrize('record', [True, False])
def test_a_resume_without_its_isolation_record_is_refused_before_the_decision(
        monkeypatch, tmp_path, field, record):
    # T-037 rule 4: recorded isolated, record gone -> refused before anything is decided,
    # made or inventoried; every other combination keeps the T-023 order
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, decide=bool(field))
    m.node.isolation_record = lambda eid: object() if record else None
    e.process_seq, e.isolated = 1, field
    assert m._resume(e, mission) is True
    if field is True and not record:
        assert _steps(log) == ['resume_checked', 'refuse']
        assert log[1][1]['stop_reason'] == 'binding'
        assert 'isolation record is gone' in log[1][1]['reason']
    else:
        assert _steps(log)[:2] == ['resume_checked', 'requested'] and 'workspace' in _steps(log)
        assert 'refuse' not in _steps(log)


def _steps(log):
    return [x[0] for x in log]


@pytest.mark.parametrize('decide', [False, True])
def test_isolation_is_decided_once_before_the_workspace_and_the_inventory(
        monkeypatch, tmp_path, decide):
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, decide)
    assert m._spawn(e, mission) is True
    assert _steps(log) == ['requested'] + ['stage'] * decide + [
        'workspace', 'inventory', 'prepare_process', 'spawn', 'record_process']
    assert log[0][1:] == (e.id, adapter)
    (_, spec, kw), = [x for x in log if x[0] == 'spawn']
    assert kw == {'resume_state': None, 'isolated': decide}
    assert [x[1] for x in log if x[0] == 'inventory'] == [{'isolated': decide}]
    assert [x[1]['isolated'] for x in log if x[0] == 'prepare_process'] == [decide]
    assert spec.isolation is None               # the node, not the manager, isolates the spec


@pytest.mark.parametrize('decide', [False, True])
def test_a_resume_takes_the_same_single_decision(monkeypatch, tmp_path, decide):
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, decide)
    e.process_seq = 1
    assert m._resume(e, mission) is True
    assert _steps(log).count('requested') == 1
    assert _steps(log).index('requested') < _steps(log).index('workspace')
    (_, spec, kw), = [x for x in log if x[0] == 'spawn']
    assert kw == {'resume_state': {'session': 's1'}, 'isolated': decide}
    assert [x[1]['isolated'] for x in log if x[0] == 'prepare_process'] == [decide]
    assert spec.process_seq == 2


@pytest.mark.parametrize('err', [OSError('unreadable'), ValueError('malformed id')])
def test_an_isolation_decision_that_raises_starts_nothing(monkeypatch, tmp_path, err):
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, err)
    assert m._spawn(e, mission) is True
    assert _steps(log) == ['requested', 'refuse']
    assert log[1][1]['stop_reason'] == 'spawn'                  # O7 (T-106)
    assert type(err).__name__ in log[1][1]['reason']


@pytest.mark.parametrize('authority', ['absent', 'None'])
def test_a_node_without_an_isolation_authority_spawns_unisolated_as_today(
        monkeypatch, tmp_path, authority):
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, authority=authority)
    assert m._spawn(e, mission) is True
    assert _steps(log) == ['workspace', 'inventory', 'prepare_process', 'spawn',
                           'record_process']
    (_, spec, kw), = [x for x in log if x[0] == 'spawn']
    assert kw == {'resume_state': None, 'isolated': False}
    assert [x[1] for x in log if x[0] == 'inventory'] == [{'isolated': False}]
    assert [x[1]['isolated'] for x in log if x[0] == 'prepare_process'] == [False]
    assert (spec.workdir, spec.isolation) == (paths.ExecPaths(e.id).work, None)


@pytest.mark.parametrize('decide', [False, True])
def test_no_spec_or_environment_value_decides_isolation(monkeypatch, tmp_path, decide):
    claim = 'unisolated' if decide else '1'
    for k in ('ARCHEUS_ISOLATED', 'ARCHEUS_ISOLATION', 'ISOLATED'):
        monkeypatch.setenv(k, claim)
    shaped = {'isolated': not decide, 'isolation': claim}
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, decide, opt_ins=shaped,
                                             scenario=shaped)
    assert m._spawn(e, mission) is True
    (_, spec, kw), = [x for x in log if x[0] == 'spawn']
    assert kw['isolated'] is decide
    assert (spec.task_contract['fake_scenario'], spec.opt_ins) == (shaped, shaped)  # it got in


# ── T-027 (T-016 W2): an isolated execution never works in the user's project ──

GIT = {'on a branch': {'branch': 'main'},
       'detached HEAD or not a repository': {'branch': None},
       'mission branch and worktree exist': {'branch': 'main', 'exists': True}}


def _run(m, e, mission, resume, log):
    """A first process, or a resume; the resume's own check is taken off the log."""
    if not resume:
        return m._spawn(e, mission)
    e.process_seq = 1
    done = m._resume(e, mission)
    assert _steps(log).count('resume_checked') == 1
    log[:] = [x for x in log if x[0] != 'resume_checked']
    return done


BASE, OTHER = 'a' * 40, 'b' * 40
PROBES = ('git_branch', 'branch_exists', 'add_worktree')


def _seed_rig(monkeypatch, tmp_path, mode='worktree', git=None, base=None, store=None):
    """An isolated project execution on the real `_workspace` and `_seeded`, with the
    node's store seams faked into the same ordered log. *base* is what Core's own records
    give a retry (None: a first attempt); *store* is {seam: the message it refuses with}."""
    from archeus.node.local import StoreError
    repo = str(tmp_path / 'repo')
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, True, project=repo,
                                             mode=mode, git=git)
    work, refuse = paths.ExecPaths(e.id).work, dict(store or {})

    def seam(name, result=None):
        def call(*args, **kw):
            log.append((name,) + args + (kw,))
            if name in refuse:
                raise StoreError(refuse[name])
            return result
        return call
    m.node.resolve_base = seam('resolve_base', ('refs/heads/main', BASE))
    m.node.store_fetch = seam('store_fetch', BASE)
    m.node.store_seed_ref = seam('store_seed_ref', base)
    m.node.seed_workspace = seam('seed_workspace', work)
    m._store_inputs = lambda e: (PRJ, ['recorded'])
    monkeypatch.setattr(X, 'seed_base', lambda r, e: base)
    return m, e, mission, repo, work, log


@pytest.mark.parametrize('git', list(GIT))
@pytest.mark.parametrize('mode', ['in_place', 'worktree'])
def test_an_isolated_first_process_is_seeded_from_the_store_and_never_runs_in_the_root(
        monkeypatch, tmp_path, mode, git):
    m, e, mission, repo, work, log = _seed_rig(monkeypatch, tmp_path, mode, GIT[git])
    assert m._spawn(e, mission) is True
    branch = 'archeus/%s.t1' % MSN
    assert _steps(log) == ['requested', 'stage', 'workspace', 'resolve_base', 'store_fetch',
                           'seed_workspace', 'inventory', 'prepare_process', 'spawn',
                           'record_process']
    by = {x[0]: x for x in log}
    assert by['resolve_base'][1:] == (repo, 'archeus/%s' % MSN, {'workdirs': ['recorded']})
    assert by['store_fetch'][1:] == (PRJ, repo, 'refs/heads/main', BASE,
                                     'refs/archeus/exec/%s/seed' % e.id,
                                     {'workdirs': ['recorded']})
    assert by['seed_workspace'][1:] == (PRJ, e.id, BASE, branch, {'workdirs': ['recorded']})
    assert not [x for x in log if x[0] in PROBES]       # the root is never probed or linked
    prep = by['prepare_process'][1]
    assert (prep['workdir'], prep['branch'], prep['seed_revision'], prep['isolated']) == (
        work, branch, BASE, True)
    (_, spec, kw), = [x for x in log if x[0] == 'spawn']
    assert spec.workdir == work != repo and kw['isolated'] is True


def test_a_retry_or_continuation_is_seeded_from_the_base_core_recorded(monkeypatch, tmp_path):
    m, e, mission, repo, work, log = _seed_rig(monkeypatch, tmp_path, base=OTHER)
    assert m._spawn(e, mission) is True
    assert _steps(log)[3:6] == ['store_seed_ref', 'seed_workspace', 'inventory']
    assert [x for x in log if x[0] == 'store_seed_ref'][0][1:] == (PRJ, e.id, OTHER,
                                                                  {'workdirs': ['recorded']})
    assert [x for x in log if x[0] == 'seed_workspace'][0][3] == OTHER
    assert not [x for x in log if x[0] in ('resolve_base', 'store_fetch')]   # refs not re-read
    assert [x for x in log if x[0] == 'prepare_process'][0][1]['seed_revision'] == OTHER


def test_a_continuation_with_nothing_to_continue_is_a_charged_import_failure_with_no_spawn(
        monkeypatch, tmp_path):
    m, e, mission, repo, work, log = _seed_rig(monkeypatch, tmp_path)

    def refused(r, e):
        raise X.SeedRefused('%s continues x, which has no import' % e.id, 'import')
    monkeypatch.setattr(X, 'seed_base', refused)
    assert m._spawn(e, mission) is True
    assert _steps(log) == ['requested', 'stage', 'workspace', 'refuse']
    kw = log[-1][1]
    assert (kw['stop_reason'], kw['failure_class']) == ('workspace', 'import')
    assert kw['reason'].startswith('no seed: ')


@pytest.mark.parametrize('seam', ['resolve_base', 'store_fetch', 'seed_workspace'])
def test_a_root_that_is_not_a_repository_or_a_store_that_refuses_starts_nothing(
        monkeypatch, tmp_path, seam):
    m, e, mission, repo, work, log = _seed_rig(monkeypatch, tmp_path,
                                               store={seam: 'not a repository Core may read'})
    assert m._spawn(e, mission) is True
    assert _steps(log)[-1] == 'refuse' and log[-1][1]['stop_reason'] == 'workspace'
    assert log[-1][1]['reason'].startswith('no workspace: not a repository')
    assert not {'inventory', 'prepare_process', 'spawn', 'record_process'} & set(_steps(log))
    assert not [x for x in log if x[0] in PROBES]


def test_a_node_whose_fetch_is_not_accepted_starts_nothing(monkeypatch, tmp_path):
    m, e, mission, repo, work, log = _seed_rig(monkeypatch, tmp_path)
    assert LocalNode.store_fetch_accepted is False
    m.node.store_fetch = LocalNode.store_fetch          # the real gate, in front of the real call
    assert m._spawn(e, mission) is True
    assert _steps(log) == ['requested', 'stage', 'workspace', 'resolve_base', 'refuse']
    assert 'no fetch into a store' in log[-1][1]['reason']


def _resumed(monkeypatch, tmp_path, **recorded):
    m, e, mission, repo, work, log = _seed_rig(monkeypatch, tmp_path)
    os.makedirs(work, exist_ok=True)
    e.seed_revision, e.workdir, e.branch = BASE, work, 'archeus/%s.t1' % MSN
    for k, v in recorded.items():
        setattr(e, k, v)
    return m, e, mission, work, log


def test_a_resume_keeps_the_recorded_workspace_and_base_and_resolves_nothing(
        monkeypatch, tmp_path):
    m, e, mission, work, log = _resumed(monkeypatch, tmp_path)
    assert _run(m, e, mission, True, log) is True
    assert _steps(log) == ['requested', 'stage', 'workspace', 'inventory', 'prepare_process',
                           'spawn', 'record_process']
    prep = [x for x in log if x[0] == 'prepare_process'][0][1]
    assert (prep['workdir'], prep['seed_revision']) == (work, BASE)
    assert prep['branch'] == 'archeus/%s.t1' % MSN


@pytest.mark.parametrize('lost', [{'seed_revision': None}, {'workdir': 'elsewhere'}, 'gone'])
def test_a_resume_without_its_recorded_seed_or_workspace_is_refused_with_no_spawn(
        monkeypatch, tmp_path, lost):
    m, e, mission, work, log = _resumed(monkeypatch, tmp_path, **(lost if isinstance(
        lost, dict) else {}))
    if lost == 'gone':
        os.rmdir(work)
    assert _run(m, e, mission, True, log) is True
    assert _steps(log)[-1] == 'refuse' and log[-1][1]['stop_reason'] == 'workspace'
    assert 'seeded workspace it recorded is gone' in log[-1][1]['reason']
    assert not {'resolve_base', 'store_fetch', 'seed_workspace', 'spawn'} & set(_steps(log))


@pytest.mark.parametrize('decide', [False, True])
def test_a_project_less_execution_keeps_its_own_workspace_across_a_resume(
        monkeypatch, tmp_path, decide):
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, decide)
    assert m._spawn(e, mission) is True
    work = paths.ExecPaths(e.id).work
    open(os.path.join(work, 'notes.txt'), 'w').close()
    assert _run(m, e, mission, True, log) is True
    assert [x[1].workdir for x in log if x[0] == 'spawn'] == [work, work]
    assert os.listdir(work) == ['notes.txt']
    assert 'git_branch' not in _steps(log)


@pytest.mark.parametrize('resume', [False, True])
def test_an_unisolated_in_place_execution_still_runs_in_the_project_root(
        monkeypatch, tmp_path, resume):
    root = str(tmp_path / 'repo')
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, False, project=root,
                                             mode='in_place', git={'branch': 'main'})
    assert _run(m, e, mission, resume, log) is True
    assert _steps(log) == ['requested', 'workspace', 'git_branch', 'inventory',
                           'prepare_process', 'spawn', 'record_process']
    (prep,) = [x[1] for x in log if x[0] == 'prepare_process']
    assert (prep['workdir'], prep['branch']) == (root, 'main')


@pytest.mark.parametrize('resume', [False, True])
@pytest.mark.parametrize('exists', [False, True])
def test_an_unisolated_worktree_execution_still_gets_its_linked_worktree(
        monkeypatch, tmp_path, exists, resume):
    root = str(tmp_path / 'repo')
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, False, project=root,
                                             git={'branch': 'main', 'exists': exists})
    assert _run(m, e, mission, resume, log) is True
    assert _steps(log) == ['requested', 'workspace', 'git_branch', 'branch_exists',
                           'add_worktree', 'inventory', 'prepare_process', 'spawn',
                           'record_process']
    (add,) = [x for x in log if x[0] == 'add_worktree']
    assert add[1:] == (root, 'archeus/%s.t1' % MSN, 'archeus/%s' % MSN if exists else 'HEAD')
    (prep,) = [x[1] for x in log if x[0] == 'prepare_process']
    assert prep['branch'] == 'archeus/%s.t1' % MSN and prep['workdir'] != root


# ── T-032 (T-031 E2): an isolated execution's hook runs in isolated mode ──

@pytest.mark.parametrize('resume', [False, True])
@pytest.mark.parametrize('decide', [False, True])
def test_an_isolated_executions_hook_runs_in_isolated_mode(monkeypatch, tmp_path, decide,
                                                           resume):
    from archeus.core.execution.manager import HOOK
    from archeus.harnesses.claude_code import adapter as cc
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, decide)
    assert _run(m, e, mission, resume, log) is True
    assert _steps(log).count('requested') == 1          # the one decision, never re-asked
    (_, spec, kw), = [x for x in log if x[0] == 'spawn']
    stage = str(tmp_path / 'home' / 'runtime' / ('a' * 64))
    want = ((os.path.join(stage, 'python.exe'), '-I', os.path.join(stage, 'hook.py'))
            if decide else (sys.executable, HOOK))
    assert spec.hook_settings == want
    # the Claude Code settings file carries it as it carries the rest: each part quoted
    with open(cc.ClaudeCodeAdapter(exe='claude')._settings(spec), encoding='utf-8') as f:
        hooks = json.load(f)['hooks']
    cmd = ' '.join('"%s"' % part for part in want)
    assert {h['hooks'][0]['command'] for h in hooks['PreToolUse'] + hooks['PreCompact']} == {cmd}


# ── T-040 (C4b): the isolated hook runs from Core's verified stage ──

@pytest.mark.parametrize('resume', [False, True])
def test_every_isolated_process_stages_from_the_real_install_never_a_venv(
        monkeypatch, tmp_path, resume):
    from archeus.core.execution.manager import HOOK
    base_prefix, venv = str(tmp_path / 'install'), str(tmp_path / 'venv' / 'Scripts')
    monkeypatch.setattr(sys, 'base_prefix', base_prefix)
    monkeypatch.setattr(sys, 'executable', os.path.join(venv, 'python.exe'))
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, True)
    assert _run(m, e, mission, resume, log) is True
    # once per process, a resume's included: verified again, never a cached answer
    assert [x for x in log if x[0] == 'stage'] == [('stage', base_prefix, HOOK)]
    assert _steps(log).index('stage') == _steps(log).index('requested') + 1
    (_, spec, kw), = [x for x in log if x[0] == 'spawn']
    assert not [p for p in spec.hook_settings if p.startswith((venv, base_prefix))]


@pytest.mark.parametrize('resume', [False, True])
def test_an_ordinary_process_never_stages(monkeypatch, tmp_path, resume):
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, False)
    assert _run(m, e, mission, resume, log) is True
    assert 'stage' not in _steps(log)


@pytest.mark.parametrize('resume', [False, True])
@pytest.mark.parametrize('err', [OSError('copy failed'), PermissionError('denied')])
def test_a_stage_that_cannot_be_made_or_verified_starts_nothing_uncharged(
        monkeypatch, tmp_path, resume, err):
    from archeus.node.staging import StageError
    for failure in (err, StageError('the stage differs from its manifest')):
        m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, True, staged=failure)
        assert _run(m, e, mission, resume, log) is True
        assert _steps(log) == ['requested', 'stage', 'refuse']   # no workspace, inventory,
        assert log[2][1]['stop_reason'] == 'spawn'               # preparation or spawn
        assert 'hook runtime could not be staged' in log[2][1]['reason']



# ── PV-20 K2 (T-049 §2, §7; T-030 §3.3 Q2 answered A): the recorded seed ──────

SEED, OTHER = 'a' * 40, 'b' * 40


def _prep(db, eid, seed, seq, isolated=True):
    from archeus.core.domain.values import Ref
    return db.writer.execute(X.prepare_process, {
        'actor': Ref('system', ids.new_id('principal')), 'execution_id': eid,
        'token_digest': '0' * 64, 'workdir': 'w', 'branch': None, 'process_seq': seq,
        'isolated': isolated, 'seed_revision': seed})


def test_the_seed_is_recorded_once_at_the_first_preparation(monkeypatch):
    monkeypatch.setattr(X, 'binding', lambda conn, e: None)
    db, who, eid, _ = _seeded('INTENT')
    try:
        assert _prep(db, eid, SEED, 1)['refused'] is None
        assert _row(db, entities.Execution, eid).entity.seed_revision == SEED
        assert _prep(db, eid, SEED, 2)['refused'] is None          # the same one: kept
        out = _prep(db, eid, OTHER, 3)
        assert 'its seed changed' in out['refused']
        e = _row(db, entities.Execution, eid).entity
        assert (e.seed_revision, e.charged, e.stop_reason) == (SEED, False, 'binding')
        with db.read() as r:
            got = [ev['payload']['seed_revision']
                   for ev in _events(r, eid, 'execution.prepared')]
        assert got == [SEED, SEED]
    finally:
        db.close()


def _events(r, eid, type_):
    from archeus.core.application import queries
    return [ev for ev in queries.events(r) if ev['type'] == type_
            and ev['subject']['id'] == eid]


@pytest.mark.parametrize('recorded,passed', [(SEED, OTHER), (SEED, None), (None, SEED)])
def test_a_resume_under_another_seed_ends_it_uncharged(recorded, passed):
    db, who, eid, tid = _seeded('PAUSED', isolated=True, process_seq=1, seed_revision=recorded)
    try:
        out = _prep(db, eid, passed, 2)
        assert 'its seed changed' in out['refused']
        e = _row(db, entities.Execution, eid).entity
        assert (e.state, e.stop_reason, e.charged) == ('ENDED_KILLED', 'binding', False)
        assert (e.seed_revision, e.process_seq) == (recorded, 1)
        assert _row(db, entities.Task, tid).entity.state == 'READY'
    finally:
        db.close()


@pytest.mark.parametrize('recorded', [SEED, None])
def test_a_resume_under_the_recorded_seed_or_a_legacy_row_passes_the_comparison(recorded):
    # no dispatch decision is seeded, so the binding refuses next: its reason, not
    # the seed's, shows the comparison let it through; a legacy None row stays None
    db, who, eid, _ = _seeded('PAUSED', isolated=True, process_seq=1, seed_revision=recorded)
    try:
        out = _prep(db, eid, recorded, 2)
        assert out['refused'] and 'seed' not in out['refused']
        assert _row(db, entities.Execution, eid).entity.seed_revision == recorded
    finally:
        db.close()


@pytest.mark.parametrize('bad', ['A' * 40, 'a' * 39, 'a' * 41, 'a' * 63, 'g' * 40, 'HEAD',
                                 'refs/heads/main', 1, b'a' * 40])
def test_the_seed_is_a_commit_id_or_unknown(bad):
    kw = dict(id=ids.new_id('execution'), task_id=ids.new_id('task'),
              mission_id=ids.new_id('mission'))
    with pytest.raises(ValueError):
        entities.Execution(**kw, seed_revision=bad)
    assert entities.Execution(**kw, seed_revision='a' * 64).seed_revision == 'a' * 64
    body = entities.Execution(**kw).to_dict()
    body.pop('seed_revision', None)
    assert entities.Execution.from_dict(body).seed_revision is None
    db, who, eid, _ = _seeded('INTENT')
    try:
        with pytest.raises(ValueError):
            _prep(db, eid, bad, 1)
        assert _row(db, entities.Execution, eid).entity.process_seq == 0
    finally:
        db.close()


def _attempts(db, eid, *rows_):
    """More executions of *eid*'s task: (attempt, seed, handoff_from)."""
    from archeus.core.domain.events import new_event
    from archeus.core.domain.values import Ref
    first, who = _row(db, entities.Execution, eid).entity, Ref('system', ids.new_id('principal'))
    made = []

    def run(tx, **_):
        for attempt, seed, handoff in rows_:
            e = entities.Execution(id=ids.new_id('execution'), task_id=first.task_id,
                                   mission_id=first.mission_id, plan_id=first.plan_id,
                                   attempt=attempt, state='INTENT', seed_revision=seed,
                                   handoff_from=handoff)
            tx.insert(e, actor=who)
            made.append(e)
        tx.append(new_event('mission.updated', Ref('mission', first.mission_id), who,
                            payload={}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})
    return made


def test_a_first_attempt_has_no_recorded_base_and_a_retry_takes_the_latest_earlier_seed():
    db, who, eid, _ = _seeded('ENDED_ERROR', seed_revision=SEED)
    try:
        with db.read() as r:
            assert X.seed_base(r, _row(db, entities.Execution, eid).entity) is None
        unseeded, latest, retry, after = _attempts(db, eid, (2, None, None), (3, OTHER, None),
                                                   (4, None, None), (5, None, None))
        with db.read() as r:
            assert X.seed_base(r, unseeded) == SEED     # the user's refs are not re-read
            assert X.seed_base(r, retry) == OTHER       # the latest, not the first
            assert X.seed_base(r, after) == OTHER       # one never seeded is skipped
    finally:
        db.close()


def test_a_continuation_without_its_predecessors_import_is_refused_as_class_import():
    db, who, eid, _ = _seeded('ENDED_HANDOFF', seed_revision=SEED)
    try:
        (cont,) = _attempts(db, eid, (2, None, eid))
        with db.read() as r, pytest.raises(X.SeedRefused) as err:
            X.seed_base(r, cont)
        assert err.value.failure_class == 'import' and 'no import' in str(err.value)
    finally:
        db.close()


@pytest.mark.parametrize('max_attempts,task_state,failure_class', [(1, 'FAILED', 'import'),
                                                                   (2, 'READY', None)])
def test_a_no_import_refusal_is_charged_and_fails_the_last_attempt_as_import(
        max_attempts, task_state, failure_class):
    from archeus.core.domain.values import Ref
    db, who, eid, tid = _seeded('INTENT', max_attempts=max_attempts)
    try:
        db.writer.execute(X.refuse, {'actor': Ref('system', ids.new_id('principal')),
                                     'execution_id': eid, 'stop_reason': 'workspace',
                                     'reason': 'no seed: no import', 'failure_class': 'import'})
        e, t = _row(db, entities.Execution, eid).entity, _row(db, entities.Task, tid).entity
        assert (e.state, e.charged) == ('ABANDONED', True)
        assert (t.state, t.failure_class) == (task_state, failure_class)
    finally:
        db.close()


def test_any_other_refusal_still_fails_the_last_attempt_as_execution():
    from archeus.core.domain.values import Ref
    db, who, eid, tid = _seeded('INTENT', max_attempts=1)
    try:
        db.writer.execute(X.refuse, {'actor': Ref('system', ids.new_id('principal')),
                                     'execution_id': eid, 'stop_reason': 'workspace',
                                     'reason': 'no workspace'})
        assert _row(db, entities.Task, tid).entity.failure_class == 'execution'
    finally:
        db.close()



# ── PV-20 K3 (T-051 §5, §7; T-030 §3.3 Q2 answered A): the recorded import ────

IMP = 'c' * 40


def _end(db, who, eid, **kw):
    return db.writer.execute(X.record_end, dict({'actor': who, 'execution_id': eid,
                                                 'exit_code': 0, 'isolated': True}, **kw))


@pytest.mark.parametrize('bad', ['C' * 40, 'c' * 39, 'c' * 64, 'HEAD', 1])
def test_the_import_is_a_sha1_commit_id_or_unknown(bad):
    kw = dict(id=ids.new_id('execution'), task_id=ids.new_id('task'),
              mission_id=ids.new_id('mission'))
    with pytest.raises(ValueError):
        entities.Execution(**kw, import_revision=bad)
    body = entities.Execution(**kw).to_dict()
    body.pop('import_revision', None)
    assert entities.Execution.from_dict(body).import_revision is None


def test_a_clean_end_records_its_import_in_the_same_transaction():
    db, who, eid, tid = _seeded('RUNNING', isolated=True, seed_revision=SEED)
    try:
        _end(db, who, eid, import_revision=IMP)
        e = _row(db, entities.Execution, eid).entity
        assert (e.state, e.import_revision, e.charged) == ('ENDED_OK', IMP, True)
        assert _row(db, entities.Task, tid).entity.state == 'VERIFYING'
        with db.read() as r:
            (ev,) = _events(r, eid, 'execution.ended')
        assert ev['payload']['import_revision'] == IMP
    finally:
        db.close()


@pytest.mark.parametrize('max_attempts,task_state,failure_class', [(1, 'FAILED', 'import'),
                                                                   (2, 'READY', None)])
def test_a_clean_end_without_its_import_stands_and_is_charged_as_import(
        max_attempts, task_state, failure_class):
    db, who, eid, tid = _seeded('RUNNING', isolated=True, seed_revision=SEED,
                                max_attempts=max_attempts)
    try:
        _end(db, who, eid, no_import='not quiescent: 1 process(es) still in its Job')
        e, t = _row(db, entities.Execution, eid).entity, _row(db, entities.Task, tid).entity
        assert (e.state, e.import_revision, e.charged) == ('ENDED_OK', None, True)
        assert (t.state, t.failure_class) == (task_state, failure_class)
        with db.read() as r:
            reasons = [ev['payload'].get('reason') or '' for ev in queries.events(r)
                       if ev['subject']['id'] == tid]
        assert any('no import: not quiescent' in x for x in reasons)
    finally:
        db.close()


def test_an_unseeded_clean_end_has_nothing_to_import_and_succeeds():
    db, who, eid, tid = _seeded('RUNNING', isolated=True)
    try:
        _end(db, who, eid)
        assert _row(db, entities.Task, tid).entity.state == 'VERIFYING'
        with pytest.raises(ValueError, match='never seeded'):
            db2, who2, eid2, _ = _seeded('RUNNING', isolated=True)
            try:
                _end(db2, who2, eid2, import_revision=IMP)
            finally:
                db2.close()
    finally:
        db.close()


@pytest.mark.parametrize('kw', [{'exit_code': 1}, {'killed': True}, {'halted': True}])
def test_only_a_clean_end_imports(kw):
    db, who, eid, _ = _seeded('RUNNING', isolated=True, seed_revision=SEED)
    try:
        before = _row(db, entities.Execution, eid)
        with pytest.raises(ValueError, match='only a clean end'):
            _end(db, who, eid, import_revision=IMP, **kw)
        assert _row(db, entities.Execution, eid).version == before.version
    finally:
        db.close()


@pytest.mark.parametrize('kw', [{'exit_code': 1}, {'killed': True}])
def test_an_unclean_end_needs_no_import_and_keeps_its_own_class(kw):
    db, who, eid, tid = _seeded('RUNNING', isolated=True, seed_revision=SEED, max_attempts=1)
    try:
        _end(db, who, eid, **kw)
        assert _row(db, entities.Task, tid).entity.failure_class == 'execution'
    finally:
        db.close()


def test_an_import_is_written_once():
    db, who, eid, _ = _seeded('RUNNING', isolated=True, seed_revision=SEED,
                              import_revision=IMP)
    try:
        with pytest.raises(ValueError, match='already recorded'):
            _end(db, who, eid, import_revision='d' * 40)
        with pytest.raises(ValueError, match='already recorded'):
            _end(db, who, eid)
        assert _row(db, entities.Execution, eid).entity.import_revision == IMP
    finally:
        db.close()


@pytest.mark.parametrize('state', ['STOPPING', 'PAUSING', 'ENDED_KILLED'])
def test_a_lost_race_records_no_import(state):
    """The row left RUNNING after the route was captured: a LOST_RACE, which the
    pass already handles, and nothing of the end is written."""
    db, who, eid, _ = _seeded(state, isolated=True, seed_revision=SEED)
    try:
        before = _row(db, entities.Execution, eid)
        with pytest.raises(X.lifecycle.IllegalTrigger):
            _end(db, who, eid, import_revision=IMP)
        after = _row(db, entities.Execution, eid)
        assert (after.version, after.entity.import_revision) == (before.version, None)
    finally:
        db.close()


@pytest.mark.parametrize('outcome', [{'import_revision': IMP},
                                     {'no_import': 'its isolation record is gone'}])
@pytest.mark.parametrize('state', ['STOPPING', 'PAUSING'])
def test_a_route_that_moved_records_neither_import_outcome(state, outcome):
    """The manager captured a running clean end and imported (or failed to); the
    row moved first. Neither outcome is recorded: a lost race, nothing written, so
    the pass records the end the row is in now."""
    db, who, eid, _ = _seeded(state, isolated=True, seed_revision=SEED)
    try:
        before = _row(db, entities.Execution, eid)
        with pytest.raises(X.lifecycle.IllegalTrigger):
            _end(db, who, eid, **outcome)
        after = _row(db, entities.Execution, eid)
        assert (after.version, after.entity.charged) == (before.version, before.entity.charged)
    finally:
        db.close()


@pytest.mark.parametrize('state,output,want', [('RUNNING', False, True), ('STARTING', True, True),
                                               ('STARTING', False, False),
                                               ('STOPPING', True, False)])
def test_one_classification_decides_the_import_route(state, output, want):
    assert X.imports(state, 0, False, False, output) is want
    assert X.imports(state, 1, False, False, output) is False
    assert X.imports(state, 0, True, False, output) is False
    assert X.imports(state, 0, False, True, output) is False


def test_an_imported_end_records_what_the_import_left_out():
    db, who, eid, _ = _seeded('RUNNING', isolated=True, seed_revision=SEED)
    try:
        _end(db, who, eid, import_revision=IMP,
             facts={'import_counts': {'deleted': 2, 'dropped_dirs': 1}})
        with db.read() as r:
            (ev,) = _events(r, eid, 'execution.ended')
        assert ev['payload']['import_counts'] == {'deleted': 2, 'dropped_dirs': 1}
    finally:
        db.close()


def test_each_origin_kind_reaches_the_ended_event_and_an_old_end_has_none():
    from archeus.core.execution import origin
    changed = ['A new.py', 'M src/a.py', 'D old.py', 'A .git/hooks/pre-commit',
               'M .mcp.json']
    db, who, eid, _ = _seeded('RUNNING', isolated=True, seed_revision=SEED)
    try:
        _end(db, who, eid, import_revision=IMP,
             facts=dict(origin.classify(changed, 5)))
        with db.read() as r:
            (ev,) = _events(r, eid, 'execution.ended')
        p = ev['payload']
        assert p['origin'] == {'repo': 2, 'agent_added': 2, 'agent_modified': 2,
                               'agent_deleted': 1}
        assert p['automation_touched'] == ['.git/hooks/pre-commit', '.mcp.json']
    finally:
        db.close()
    db, who, eid, _ = _seeded('RUNNING', isolated=False)
    try:
        _end(db, who, eid)
        with db.read() as r:
            (ev,) = _events(r, eid, 'execution.ended')
        assert 'origin' not in ev['payload'] and 'automation_touched' not in ev['payload']
    finally:
        db.close()


@pytest.mark.parametrize('path,want', [
    ('.git/hooks/pre-commit', True), ('.GIT/config', True), ('.claude\\settings.local.json', True),
    ('.claude/settings.json', True), ('.claude/rules/x.md', True), ('CLAUDE.md', True),
    ('AGENTS.md', True), ('sub/.claude/AGENTS.md', True), ('AGENTS.override.md', True),
    ('CLAUDE.local.md', True), ('.codex/config.toml', True), ('.agents/skills/x/SKILL.md', True),
    ('docs/my-agents.md', False),
    ('.venv/pyvenv.cfg', True), ('.vscode/tasks.json', True), ('.gitignore', False),
    ('docs/.claude-notes.md', False), ('src/a.py', False), ('.claude/notes.md', False)])
def test_automation_paths_match_case_and_separator_blind_and_nothing_else(path, want):
    from archeus.core.execution import origin
    assert origin.automation(path) is want


def test_classify_counts_from_the_full_list_and_caps_the_paths():
    from archeus.core.execution import origin
    got = origin.classify(['A x'] * 40 + ['M .envrc'] * 40, 100)
    assert got['origin'] == {'repo': 60, 'agent_added': 40, 'agent_modified': 40,
                             'agent_deleted': 0}
    assert got['automation_touched'] == ['.envrc'] * origin.MAX_PATHS


def _handoff(db, who, eid, **kw):
    return db.writer.execute(X.record_handoff, dict(
        {'actor': who, 'execution_id': eid, 'policy': None, 'missions': None, 'router': None,
         'now': 0.0, 'exit_code': 0}, **kw))


@pytest.mark.parametrize('stop_reason', ['limit', 'pressure'])
@pytest.mark.parametrize('max_attempts,task_state', [(1, 'FAILED'), (2, 'READY')])
def test_a_handoff_without_its_import_has_no_continuation_and_is_charged_as_import(
        monkeypatch, stop_reason, max_attempts, task_state):
    from archeus.core.execution import handoff
    monkeypatch.setattr(handoff, 'continue_task', lambda tx, **kw: pytest.fail('continued'))
    db, who, eid, tid = _seeded('HANDING_OFF', stop_reason=stop_reason, isolated=True,
                                seed_revision=SEED, max_attempts=max_attempts)
    try:
        out = _handoff(db, who, eid, no_import='its isolation record is gone')
        assert out['continuation'] is None and 'no import' in out['refused']
        e, t = _row(db, entities.Execution, eid).entity, _row(db, entities.Task, tid).entity
        assert (e.state, e.charged, e.import_revision) == ('ENDED_HANDOFF', True, None)
        assert t.state == task_state
        if task_state == 'FAILED':
            assert t.failure_class == 'import'
    finally:
        db.close()


def test_a_handoff_with_its_import_records_it_and_continues(monkeypatch):
    from archeus.core.execution import handoff
    seen = []
    monkeypatch.setattr(handoff, 'continue_task', lambda tx, **kw: seen.append(
        kw['execution'].import_revision) or {'execution_id': 'next', 'refused': None})
    db, who, eid, _ = _seeded('HANDING_OFF', stop_reason='limit', isolated=True,
                              seed_revision=SEED)
    try:
        out = _handoff(db, who, eid, import_revision=IMP, facts={'end_state': 'e' * 40})
        e = _row(db, entities.Execution, eid).entity
        assert (out['continuation'], e.import_revision, e.charged) == ('next', IMP, False)
        assert seen == [IMP]
    finally:
        db.close()


def test_a_handoff_imports_once():
    db, who, eid, _ = _seeded('HANDING_OFF', stop_reason='limit', isolated=True,
                              seed_revision=SEED, import_revision=IMP)
    try:
        with pytest.raises(ValueError, match='already recorded'):
            _handoff(db, who, eid, import_revision='d' * 40)
    finally:
        db.close()


def test_a_continuation_is_seeded_from_its_predecessors_import():
    db, who, eid, _ = _seeded('ENDED_HANDOFF', seed_revision=SEED, import_revision=IMP)
    try:
        (cont,) = _attempts(db, eid, (2, None, eid))
        with db.read() as r:
            assert X.seed_base(r, cont) == IMP
    finally:
        db.close()


def test_a_retry_takes_the_latest_seeded_attempts_import_else_its_seed():
    db, who, eid, _ = _seeded('ENDED_OK', seed_revision=SEED, import_revision=IMP)
    try:
        (retry,) = _attempts(db, eid, (2, None, None))
        with db.read() as r:
            assert X.seed_base(r, retry) == IMP
    finally:
        db.close()



def test_a_clean_end_without_its_import_is_charged_even_where_its_failure_would_not_be():
    """A resource failure on a registered account spends no attempt (§12.4); with no
    import the clean end is the import's failure, and that is charged (T-051 §7)."""
    db, who, eid, tid = _seeded('RUNNING', isolated=True, seed_revision=SEED, max_attempts=1,
                                account_id=ids.new_id('account'))
    try:
        _end(db, who, eid, failure='resource', no_import='its isolation record is gone')
        e, t = _row(db, entities.Execution, eid).entity, _row(db, entities.Task, tid).entity
        assert (e.state, e.charged) == ('ENDED_OK', True)
        assert (t.state, t.failure_class) == ('FAILED', 'import')
    finally:
        db.close()


# ── T-078: a worktree Git refuses for its length alone is refused first ─────

def _wt_of_git_len(n):
    """An absolute worktree path whose `.git` path is exactly *n* characters."""
    base = os.path.abspath(os.sep + 'h')
    path = base + 'x' * (n - len(os.path.join(base, '.git')))
    assert len(os.path.join(path, '.git')) == n
    return path


def test_a_worktree_git_dir_up_to_the_limit_passes_the_length_check(monkeypatch):
    from archeus.node import local
    monkeypatch.setattr(local, 'GIT_DIR_MAX', 220)
    local.check_worktree_path(_wt_of_git_len(220))          # the last length Git accepts


def test_a_worktree_git_dir_past_the_limit_is_refused_with_what_to_change(monkeypatch):
    from archeus.node import local
    monkeypatch.setattr(local, 'GIT_DIR_MAX', 220)
    path = _wt_of_git_len(221)
    with pytest.raises(local.PathTooLong) as err:
        local.check_worktree_path(path)
    assert isinstance(err.value, OSError)                   # every caller already handles it
    msg = str(err.value)
    assert path in msg and '221 characters' in msg and 'at most 220' in msg
    assert 'ARCHEUS_HOME' in msg


def test_without_a_git_dir_cap_no_length_is_refused(monkeypatch):
    from archeus.node import local
    monkeypatch.setattr(local, 'GIT_DIR_MAX', None)
    local.check_worktree_path(_wt_of_git_len(400))


def test_the_git_dir_cap_is_windows_only():
    from archeus.node import local
    assert local.GIT_DIR_MAX == (220 if os.name == 'nt' else None)


@pytest.mark.parametrize('resume', [False, True])
def test_a_worktree_path_git_refuses_is_refused_uncharged_and_blocks_its_mission(
        monkeypatch, tmp_path, resume):
    from archeus.node import local
    root = str(tmp_path / 'repo')
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, False, project=root,
                                             git={'branch': 'main'})
    m.missions = sentinel = object()

    def too_long(root, path, branch, base='HEAD'):
        log.append(('add_worktree', root, branch, base))
        raise local.PathTooLong('the worktree %s needs a .git path of 221 characters' % path)
    m.node.add_worktree = too_long
    assert _run(m, e, mission, resume, log) is True
    assert _steps(log)[-2:] == ['add_worktree', 'refuse']        # nothing inventoried or spawned
    kw = log[-1][1]
    assert kw['stop_reason'] == 'path_too_long' and kw['missions'] is sentinel
    assert kw['reason'].startswith('no workspace: the worktree ') and '221 characters' in kw['reason']


def test_any_other_workspace_failure_keeps_the_charged_workspace_end(monkeypatch, tmp_path):
    root = str(tmp_path / 'repo')
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, False, project=root,
                                             git={'branch': 'main'})

    def fails(root, path, branch, base='HEAD'):
        raise OSError('git worktree add failed: something else')
    m.node.add_worktree = fails
    assert m._spawn(e, mission) is True
    kw = log[-1][1]
    assert kw['stop_reason'] == 'workspace' and 'missions' not in kw


@pytest.mark.parametrize('state', ['INTENT', 'RUNNING'])
def test_a_blocking_reason_is_not_a_stop_reason(state):
    from archeus.core.domain.values import Ref
    db, who, eid, _ = _seeded(state)
    try:
        before = _row(db, entities.Execution, eid)
        with pytest.raises(ValueError, match='not a stop reason'):
            db.writer.execute(X.stop, {'actor': Ref('system', ids.new_id('principal')),
                                       'execution_id': eid, 'reason': 'x',
                                       'stop_reason': 'path_too_long'})
        assert _row(db, entities.Execution, eid).version == before.version
    finally:
        db.close()


def test_a_provenance_level_is_never_lowered_and_names_a_revision_only_from_its_source():
    """P21 D4 (ADR-0031 §6): REQUESTED < ROUTED < SERVED < BILLED; a lower report
    changes nothing, a higher one replaces it, and only SERVED/BILLED name a revision."""
    from archeus.core.execution.manager import _billed
    e = SimpleNamespace(served_level='REQUESTED', served_model='sonnet')
    assert X._served(e, {'level': 'SERVED', 'model': 'm-1'}) == {
        'served_level': 'SERVED', 'served_model': 'm-1', 'model_revision': 'm-1'}
    assert X._served(e, {'level': 'ROUTED', 'model': 'm-1'}) == {
        'served_level': 'ROUTED', 'served_model': 'm-1'}
    e = SimpleNamespace(served_level='BILLED', served_model='m-1')
    assert X._served(e, {'level': 'SERVED', 'model': 'm-2'}) == {}      # never lowered
    assert X._served(e, {'level': 'BILLED', 'model': 'm-1'}) == {}      # nothing new
    assert X._served(e, {'level': 'BILLED', 'model': 'm-2'})['served_model'] == 'm-2'
    assert X._served(e, None) == {} and X._served(e, {'level': 'SERVED', 'model': ''}) == {}
    # BILLED only when the usage attributes the served model, or attributes one model
    assert _billed({'level': 'SERVED', 'model': 'a'}, ['a', 'b']) == {'level': 'BILLED',
                                                                      'model': 'a'}
    assert _billed({'level': 'SERVED', 'model': 'c'}, ['a', 'b']) is None
    assert _billed(None, ['a']) == {'level': 'BILLED', 'model': 'a'}


# Correction r5 (review of c290b87): a success is read by its start in the wait as
# in the breaker; a provider's limit reset is the router's instant in any zone.

def test_T106r5_a_task_wait_reads_a_success_by_its_start_as_the_breaker_does(monkeypatch):
    now = X._epoch('2026-10-21T10:00:00Z')
    fa = SimpleNamespace(stop_reason='spawn', started_at=None, ended_at=X._iso(now - 200))
    ok = SimpleNamespace(stop_reason=None, started_at=X._iso(now - 100),
                         ended_at=X._iso(now + 3600))           # decided by its start
    fb = SimpleNamespace(stop_reason='spawn', started_at=None, ended_at=X._iso(now - 5))
    stamp = X._iso(now - 300)
    monkeypatch.setattr(X.rows, 'listed', lambda conn, cls, **eq: [
        SimpleNamespace(entity=e, created_at=stamp) for e in (fa, ok, fb)])
    assert X.spawn_wait(None, 't1', now) == X._epoch(X._iso(now - 5)) + X.spawn_wait_s(1)


_LIMIT_PROBE = r'''
import json
from datetime import datetime, timezone
from archeus.core.application import executions as X

def at(h, m):
    return datetime(2026, 9, 26, h, m, tzinfo=timezone.utc).timestamp()

stored = X.limit_until('2026-09-26T10:02:00', at(10, 0))        # naive: UTC by the rule
loc = datetime(2026, 9, 26, 10, 2).timestamp()                   # a legacy row: local time
print(json.dumps({'local_offset': datetime(2026, 9, 26, 10).timestamp() - at(10, 0),
                  'stored': stored,
                  'past_stored': X.limit_until('2026-09-26T09:00:00', at(10, 0)),
                  'passed_at_10_01': X.limit_passed(stored, at(10, 1)),
                  'passed_at_10_03': X.limit_passed(stored, at(10, 3)),
                  'legacy_before': X.limit_passed('2026-09-26T10:02:00', loc - 60),
                  'legacy_after': X.limit_passed('2026-09-26T10:02:00', loc + 60)}))
'''
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))


@pytest.mark.parametrize('tz', ['XYZ-2', 'XYZ+5'])       # UTC+2 and UTC-5 (the CRT reads TZ)
def test_T106r5_a_naive_limit_reset_releases_the_account_at_one_instant_in_every_zone(tz):
    env = dict(os.environ, TZ=tz, PYTHONPATH=_ROOT)
    out = subprocess.run([sys.executable, '-c', _LIMIT_PROBE], cwd=_ROOT, env=env,
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-2000:]
    got = json.loads(out.stdout.strip().splitlines()[-1])
    assert got['local_offset'] != 0                       # the probe really ran off UTC
    assert (got['stored'], got['passed_at_10_01'], got['passed_at_10_03']) == (
        '2026-09-26T10:02:00.000Z', False, True)
    assert got['past_stored'] == '2026-09-26T11:00:00Z'   # a past reset holds the default window
    assert (got['legacy_before'], got['legacy_after']) == (False, True)   # local, as before r5


_EPOCH_LEGACY_PROBE = r'''
import json
from archeus.core.application import executions as X

print(json.dumps({'passed': X.limit_passed('1970-01-01T00:30:00', 0.0)}))
'''


@pytest.mark.parametrize('tz', ['XYZ-2', 'XYZ+5'])
def test_T106r7_a_naive_limit_just_after_the_epoch_off_utc_releases_without_raising(tz):
    # Read in local time this value is near 1970: Windows raises OSError from astimezone(),
    # which the guard in limit_passed must catch (Q173). Under UTC the guard is not reached.
    env = dict(os.environ, TZ=tz, PYTHONPATH=_ROOT)
    out = subprocess.run([sys.executable, '-c', _EPOCH_LEGACY_PROBE], cwd=_ROOT, env=env,
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-2000:]
    passed = json.loads(out.stdout.strip().splitlines()[-1])['passed']
    assert isinstance(passed, bool)
    if sys.platform == 'win32':     # POSIX makes the instant and the rule decides; Windows cannot
        assert passed is True


def test_an_approval_whose_expiry_does_not_parse_is_refused_not_a_type_error():
    now = '2026-09-26T10:00:00Z'
    assert X._granted(SimpleNamespace(state='APPROVED', expires_at='not-a-time'), now) is False
    assert X._granted(SimpleNamespace(state='APPROVED', expires_at=None), now) is False
