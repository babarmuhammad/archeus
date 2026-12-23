"""A launch that opened no window can be tried again, and Core does not call a
launch without a window a success. Real Claude Code and pi adapters over a
temporary user home with stubbed executables; the terminal only records."""

import os
import shutil
import tempfile
import threading
import time

import pytest

from claude_sessions import config, harnesses, paths, proc
from archeus.core.application import sessions as S
from archeus.core.application.world import Conflict
from archeus.core.domain import entities
from archeus.core.sessions import service as SV
from archeus.harnesses import base, calls
from archeus.harnesses.sessions import ClaudeCodeSessions, PiSessions
from archeus.node.local import LocalNode

from v1.integration.test_execution import Rig
from v1.integration.test_sessions import SlowTerminal, Terminal

NO_TERMINAL = 'no terminal program was found on this computer'
HARNESSES = [('claude_code', '--session-id', 'claude-x'), ('pi', None, 'p/m')]


@pytest.fixture
def x(db, tmp_path, monkeypatch):
    user = tmp_path / 'user'
    user.mkdir()
    exe = tmp_path / 'stub-tool'
    exe.write_text('')
    monkeypatch.setattr(config, '_USERPROFILE', str(user))
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: str(exe))
    monkeypatch.setattr(calls, 'claude_models', lambda: (base.ModelInfo('claude-x'),))
    monkeypatch.setattr(calls, 'pi_offers', lambda account=None: ((base.ModelInfo('p/m'),), None))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(user / '.claude'))
    monkeypatch.setattr(config, 'config_dir', str(user / '.claude'))
    for var in ('ARCHEUS_HOME', 'CLAUDE_CONFIG_DIR'):
        assert os.path.realpath(os.environ[var]).startswith(os.path.realpath(tempfile.gettempdir()))
    for a in (ClaudeCodeSessions(), PiSessions()):
        assert a._home(None).startswith(str(user))
    rig = Rig(db)
    rig.cwd = tmp_path / 'work'
    rig.cwd.mkdir()
    rig.term = Terminal()
    rig.sessions = SV.SessionService(db, system=rig.system, node=rig.term,
                                     adapters=[ClaudeCodeSessions(), PiSessions()])
    rig.s = lambda sid: rig.one(entities.Session, id=sid)
    yield rig
    rig.cleanup()


def launch(x, harness='claude_code', model='claude-x', fail=NO_TERMINAL):
    x.term.fail = fail
    out = x.sessions.launch(x.user, harness_id=harness, cwd=str(x.cwd), model=model,
                            effort='low')
    x.term.fail = None
    return out['id']


def resume(x, sid, request='r1'):
    return x.sessions.resume(x.user, session_id=sid, request_id=request).get('launch')


def conversation(x, sid):
    folder = os.path.join(ClaudeCodeSessions()._home(None), 'projects',
                          paths.encode_component(str(x.cwd)))
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, '%s.jsonl' % x.s(sid).provider_session_ref)


@pytest.mark.parametrize('harness, id_flag, model', HARNESSES)
def test_resume_after_a_failed_first_launch_starts_it_as_new(x, harness, id_flag, model):
    sid = launch(x, harness, model)
    x.term.fail = NO_TERMINAL
    assert not resume(x, sid, 'r1')['launched']             # and fails again
    x.term.fail = None
    assert resume(x, sid, 'r2')['launched']
    first, again = x.term.opened[0], x.term.opened[-1]
    assert not {'-r', '--session'} & set(again['argv'])
    assert again['cwd'] == first['cwd'] == str(x.cwd)
    for flag in ('--model', '--effort', '--thinking'):
        assert (flag in again['argv']) == (flag in first['argv'])
    if id_flag:                                             # never one already handed out
        ids = [o['argv'][o['argv'].index(id_flag) + 1] for o in x.term.opened]
        assert len(set(ids)) == 3 and x.s(sid).provider_session_ref == ids[-1]
    s = x.s(sid)
    assert (s.state, s.launch_error) == ('OPEN', None)


def test_a_never_opened_pi_session_does_not_adopt_another_conversation(x, monkeypatch):
    sid = launch(x, 'pi', 'p/m')
    monkeypatch.setattr(PiSessions, 'find', lambda *a: pytest.fail('looked for one'))
    assert resume(x, sid)['launched']


def test_the_sweep_leaves_a_never_opened_session_to_be_resumed(x):
    sid = launch(x)
    assert x.sessions.sweep()['moved'] == []
    assert x.s(sid).state == 'OPEN' and resume(x, sid)['launched']


def test_guard_a_session_that_ran_and_whose_file_is_gone_is_lost(x):
    sid = launch(x, fail=None)
    path = conversation(x, sid)
    open(path, 'w').close()
    x.term.fail = NO_TERMINAL
    assert not resume(x, sid, 'r1')['launched']             # ran once, then failed to open
    x.term.fail = None
    os.remove(path)
    with pytest.raises(SV.Refused, match='is gone'):
        resume(x, sid, 'r2')
    assert x.s(sid).state == 'LOST' and len(x.term.opened) == 2


