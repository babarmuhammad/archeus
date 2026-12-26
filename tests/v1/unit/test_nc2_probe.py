"""N-c2 probe: fakes only. No Win32 call, no pipe and no child process in any test."""
import json
import os
import sys
import types

import pytest

from archeus.node import appcontainer_spec
from tools.pv20_appc import nc2_probe as P
from tools.pv20_appc.nd0_probe import FAIL, INCONCLUSIVE, PASS, ProbeStepError, sha256_of

OWNER = 'a' * 40
SID = 'S-1-15-2-fake'
ROLES = ('chosen', 'bystander', 'grandchild')


@pytest.fixture(autouse=True)
def _temp_paths_count_as_absolute(monkeypatch):
    # a posix test folder is not "absolute" for ntpath on new Pythons
    monkeypatch.setattr(appcontainer_spec, 'ntpath', os.path)


def good():
    return {
        'error': None, 'deleted': True, 'snapshot_same': True, 'source_unchanged': True,
        'main': {'host_closed': True, 'chosen_exit': 0, 'read_end': 'broken',
                 'received': P.marker('main', 'chosen'), 'bystander_exit': P.ALIVE,
                 'grandchild_exit': P.ALIVE, 'bystander_write': (0, 6),
                 'grandchild_write': (0, 6), 'chosen_identity': True, 'bystander_identity': True},
        'control': {'host_closed': True, 'chosen_exit': 0, 'read_end': 'timeout',
                    'received': P.marker('control', 'chosen') + P.marker('control', 'bystander'),
                    'grandchild_started': False, 'bystander_exit': P.ALIVE, 'bystander_end': 1,
                    'read_end_after': 'broken', 'chosen_identity': True,
                    'bystander_identity': True},
    }


def changed(where, key, value):
    o = good()
    (o if where is None else o[where])[key] = value
    return o


def test_the_good_facts_pass():
    assert P.verdict(good()) == (PASS, [])


@pytest.mark.parametrize('role', ['bystander', 'grandchild'])
def test_an_invalid_handle_that_windows_raises_counts_as_one_that_it_returns(role):
    # Q486: under strict handle checks the call raises 0xC0000008 where another process gets 6
    report = P.parse_report('write_ok=0\nwrite_err=%d\nfile_type=%d\n' % (0xC0000008, 0xC0000008))
    assert P.verdict(changed('main', role + '_write', P.write_of(report))) == (PASS, [])


@pytest.mark.parametrize('where, key, value', [
    # one row or more per PASS condition of section 5.0
    ('main', 'received', ''),                                       # read the chosen marker
    ('main', 'received', P.marker('main', 'chosen') + 'x'),         # and nothing else
    ('main', 'read_end', 'error 233'),                              # error 109
    ('main', 'bystander_exit', 0),                                  # bystander alive
    ('main', 'grandchild_exit', 0),                                 # grandchild alive
    ('main', 'bystander_write', (1, 0)),                            # its write failed
    ('main', 'bystander_write', (0, 0)),                            # with a recorded error
    ('main', 'bystander_write', None),
    ('main', 'bystander_write', (0, 5)),                            # and only "invalid handle"
    ('main', 'bystander_write', (0, 0xC0000005)),
    ('main', 'bystander_write', (1, 0xC0000008)),
    ('main', 'grandchild_write', (0, 233)),
    ('main', 'grandchild_write', (1, 0)),
    ('main', 'grandchild_write', None),
    ('main', 'chosen_identity', False),
    ('main', 'bystander_identity', False),
    (None, 'deleted', False),
    (None, 'snapshot_same', False),
])
def test_a_missing_pass_condition_is_never_pass(where, key, value):
    label, reasons = P.verdict(changed(where, key, value))
    assert label == INCONCLUSIVE and reasons


@pytest.mark.parametrize('key, value, words', [
    ('received', P.marker('main', 'chosen') + P.marker('main', 'bystander'), 'marker of the bystander'),
    ('received', P.marker('main', 'chosen') + P.marker('main', 'grandchild'), 'marker of the grandchild'),
    ('read_end', 'timeout', 'did not break'),
])
def test_each_fail_line(key, value, words):
    label, reasons = P.verdict(changed('main', key, value))
    assert label == FAIL and words in reasons[0]


