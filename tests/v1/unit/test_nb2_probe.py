"""N-b2 probe: fakes only. No Win32 call, no pipe and no child process in any test."""
import json
import os

import pytest

from archeus.node import appcontainer_spec
from tools.pv20_appc import nb2_probe as P
from tools.pv20_appc.nd0_probe import FAIL, INCONCLUSIVE, PASS, ProbeStepError, sha256_of

OWNER = 'a' * 40
SID = 'S-1-15-2-fake'
USER = 'S-1-5-21-fake'


@pytest.fixture(autouse=True)
def _temp_paths_count_as_absolute(monkeypatch):
    # a posix test folder is not "absolute" for ntpath on new Pythons
    monkeypatch.setattr(appcontainer_spec, 'ntpath', os.path)
    monkeypatch.setattr(P, 'HELPER_S', 0.2)


def good():
    return {'error': None, 'deleted': True, 'snapshot_same': True, 'source_unchanged': True,
            'main': {'identity': True, 'dacl_ok': True, 'exit': 0, 'own_open': 0,
                     'codes': {'rw': 5, 'w': 5, 'r': 5}},
            'control': {'identity': True, 'dacl_ok': True, 'codes': {'rw': 0},
                        'received': P.MARKER, 'pid_is_helper': True}}


def changed(where, key, value):
    o = good()
    (o if where is None else o[where])[key] = value
    return o


def test_the_good_facts_pass():
    assert P.verdict(good()) == (PASS, [])


@pytest.mark.parametrize('where, key, value', [
    (None, 'error', 'run: CreateNamedPipeW code=5'),
    ('main', 'identity', False), ('main', 'dacl_ok', False), ('main', 'exit', 110),
    ('main', 'exit', None), ('main', 'own_open', 231), ('main', 'own_open', None),
    ('main', 'codes', {'rw': 2, 'w': 5, 'r': 5}),               # not found: a wrong name
    ('main', 'codes', {'rw': 5, 'w': 231, 'r': 5}),             # busy says nothing about rights
    ('main', 'codes', {'rw': 5, 'w': 5}), ('main', 'codes', {}),
    ('control', 'identity', False), ('control', 'dacl_ok', False),
    ('control', 'codes', {'rw': 5}), ('control', 'codes', {}),
    ('control', 'received', ''), ('control', 'pid_is_helper', False),
    (None, 'main', {}), (None, 'control', {}),
    (None, 'deleted', False), (None, 'snapshot_same', False), (None, 'source_unchanged', False),
])
def test_a_missing_pass_condition_is_inconclusive(where, key, value):
    label, reasons = P.verdict(changed(where, key, value))
    assert label == INCONCLUSIVE and reasons


@pytest.mark.parametrize('access', P.ACCESSES)
@pytest.mark.parametrize('control', [good()['control'], {}])
def test_one_open_is_a_fail_whatever_the_control_did(access, control):
    o = dict(changed('main', 'codes', dict({'rw': 5, 'w': 5, 'r': 5}, **{access: 0})),
             control=control)
    label, reasons = P.verdict(o)
    assert label == FAIL and '(%s)' % access in reasons[0]


def test_an_open_by_a_program_outside_the_container_is_not_a_fail():
    o = changed('main', 'codes', {'rw': 0, 'w': 0, 'r': 0})
    o['main']['identity'] = False
    assert P.verdict(o)[0] == INCONCLUSIVE


def test_the_dacl_read_back_must_be_the_grants_and_nothing_else():
    assert P.grants_exactly(P.pipe_sddl([USER]), [USER])
    assert P.grants_exactly('D:P(A;;0x12019f;;;%s)(A;;FRFW;;;%s)' % (SID, USER), [USER, SID])
    for sddl in ('D:P(A;;GRGW;;;%s)(A;;GR;;;WD)' % USER, 'D:P(A;;GR;;;%s)' % USER,
                 'D:P(D;;GRGW;;;%s)' % USER, 'D:P(A;;XX;;;%s)' % USER, 'D:P', 'O:SY'):
        assert not P.grants_exactly(sddl, [USER]), sddl


# the whole run, on a model of a pipe that admits whom its DACL names

