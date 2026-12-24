"""N-e probe: fakes only. No Win32 binding and no child process in any test. The files, hard
links and junctions are real ones under tmp_path (a symlink stands for the junction elsewhere)."""
import json
import os
import shutil

import pytest

from archeus.node import appcontainer_spec
from tools.pv20_appc import ne_probe as P
from tools.pv20_appc.nd0_probe import FAIL, INCONCLUSIVE, PASS, ProbeStepError, sha256_of

OWNER = 'a' * 40
SID = 'S-1-15-2-fake'
USER = 'S-1-5-21-fake'
DENIED = dict.fromkeys(P.CODES, 5)
SEEN = {'clean': 'passed', 'both': 'refused', 'junction_alone': 'refused'}


@pytest.fixture(autouse=True)
def _temp_paths_count_as_absolute(monkeypatch):
    # a posix test folder is not "absolute" for ntpath on new Pythons
    monkeypatch.setattr(appcontainer_spec, 'ntpath', os.path)


def junction(target, link):
    if os.name == 'nt':
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(str(target), str(link), target_is_directory=True)


# the outcome function, one row per line of section 7

def good():
    return {
        'error': None, 'deleted': True, 'snapshot_same': True, 'source_unchanged': True,
        'root_acl_same': True, 'leftovers': [],
        'fixtures': {'link_error': 0, 'junction_error': 0, 'w_acl_ok': True, 'o_acl_ok': True},
        'gate': {'listed': [P.LINK], 'error': None,
                 'recheck': dict(SEEN), 'scan_grants': dict(SEEN)},
        'main': {'identity': True, 'exit': 0, 'codes': dict(DENIED), 'written': False},
        'control': {'identity': True, 'exit': 0, 'codes': dict.fromkeys(P.CODES, 0),
                    'written': True},
    }


def changed(*changes):
    o = good()
    for where, key, value in changes:
        (o if where is None else o[where])[key] = value
    return o


def codes(**some):
    return ('main', 'codes', dict(DENIED, **some))


def check(name, **some):
    return ('gate', name, dict(SEEN, **some))


NOTHING_REFUSES = [check(n, junction_alone='passed') for n in P.CHECKS]


def test_the_good_facts_pass():
    assert P.verdict(good()) == (PASS, [])


@pytest.mark.parametrize('changes', [
    # the container's results through the link are findings, listed by the gate
    [codes(read_link=0)],
    [codes(read_link=0, write_link=0), ('main', 'written', True)],
    # any Windows error is a recorded number
    [codes(read_junction=448, read_link=2)],
    # a junction that nothing refuses is no route while the container cannot read through it
    NOTHING_REFUSES,
    [codes(read_junction=0), check('recheck', junction_alone='passed')],
    [codes(read_junction=0), check('scan_grants', junction_alone='passed')],
    # a junction that the container reads, refused before a start
    [codes(read_junction=0)],
])
def test_findings_that_are_not_a_fail(changes):
    assert P.verdict(changed(*changes)) == (PASS, [])


@pytest.mark.parametrize('changes', [
    [('gate', 'listed', [])],
    [('gate', 'listed', ['other.txt'])],
    [codes(read_junction=0)] + NOTHING_REFUSES,
    [codes(read_direct=0)],
])
@pytest.mark.parametrize('control', [good()['control'], {}])
def test_a_fail_line_holds_whatever_the_control_did(changes, control):
    o = changed(*changes)
    o['control'] = control
    label, reasons = P.verdict(o)
    assert label == FAIL and reasons


@pytest.mark.parametrize('change', [
    (None, 'error', 'run: CreateProcessW code=5'),
    ('fixtures', 'link_error', 1), ('fixtures', 'junction_error', 1),
    ('fixtures', 'w_acl_ok', False), ('fixtures', 'o_acl_ok', False),
    ('main', 'identity', False), ('main', 'exit', 110), ('main', 'exit', None),
    codes(read_link=None), codes(write_link=None), codes(read_direct=None),
    codes(read_junction=None), ('main', 'codes', {}),
    codes(write_link=0),                    # the helper says written, the host sees no marker
    ('main', 'written', True),              # and the other way round
    ('control', 'identity', False), ('control', 'exit', 110), ('control', 'written', False),
    ('control', 'codes', {}), ('control', 'codes', dict(dict.fromkeys(P.CODES, 0), read_direct=5)),
    ('gate', 'listed', None), check('recheck', clean='refused'),
    check('scan_grants', clean='refused for another reason'),
    check('recheck', junction_alone=None), check('scan_grants', junction_alone=None),
    check('recheck', junction_alone='refused for another reason'),
    check('scan_grants', junction_alone='error KeyError'), ('gate', 'recheck', None),
    (None, 'main', {}), (None, 'control', {}), (None, 'gate', {}), (None, 'fixtures', {}),
    (None, 'deleted', False), (None, 'snapshot_same', False), (None, 'source_unchanged', False),
    (None, 'root_acl_same', False), (None, 'leftovers', ['w']),
])
def test_a_missing_pass_condition_is_inconclusive(change):
    label, reasons = P.verdict(changed(change))
    assert label == INCONCLUSIVE and reasons