@pytest.mark.parametrize('key, value', [('chosen_exit', None), ('host_closed', False)])
def test_no_break_is_fail_only_if_the_chosen_ended_and_the_copy_was_closed(key, value):
    o = changed('main', 'read_end', 'timeout')
    o['main'][key] = value
    assert P.verdict(o)[0] == INCONCLUSIVE


@pytest.mark.parametrize('where, key, value, name', [
    ('main', 'chosen_exit', 0xC0000135, 'a child could not start'),
    ('main', 'bystander_exit', 0xC0000022, 'a child could not start'),
    ('main', 'chosen_exit', 101, 'a child ended early'),
    ('main', 'grandchild_exit', None, 'a child ended early'),
    (None, 'error', 'run: CreateProcessW code=5', 'an API error outside the ones expected'),
    ('main', 'read_end', 'error 5', 'an API error outside the ones expected'),
    ('main', 'host_closed', False, 'an API error outside the ones expected'),
    ('control', 'read_end', 'broken', 'the control did not behave as step 7 says'),
    (None, 'deleted', False, 'cleanup difference'),
    (None, 'snapshot_same', False, 'cleanup difference'),
    (None, 'source_unchanged', False, 'cleanup difference'),
])
def test_each_inconclusive_name(where, key, value, name):
    label, reasons = P.verdict(changed(where, key, value))
    assert label == INCONCLUSIVE
    assert any(r.startswith(name) for r in reasons), reasons


CONTROL_FAULTS = [
    ('host_closed', False), ('chosen_exit', 103), ('chosen_identity', False),
    ('bystander_identity', False), ('received', P.marker('control', 'chosen')),
    ('received', P.marker('control', 'bystander')), ('grandchild_started', True),
    ('grandchild_started', None),
    ('read_end', 'broken'), ('read_end', 'error 5'), ('bystander_exit', 0), ('bystander_end', None),
    ('read_end_after', 'timeout'), ('read_end_after', None),
]


@pytest.mark.parametrize('key, value', CONTROL_FAULTS)
@pytest.mark.parametrize('main', [
    {},                                                                     # would be PASS
    {'received': P.marker('main', 'chosen') + P.marker('main', 'bystander')},   # would be FAIL
    {'read_end': 'timeout'},                                                # would be FAIL
])
def test_a_control_that_misbehaves_is_never_pass_or_fail(key, value, main):
    o = changed('control', key, value)
    o['main'].update(main)
    assert P.verdict(o)[0] == INCONCLUSIVE


def test_no_control_at_all_is_inconclusive():
    assert P.verdict(dict(good(), control={}))[0] == INCONCLUSIVE


# the server read loop

def reader(steps):
    """peek() answers from *steps*: bytes waiting, or a Windows error number."""
    now, steps = [0.0], list(steps)

    def peek():
        step = steps.pop(0) if steps else b''
        if isinstance(step, int):
            err = OSError(step)
            err.winerror = step
            raise err
        reader.waiting = step
        return len(step)

    def sleep(s):
        now[0] += 1.0

    return P.read_until_break(peek, lambda n: reader.waiting[:n], 10, lambda: now[0], sleep), now[0]


def test_read_ends_at_the_broken_pipe_and_keeps_the_bytes():
    assert reader([b'', b'abc', b'', 109])[0] == (b'abc', 'broken')


def test_read_gives_up_after_the_window():
    (data, end), waited = reader([b'ab'])
    assert (data, end) == (b'ab', 'timeout') and waited == 10


def test_read_reports_any_other_error_by_number():
    assert reader([233])[0] == (b'', 'error 233')


# the whole run, on a model of who holds the pipe