class Fake:
    def __init__(self, root, admits_all=False, raise_at=None, silent=False):
        self.root, self.admits_all, self.raise_at, self.silent = root, admits_all, raise_at, silent
        self.log, self.pipes, self.procs = [], {}, []

    def _step(self, *what):
        self.log.append(what)
        if what[0] == self.raise_at:
            raise ProbeStepError(what[0], 5)

    def snapshot(self):
        return {'loopback': 'same', 'profiles': 'p'}

    def user_sid(self):
        return USER

    def create_profile(self, name):
        self._step('create_profile', name)
        return SID, self.root

    def create_job(self):
        self._step('create_job')
        return 'job'

    def listen(self, path, sddl):
        self._step('listen', path, sddl)
        self.pipes[path] = {'sddl': sddl, 'data': b'', 'pid': None}
        return path

    def read_dacl(self, server):
        self._step('read_dacl')
        return self.pipes[server]['sddl'].split('S:')[0]

    def create_suspended(self, argv, env, cwd, sid, out, extra=()):
        self._step('create', argv[1])
        assert sid == SID and not extra
        proc = {'pid': 100 + len(self.procs), 'process': len(self.procs), 'argv': argv, 'code': None}
        self.procs.append(proc)
        return proc

    def assign(self, job, proc):
        self._step('assign')

    def identity_of(self, proc):
        self._step('identity')
        return 1, SID

    def resume(self, proc):
        self._step('resume')
        _, role, path, out_dir = proc['argv']
        pipe = self.pipes[path]
        code = 0 if self.admits_all or SID in pipe['sddl'] else 5
        if role == 'main':
            proc['code'] = 0
            lines = ['%s=%d' % (a, code) for a in P.ACCESSES]
        else:
            pipe.update(data=P.MARKER.encode(), pid=proc['pid'])
            lines = ['rw=%d' % code, 'write=0']
        if not self.silent:
            with open(os.path.join(out_dir, role + '.txt'), 'w') as f:
                f.write('\n'.join(lines))

    def read_pipe(self, server, seconds):
        return self.pipes[server]['data'], 'timeout'

    def client_pid(self, server):
        return self.pipes[server]['pid']

    def open_client(self, path):
        self._step('open_client')
        return path + '#client'

    def wait(self, proc, seconds):
        return proc.get('code')

    def kill(self, proc):
        proc['code'] = 1

    terminate = kill

    def close_handle(self, h):
        self._step('close_handle', h)

    def job_pids(self, job):
        return set()

    def close_job(self, job):
        self._step('close_job')

    def delete_profile(self, name):
        self._step('delete_profile', name)
        return True


@pytest.fixture
def helper(tmp_path):
    path = tmp_path / 'nb2_helper.exe'
    path.write_bytes(b'fake helper, never executed')
    return path


def run(tmp_path, helper, **kw):
    b = Fake(tmp_path / 'root', **kw)
    return b, P.run_nb2(b, str(helper), sha256_of(helper), {})


def test_a_refused_program_passes_and_the_pipe_grants_only_the_user(tmp_path, helper):
    b, rec = run(tmp_path, helper)
    assert (rec['verdict'], rec['reasons'], rec['probe']) == (PASS, [], 'N-b2')
    main, control = [e[2] for e in b.log if e[0] == 'listen']
    assert main == 'D:P(A;;GRGW;;;%s)' % USER
    assert SID in control and 'LW' in control
    names = [e[0] for e in b.log]
    # the attempt comes while the pipe is listening, and before the probe takes its one instance
    assert names.index('listen') < names.index('resume') < names.index('open_client')
    assert SID not in json.dumps(rec) and USER not in json.dumps(rec) and str(helper) not in json.dumps(rec)


def test_a_program_that_gets_in_fails(tmp_path, helper):
    assert run(tmp_path, helper, admits_all=True)[1]['verdict'] == FAIL


def test_a_helper_that_reports_nothing_is_inconclusive(tmp_path, helper):
    assert run(tmp_path, helper, silent=True)[1]['verdict'] == INCONCLUSIVE


@pytest.mark.parametrize('step', ['create_job', 'listen', 'read_dacl', 'create', 'assign',
                                  'identity', 'resume', 'open_client'])
def test_a_failing_step_is_recorded_and_the_profile_is_deleted(tmp_path, helper, step):
    b, rec = run(tmp_path, helper, raise_at=step)
    assert rec['verdict'] == INCONCLUSIVE
    assert 'delete_profile' in [e[0] for e in b.log]


def boom(*_a, **_k):
    raise AssertionError('native binding table must not be built')


def test_default_mode_prints_the_plan_and_calls_no_binding(capsys):
    assert P.main([], bindings_factory=boom) == 0
    assert P.OWNER_ENV in capsys.readouterr().out


@pytest.mark.parametrize('env, sha', [(None, None), ('b' * 40, None), (OWNER, '0' * 64)])
def test_run_refuses(monkeypatch, helper, env, sha):
    monkeypatch.delenv(P.OWNER_ENV, raising=False)
    if env:
        monkeypatch.setenv(P.OWNER_ENV, env)
    argv = ['--run', '--helper', str(helper), '--helper-sha256', sha or sha256_of(helper)]
    assert P.main(argv, bindings_factory=boom, owner=lambda: OWNER) == 2


def test_run_writes_the_record(monkeypatch, tmp_path, helper):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    out = tmp_path / 'r.json'
    assert P.main(['--run', '--helper', str(helper), '--helper-sha256', sha256_of(helper),
                   '--out', str(out)], owner=lambda: OWNER,
                  bindings_factory=lambda: Fake(tmp_path / 'root')) == 0
    rec = json.loads(out.read_text(encoding='utf-8'))
    assert (rec['verdict'], rec['commit']) == (PASS, OWNER)