def test_the_same_request_id_twice_opens_one_window(x):
    sid = launch(x)
    resume(x, sid, 'r1')
    resume(x, sid, 'r1')
    assert len(x.term.opened) == 2                          # the failed one, and one more


def test_two_requests_at_once_open_one_window(x):
    sid = launch(x)
    x.sessions.node = term = SlowTerminal()
    errs = []

    def go(request):
        try:
            resume(x, sid, request)
        except (SV.Refused, Conflict) as e:
            errs.append(e)
    threads = [threading.Thread(target=go, args=(r,)) for r in ('r1', 'r2')]
    for t in threads:
        t.start()
        time.sleep(0.05)
    for t in threads:
        t.join()
    assert len(term.opened) == 1 and len(errs) == 1


def test_a_second_request_while_the_retry_is_still_opening_is_refused(x):
    sid = launch(x)
    x.do(S.resume, who=x.user, session_id=sid, request_id='r1')     # not launched yet
    with pytest.raises(Conflict, match='being opened'):
        x.do(S.resume, who=x.user, session_id=sid, request_id='r2')


def test_a_retry_replayed_with_its_idempotency_key_opens_nothing_more(x):
    sid = launch(x)
    for _ in range(2):
        x.sessions.resume(x.user, session_id=sid, request_id='r1', key='k1')
    assert len(x.term.opened) == 2


def test_a_retry_counts_as_the_start_of_the_session(x, monkeypatch):
    sid = launch(x, 'pi', 'p/m')            # pi's own session is looked for since then
    monkeypatch.setattr(S, '_now', lambda: '2999-01-01T00:00:00Z')
    resume(x, sid)
    assert x.s(sid).started_at == '2999-01-01T00:00:00Z'


def test_guard_a_claimed_launch_that_expired_is_not_started_as_new(x):
    sid = launch(x)
    x.do(S.resume, who=x.user, session_id=sid, request_id='r1')
    seq = x.s(sid).launch_seq
    assert x.do(S.claim_launch, who=x.system, session_id=sid, launch_seq=seq)['won']
    assert x.sessions.sweep()['expired'] == [sid]           # the window may have opened
    with pytest.raises(SV.Refused, match='not known'):
        resume(x, sid, 'r2')
    assert x.s(sid).state == 'OPEN' and len(x.term.opened) == 1


def test_a_launch_that_expired_before_it_was_claimed_is_started_as_new(x):
    sid = launch(x)
    x.do(S.resume, who=x.user, session_id=sid, request_id='r1')   # Core dies here
    assert x.sessions.sweep()['expired'] == [sid]
    assert resume(x, sid, 'r2')['launched']
    assert '-r' not in x.term.opened[-1]['argv']


def test_a_hand_off_that_never_opened_still_gets_its_context(x):
    src = launch(x, fail=None)
    with open(conversation(x, src), 'w', encoding='utf-8') as f:
        f.write('{"type":"user","message":{"role":"user","content":"fix the login"}}\n')
    x.term.fail = NO_TERMINAL
    out = x.sessions.handoff(x.user, source_session_id=src, request_id='h1',
                             harness_id='claude_code')
    x.term.fail = None
    opening = x.term.opened[-1]['argv']
    assert resume(x, out['id'])['launched']
    handed = [a for a in x.term.opened[-1]['argv'] if 'handed over' in a]
    assert handed and handed == [a for a in opening if 'handed over' in a]


def test_guard_a_never_opened_session_can_still_be_deleted(x):
    sid = launch(x)
    x.do(S.close, who=x.user, session_id=sid)
    with x.db.read() as r:
        version = S.view(r, sid)['version']
    assert x.sessions.delete(x.user, session_id=sid, expected_version=version)['deleted_at']


@pytest.fixture
def no_terminal(monkeypatch):
    spawned = []
    monkeypatch.setattr(proc.subprocess, 'Popen', lambda argv, **kw: spawned.append(argv))
    monkeypatch.setattr(shutil, 'which', lambda *a, **k: None)
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, 'sys', type('S', (), {'platform': 'linux'}))
    monkeypatch.delenv('TERMINAL', raising=False)
    return spawned


def test_core_is_told_that_no_terminal_program_was_found(no_terminal, tmp_path):
    got = LocalNode.open_terminal(['tool'], cwd=str(tmp_path), env={})
    assert got == (None, NO_TERMINAL) and no_terminal == []


def test_guard_the_old_app_still_starts_the_command_without_a_window(no_terminal, tmp_path):
    _p, err = proc.spawn_terminal(['tool'], cwd=str(tmp_path))
    assert err == '' and no_terminal == [['tool']]