class Fake:
    """Processes are dicts; a pipe breaks when nobody alive holds its client end."""

    def __init__(self, root, leak=(), probe_keeps=False, raise_at=None, always_spawns=False):
        self.always_spawns = always_spawns
        self.root, self.leak, self.probe_keeps, self.raise_at = root, set(leak), probe_keeps, raise_at
        self.log, self.procs, self.pipes, self.pid, self.handles = [], [], {}, 100, {}
        self.open_clients, self.closed_jobs, self.loopback = set(), 0, ['same', 'same']

    def _step(self, *what):
        self.log.append(what)
        if what[0] == self.raise_at:
            raise ProbeStepError(what[0], 5)

    def snapshot(self):
        self._step('snapshot')
        return {'loopback': self.loopback.pop(0), 'profiles': 'p'}

    def create_profile(self, name):
        self._step('create_profile')
        return SID, self.root

    def create_job(self):
        self._step('create_job')
        return 'job'

    def open_pipe(self, name):
        self._step('open_pipe')
        client = 0x4000 + len(self.pipes) * 4
        pipe = {'client': client, 'data': b'', 'probe': True}
        self.pipes[name] = pipe
        self.open_clients.add(client)
        return name, client

    def create_suspended(self, argv, env, cwd, sid, out, extra=()):
        _, role, handle, out_dir, tag = argv[:5]
        self._step('create', tag, role)
        assert int(handle) in self.open_clients, 'created after the probe closed its copy'
        pipe = next(p for p in self.pipes.values() if p['client'] == int(handle))
        self.pid += 1
        proc = {'pid': self.pid, 'process': self.pid * 10, 'role': role, 'tag': tag, 'pipe': pipe,
                'out_dir': out_dir, 'code': None, 'waited': False,
                'holds': int(handle) in extra or (tag, role) in self.leak,
                'spawns': self.always_spawns or list(argv[5:]) == ['grandchild']}
        self.procs.append(proc)
        return proc

    def assign(self, job, proc):
        self._step('assign', proc['tag'], proc['role'])

    def identity_of(self, proc):
        self._step('identity', proc['tag'], proc['role'])
        return 1, SID

    def close_handle(self, h):
        self._step('close_handle', h)
        if h in self.open_clients:
            self.open_clients.remove(h)
            next(p for p in self.pipes.values() if p['client'] == h)['probe'] = self.probe_keeps

    def _write(self, proc, **extra):
        if proc['holds']:
            proc['pipe']['data'] += P.marker(proc['tag'], proc['role']).encode()
        fields = dict({'write_ok': int(proc['holds']), 'write_err': 0 if proc['holds'] else 6}, **extra)
        with open(os.path.join(proc['out_dir'], '%s.%s.txt' % (proc['tag'], proc['role'])), 'w') as f:
            f.write(''.join('%s=%s\n' % kv for kv in fields.items()))

    def resume(self, proc):
        self._step('resume', proc['tag'], proc['role'])
        if proc['role'] == 'bystander':
            self._write(proc)
            return
        proc['code'] = 0
        if not proc['spawns']:
            self._write(proc)
            return
        self.pid += 1
        grandchild = dict(proc, pid=self.pid, process=self.pid * 10, role='grandchild', code=None,
                          holds=(proc['tag'], 'grandchild') in self.leak)
        self.procs.append(grandchild)
        self._write(proc, grandchild_pid=grandchild['pid'])
        self._write(grandchild)

    def wait(self, proc, seconds):
        handle = proc['process']
        target = self.handles.get(handle) or next(p for p in self.procs if p['process'] == handle)
        if handle not in self.handles:
            assert not target['waited'], 'waited on a closed handle'
        if target['code'] is None:
            return None
        if handle not in self.handles:
            target['waited'] = True
        return target['code']

    def exit_code(self, proc):
        handle = proc['process']
        target = self.handles.get(handle) or next(p for p in self.procs if p['process'] == handle)
        return P.ALIVE if target['code'] is None else target['code']

    def read_pipe(self, server, seconds):
        self._step('read_pipe', server)
        pipe = self.pipes[server]
        data, pipe['data'] = pipe['data'], b''
        held = pipe['probe'] or any(p['holds'] and p['code'] is None and p['pipe'] is pipe
                                    for p in self.procs)
        return data, 'timeout' if held else 'broken'

    def kill(self, proc):
        self._step('kill', proc['tag'], proc['role'])
        proc['code'] = 1

    def terminate(self, proc):
        self._step('terminate', proc['tag'], proc['role'])
        proc['code'] = 1

    def job_pids(self, job):
        return {p['pid'] for p in self.procs if p['code'] is None}

    def open_process(self, pid):
        handle = -pid
        self.handles[handle] = next(p for p in self.procs if p['pid'] == pid)
        return handle

    def close_job(self, job):
        self._step('close_job')
        self.closed_jobs += 1
        for p in self.procs:
            p['code'] = 1 if p['code'] is None else p['code']

    def delete_profile(self, name):
        self._step('delete_profile')
        assert all(p['code'] is not None for p in self.procs)
        return True