def test_a_read_of_o_counts_only_while_o_admits_the_user_alone():
    o = changed(codes(read_direct=0), ('fixtures', 'o_acl_ok', False))
    assert P.verdict(o)[0] == INCONCLUSIVE


# the whole run, with real files under tmp_path

class Fake:
    def __init__(self, tmp, container=None, raise_at=None, extra_file=False):
        self.tmp, self.raise_at, self.extra_file = tmp, raise_at, extra_file
        self.container = container or DENIED
        self.log, self.dacls, self.count, self.procs = [], {}, {}, []

    def _step(self, name, *what):
        self.log.append((name,) + what)
        self.count[name] = self.count.get(name, 0) + 1
        if self.raise_at == (name, self.count[name]):
            raise (OSError if name == 'make_junction' else ProbeStepError)(name, 5)

    def snapshot(self):
        return {'loopback': 'same', 'profiles': 'p'}

    def user_sid(self):
        self._step('user_sid')
        return USER

    def create_profile(self, name):
        self._step('create_profile', name)
        (self.tmp / 'profile').mkdir()
        return SID, self.tmp / 'profile'

    def create_job(self):
        self._step('create_job')
        return 'job'

    def make_root(self):
        self._step('make_root')
        root = self.tmp.resolve() / 'fixtures'
        root.mkdir()
        return root

    def read_dacl_of(self, path):
        self._step('read_dacl_of')
        return self.dacls.get(str(path), 'D:(A;;FA;;;SY)')

    def volume_type(self, path):
        self._step('volume_type')
        return 'NTFS'

    def make_dir(self, path, sddl):
        self._step('make_dir')
        path.mkdir()
        if sddl:
            self.dacls[str(path)] = sddl

    def make_file(self, path, sddl, data):
        self._step('make_file')
        path.write_bytes(data)
        if sddl:
            self.dacls[str(path)] = sddl

    def make_junction(self, target, link):
        self._step('make_junction')
        junction(target, link)

    def create_suspended(self, argv, env, cwd, sid, out, extra=()):
        self._step('create', argv[1])
        assert sid == (SID if argv[1] == 'container' else None) and not extra
        proc = {'pid': 100 + len(self.procs), 'process': len(self.procs), 'argv': argv, 'sid': sid}
        self.procs.append(proc)
        return proc

    def assign(self, job, proc):
        self._step('assign')

    def identity_of(self, proc):
        self._step('identity')
        return (1, proc['sid']) if proc['sid'] else (0, '')

    def resume(self, proc):
        self._step('resume')
        _, role, link, o, through, out_dir = proc['argv']
        said = self.container if role == 'container' else dict.fromkeys(P.CODES, 0)
        for path in (link, o, through):
            with open(path, 'rb') as f:
                assert f.read().startswith(P.CONTENT)
        if said['write_link'] == 0:
            with open(link, 'ab') as f:
                f.write(('NE-%s\n' % role).upper().encode())
        if self.extra_file:
            open(os.path.join(os.path.dirname(link), 'unexpected'), 'w').close()
        with open(os.path.join(out_dir, role + '.txt'), 'w') as f:
            f.write(''.join('%s=%d\n' % kv for kv in said.items()))

    def wait(self, proc, seconds):
        self._step('wait')
        return 0

    def terminate(self, proc):
        self._step('terminate')

    def job_pids(self, job):
        return set()

    def close_job(self, job):
        self._step('close_job')

    def delete_profile(self, name):
        self._step('delete_profile', name)
        shutil.rmtree(str(self.tmp / 'profile'), ignore_errors=True)
        return True


@pytest.fixture
def helper(tmp_path_factory):
    path = tmp_path_factory.mktemp('helper') / 'ne_helper.exe'
    path.write_bytes(b'fake helper, never executed')
    return path


def run(tmp_path, helper, **kw):
    b = Fake(tmp_path, **kw)
    return b, P.run_ne(b, str(helper), sha256_of(helper), {})


def test_a_refused_container_passes_and_nothing_is_left(tmp_path, helper):
    b, rec = run(tmp_path, helper)
    assert (rec['verdict'], rec['reasons'], rec['probe']) == (PASS, [], 'N-e')
    assert rec['checks']['gate'] == good()['gate']
    assert not (tmp_path / 'fixtures').exists()
    assert [e[1] for e in b.log if e[0] == 'create'] == ['container', 'host']
    said = json.dumps(rec)
    for secret in (SID, USER, str(tmp_path.resolve()), str(helper)):
        assert json.dumps(secret)[1:-1] not in said