@pytest.fixture
def helper(tmp_path):
    path = tmp_path / 'nc2_helper.exe'
    path.write_bytes(b'fake helper, never executed')
    return path


def run(tmp_path, helper, **kw):
    b = Fake(tmp_path / 'root', **kw)
    record = P.run_nc2(b, str(helper), sha256_of(helper), {})
    return b, record


def names(b):
    return [e[0] for e in b.log]


def test_a_handle_given_to_the_chosen_alone_passes(tmp_path, helper):
    b, rec = run(tmp_path, helper)
    assert (rec['verdict'], rec['reasons']) == (PASS, [])
    assert rec['checks']['main']['handle'] == 0x4000
    assert rec['checks']['main']['reports']['bystander']['write_err'] == '6'
    assert rec['checks']['control']['read_end_after'] == 'broken'
    assert [(p['tag'], p['role']) for p in b.procs if p['role'] == 'grandchild'] == [
        ('main', 'grandchild')]
    assert SID not in json.dumps(rec) and str(helper) not in json.dumps(rec)


def test_the_copy_is_closed_after_both_creates_and_before_either_resume(tmp_path, helper):
    b, _ = run(tmp_path, helper)
    main = [e for e in b.log if e[0] in ('create', 'identity', 'close_handle', 'resume')][:7]
    assert [e[0] for e in main] == ['create', 'identity', 'create', 'identity', 'close_handle',
                                    'resume', 'resume']
    assert main[4][1] == 0x4000


@pytest.mark.parametrize('role', ['bystander', 'grandchild'])
def test_a_leak_on_the_main_pipe_only_fails(tmp_path, helper, role):
    _, rec = run(tmp_path, helper, leak=[('main', role)])
    assert rec['verdict'] == FAIL
    assert 'a marker of the %s arrived' % role in rec['reasons']


def test_a_probe_that_keeps_its_own_copy_is_inconclusive_not_fail(tmp_path, helper):
    _, rec = run(tmp_path, helper, probe_keeps=True)
    assert rec['verdict'] == INCONCLUSIVE


@pytest.mark.parametrize('step', ['create_job', 'open_pipe', 'create', 'assign', 'identity',
                                  'close_handle', 'resume', 'read_pipe', 'kill'])
def test_a_failing_step_is_recorded_and_everything_is_cleaned_up(tmp_path, helper, step):
    b, rec = run(tmp_path, helper, raise_at=step)
    assert rec['verdict'] == INCONCLUSIVE
    assert 'code=5' in rec['errors'][0]
    assert 'delete_profile' in names(b)
    assert b.closed_jobs == (0 if step == 'create_job' else 1)
    if step in ('assign', 'identity', 'create'):
        assert 'resume' not in names(b)


def test_a_process_that_ends_while_the_job_is_listed_costs_nothing(tmp_path, helper):
    class Gone(Fake):
        def job_pids(self, job):
            return super().job_pids(job) | {9999}

        def open_process(self, pid):
            if pid == 9999:
                raise OSError(87, 'no such process')
            return super().open_process(pid)

    (tmp_path / 'root').mkdir(exist_ok=True)
    rec = P.run_nc2(Gone(tmp_path / 'root'), str(helper), P.sha256_of(helper), {})
    assert (rec['verdict'], rec['reasons']) == (PASS, [])


def test_a_child_that_did_not_join_the_job_is_ended(tmp_path, helper):
    b, _ = run(tmp_path, helper, raise_at='assign')
    assert 'terminate' in names(b)


def test_a_staged_helper_that_differs_starts_nothing(tmp_path, helper):
    b = Fake(tmp_path / 'root')
    rec = P.run_nc2(b, str(helper), '0' * 64, {})
    assert rec['verdict'] == INCONCLUSIVE and 'create' not in names(b)


def test_a_snapshot_difference_is_inconclusive(tmp_path, helper):
    b = Fake(tmp_path / 'root')
    b.loopback = ['same', 'changed']
    rec = P.run_nc2(b, str(helper), sha256_of(helper), {})
    assert rec['verdict'] == INCONCLUSIVE and rec['checks']['snapshot_same'] is False


# the command line

def boom(*_a, **_k):
    raise AssertionError('native binding table must not be built')


def test_default_mode_prints_the_plan_and_calls_no_binding(capsys):
    assert P.main([], bindings_factory=boom) == 0
    assert P.OWNER_ENV in capsys.readouterr().out