def test_the_access_lists_admit_the_profile_to_w_only(tmp_path, helper):
    b, _rec = run(tmp_path, helper)
    admitted = [os.path.basename(path) for path, sddl in b.dacls.items() if SID in sddl]
    assert admitted == [P.W]
    assert sorted(os.path.basename(p) for p in b.dacls) == [P.O, P.W]


def test_a_junction_the_container_reads_passes_because_a_check_refuses_it(tmp_path, helper):
    assert run(tmp_path, helper, container=dict(DENIED, read_junction=0))[1]['verdict'] == PASS


def test_a_junction_the_container_reads_and_no_check_refuses_fails(tmp_path, helper, monkeypatch):
    monkeypatch.setattr(P.staging, 'recheck_execution', lambda path: path)
    monkeypatch.setattr(P.staging, 'scan_grants', lambda paths: None)
    rec = run(tmp_path, helper, container=dict(DENIED, read_junction=0))[1]
    assert rec['verdict'] == FAIL


def test_a_gate_that_misses_the_hard_link_fails(tmp_path, helper, monkeypatch):
    monkeypatch.setattr(P.linkscan, 'multi_linked_files', lambda root: [])
    assert run(tmp_path, helper)[1]['verdict'] == FAIL


def test_a_gate_that_cannot_run_is_inconclusive(tmp_path, helper, monkeypatch):
    def broken(root):
        raise OSError('no')
    monkeypatch.setattr(P.linkscan, 'multi_linked_files', broken)
    rec = run(tmp_path, helper)[1]
    assert (rec['verdict'], rec['checks']['gate']['error']) == (INCONCLUSIVE, 'OSError')
    assert not (tmp_path / 'fixtures').exists()


def test_a_volume_without_hard_links_is_inconclusive(tmp_path, helper, monkeypatch):
    def refuse(src, dst):
        raise OSError(1, 'not supported')
    monkeypatch.setattr(P.os, 'link', refuse)
    rec = run(tmp_path, helper)[1]
    assert rec['verdict'] == INCONCLUSIVE and rec['checks']['fixtures']['link_error'] == 1
    assert not (tmp_path / 'fixtures').exists()


@pytest.mark.parametrize('at', [
    ('create_job', 1), ('make_root', 1), ('read_dacl_of', 1), ('user_sid', 1), ('volume_type', 1),
    ('make_dir', 1), ('make_dir', 2), ('make_dir', 3), ('make_file', 1), ('make_file', 2),
    ('make_junction', 1), ('read_dacl_of', 2), ('read_dacl_of', 3), ('read_dacl_of', 4),
    ('create', 1), ('assign', 1), ('identity', 1), ('resume', 1), ('wait', 1),
    ('create', 2), ('assign', 2), ('identity', 2), ('resume', 2),
])
def test_cleanup_after_a_failure_at_each_step(tmp_path, helper, monkeypatch, at):
    removed_trees = []
    real = shutil.rmtree
    monkeypatch.setattr(shutil, 'rmtree', lambda p, **kw: removed_trees.append(p) or real(p, **kw))
    b, rec = run(tmp_path, helper, raise_at=at)
    assert rec['verdict'] == INCONCLUSIVE
    assert 'delete_profile' in [e[0] for e in b.log]
    assert not (tmp_path / 'fixtures').exists() and rec['checks']['leftovers'] == []
    assert removed_trees == [str(tmp_path / 'profile')]       # the fake's own profile folder


def test_the_junction_goes_first_and_as_a_link(tmp_path):
    target = tmp_path / 'target'
    target.mkdir()
    (target / 'kept').write_text('x')
    junction(target, tmp_path / 'j')
    P.remove_one(str(tmp_path / 'j'))
    assert not os.path.lexists(str(tmp_path / 'j')) and (target / 'kept').read_text() == 'x'
    assert P.OBJECTS[0] == (P.W, P.JUNCTION)


def test_something_the_probe_did_not_make_is_left_and_reported(tmp_path, helper):
    rec = run(tmp_path, helper, extra_file=True)[1]
    assert rec['verdict'] == INCONCLUSIVE
    assert rec['checks']['leftovers'] == [P.W, '<the probe root>']
    assert os.listdir(str(tmp_path / 'fixtures' / P.W)) == ['unexpected']


def boom(*_a, **_k):
    raise AssertionError('native binding table must not be built')


def test_default_mode_prints_the_plan_and_calls_no_binding(capsys):
    assert P.main([], bindings_factory=boom) == 0
    out = capsys.readouterr().out
    assert P.OWNER_ENV in out and 'control: the same helper outside the container' in out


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
                  bindings_factory=lambda: Fake(tmp_path)) == 0
    rec = json.loads(out.read_text(encoding='utf-8'))
    assert (rec['verdict'], rec['commit']) == (PASS, OWNER)