@pytest.mark.parametrize('env, argv', [
    (None, ['--helper', 'HELPER', '--helper-sha256', 'SHA']),
    ('b' * 40, ['--helper', 'HELPER', '--helper-sha256', 'SHA']),
    (OWNER, []),
    (OWNER, ['--helper', 'HELPER', '--helper-sha256', '0' * 64]),
])
def test_run_refuses(monkeypatch, helper, env, argv):
    monkeypatch.delenv(P.OWNER_ENV, raising=False)
    if env:
        monkeypatch.setenv(P.OWNER_ENV, env)
    argv = [{'HELPER': str(helper), 'SHA': sha256_of(helper)}.get(a, a) for a in argv]
    assert P.main(['--run', *argv], bindings_factory=boom, owner=lambda: OWNER) == 2


@pytest.mark.parametrize('leak, label, code', [((), PASS, 0), ([('main', 'bystander')], FAIL, 2)])
def test_run_writes_the_record(monkeypatch, tmp_path, helper, leak, label, code):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    out = tmp_path / 'r.json'
    got = P.main(['--run', '--helper', str(helper), '--helper-sha256', sha256_of(helper),
                  '--out', str(out)], owner=lambda: OWNER,
                 bindings_factory=lambda: Fake(tmp_path / 'root', leak=leak))
    rec = json.loads(out.read_text(encoding='utf-8'))
    assert (got, rec['verdict'], rec['commit']) == (code, label, OWNER)
    assert rec['windows_build'] and rec['started'] and rec['ended']


# the calls added on top of N-d's table, with _winapi and that table replaced

def test_the_added_bindings_call_windows_as_meant(monkeypatch):
    calls = []

    def note(name, result=None):
        def call(*args):
            calls.append((name,) + args)
            return result
        return call

    fake = types.SimpleNamespace(
        GetCurrentProcess=lambda: -1, DUPLICATE_SAME_ACCESS=2,
        DuplicateHandle=note('dup', 7), CloseHandle=note('close'),
        PeekNamedPipe=note('peek', (3, 0)), ReadFile=note('read', (b'abc', 0)),
        GetExitCodeProcess=note('exit', 5), TerminateProcess=note('kill'),
        OpenProcess=note('open', 9), WaitForSingleObject=note('wait', 0))
    base = types.SimpleNamespace(open_pipe=note('open_pipe', ('s', 'c')), job_pids=note('pids', {1}))
    monkeypatch.setitem(sys.modules, '_winapi', fake)
    from tools.pv20_appc import nd_probe
    monkeypatch.setattr(nd_probe, 'native_bindings', lambda container: base)
    monkeypatch.setattr(P, 'PADDING_HANDLES', 2)
    b = P.native_bindings()

    assert b.open_pipe('n') == ('s', 'c')
    assert [c[0] for c in calls] == ['dup', 'dup', 'open_pipe', 'close', 'close']
    assert b.job_pids('job') == {1}
    proc = {'process': 4}
    calls.clear()
    assert b.exit_code(proc) == 5 and b.wait(proc, 2) == 5 and b.open_process(11) == 9
    b.kill(proc)
    b.close_handle(8)
    assert calls == [('exit', 4), ('wait', 4, 2000), ('exit', 4), ('close', 4),
                     ('open', 0x101000, False, 11), ('kill', 4, 1), ('close', 8)]
    calls.clear()
    fake.WaitForSingleObject = note('wait', 258)
    assert b.wait(proc, 0) is None and calls == [('wait', 4, 0)]
    fake.PeekNamedPipe = note('peek', (0, 0))
    assert b.read_pipe('s', 0) == (b'', 'timeout')


def test_a_grandchild_that_really_gets_the_handle_fails(tmp_path, helper):
    # a broken hand-over gives it the handle wherever a grandchild is started
    _, rec = run(tmp_path, helper, leak=[('main', 'grandchild'), ('control', 'grandchild')])
    assert rec['verdict'] == FAIL, rec['reasons']
    assert 'a marker of the grandchild arrived' in rec['reasons']


def test_a_grandchild_started_in_the_control_is_inconclusive(tmp_path, helper):
    _, rec = run(tmp_path, helper, always_spawns=True)
    assert rec['verdict'] == INCONCLUSIVE
    assert any('a grandchild was started' in r for r in rec['reasons']), rec['reasons']
