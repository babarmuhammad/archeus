"""N-e probe: fakes only. No Win32 binding and no child process in any test. The files, hard
links and junctions are real ones under tmp_path (a symlink stands for the junction elsewhere)."""
import ctypes
import json
import os
import re
import shutil
import sys
import types
from pathlib import Path

import pytest

from archeus.node import appcontainer_spec
from tools.pv20_appc import nb2_probe
from tools.pv20_appc import ne_probe as P
from tools.pv20_appc.nd0_probe import FAIL, INCONCLUSIVE, PASS, ProbeStepError, sha256_of

OWNER = 'a' * 40
SID = 'S-1-15-2-fake'
USER = 'S-1-5-21-fake'
DENIED = dict(dict.fromkeys(P.CODES, 5), read_own=0, write_own=0)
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
        'root_acl_same': True, 'leftovers': [], 'snapshot_read': {'loopback': True, 'profiles': True},
        'fixtures': {'link_error': 0, 'junction_error': 0, 'w_acl_ok': True, 'own_acl_ok': True,
                     'o_acl_ok': True},
        'gate': {'listed': [P.LINK], 'error': None, 'link_intact': True,
                 'recheck': dict(SEEN), 'scan_grants': dict(SEEN)},
        'main': {'identity': True, 'exit': 0, 'codes': dict(DENIED), 'written': False,
                 'own_written': True},
        'control': {'identity': True, 'exit': 0, 'codes': dict.fromkeys(P.CODES, 0),
                    'written': True, 'own_written': True},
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


PASSED = check('recheck', junction_alone='passed')


def test_the_good_facts_pass():
    assert P.verdict(good()) == (PASS, [])


@pytest.mark.parametrize('changes', [
    # the container's results through the link are findings, listed by the gate
    [codes(read_link=0)],
    [codes(read_link=0, write_link=0), ('main', 'written', True)],
    # any Windows error is a recorded number
    [codes(read_junction=448, read_link=2)],
    # a junction that nothing refuses is no route while the container cannot read through it
    [PASSED],
    # scan_grants is recorded and does not count, whatever it says
    [codes(read_junction=0), check('scan_grants', junction_alone='passed')],
    [('gate', 'scan_grants', None)],
    # a junction that the container reads, refused before a start
    [codes(read_junction=0)],
])
def test_findings_that_are_not_a_fail(changes):
    assert P.verdict(changed(*changes)) == (PASS, [])


@pytest.mark.parametrize('changes', [
    [('gate', 'listed', [])],
    [('gate', 'listed', ['other.txt'])],
    [codes(read_junction=0), PASSED],
    [codes(read_junction=0), PASSED, check('scan_grants', junction_alone='refused')],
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
    ('gate', 'listed', None), ('gate', 'listed', [P.LINK, 'own.txt']), ('gate', 'link_intact', False),
    check('recheck', clean='refused'), check('recheck', junction_alone=None),
    check('recheck', junction_alone='refused for another reason'), ('gate', 'recheck', None),
    ('fixtures', 'own_acl_ok', False),
    codes(read_own=5), codes(write_own=5), codes(read_own=None), ('main', 'own_written', False),
    ('control', 'own_written', False),
    (None, 'snapshot_read', {'loopback': False, 'profiles': True}), (None, 'snapshot_read', {}),
    (None, 'main', {}), (None, 'control', {}), (None, 'gate', {}), (None, 'fixtures', {}),
    (None, 'deleted', False), (None, 'snapshot_same', False), (None, 'source_unchanged', False),
    (None, 'root_acl_same', False), (None, 'leftovers', ['w']),
])
def test_a_missing_pass_condition_is_inconclusive(change):
    label, reasons = P.verdict(changed(change))
    assert label == INCONCLUSIVE and reasons


def test_a_hard_link_that_vanished_is_no_fail():
    assert P.verdict(changed(('gate', 'listed', []), ('gate', 'link_intact', False)))[0] \
        == INCONCLUSIVE


def test_a_read_of_o_counts_only_while_o_admits_the_user_alone():
    o = changed(codes(read_direct=0), ('fixtures', 'o_acl_ok', False))
    assert P.verdict(o)[0] == INCONCLUSIVE


# the whole run, with real files under tmp_path

def as_read_back(sddl):
    """Windows writes FRFW back as the combined mask, and marks a protected list PAI."""
    return sddl.replace('D:P(', 'D:PAI(').replace('FRFW', '0x12019f')

class Fake:
    def __init__(self, tmp, container=None, raise_at=None, extra_file=False, wrong=None,
                 write_nothing=False, hang=0, stuck=False,
                 first_marks=False, tamper=False):
        self.tmp, self.raise_at, self.extra_file = tmp, raise_at, extra_file
        self.wrong, self.write_nothing = wrong or {}, write_nothing
        self.argv, self.empty_snapshot = [], False
        self.hang, self.stuck, self.hosts = hang, stuck, []
        self.first_marks, self.tamper, self.ran = first_marks, tamper, []
        self.container = container or DENIED
        self.log, self.dacls, self.count, self.procs = [], {}, {}, []

    def _step(self, name, *what):
        self.log.append((name,) + what)
        self.count[name] = self.count.get(name, 0) + 1
        if self.raise_at == (name, self.count[name]):
            raise (OSError if name == 'make_junction' else ProbeStepError)(name, 5)

    def snapshot(self):
        return {'loopback': '' if self.empty_snapshot else 'same', 'profiles': 'p'}

    def lower_priority(self):
        self._step('lower_priority')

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
        path = Path(path)
        wrong = self.wrong.get((path.name, self.count['read_dacl_of']), self.wrong.get(path.name))
        if wrong:
            return wrong
        if str(path) in self.dacls:
            return as_read_back(self.dacls[str(path)])
        return 'D:AI(A;ID;FA;;;SY)'

    def volume_type(self, path):
        self._step('volume_type')
        return 'NTFS'

    def make_host_folder(self):
        self._step('make_host_folder')
        self.hosts.append(self.tmp.resolve() / ('host%d' % len(self.hosts)))
        self.hosts[-1].mkdir()
        return self.hosts[-1]

    def state_of(self, proc):
        self._step('state_of')
        return {'status': 'running', 'cpu_s': 0.0}

    def make_dir(self, path, sddl):
        self._step('make_dir')
        path.mkdir()
        if sddl:
            self.dacls[str(path)] = sddl

    def make_file(self, path, sddl, data):
        self._step('make_file')
        path.write_bytes(data)
        parent = self.dacls.get(str(path.parent))
        if sddl:
            self.dacls[str(path)] = sddl
        elif parent:        # inherited: what Windows would read back on a child
            self.dacls[str(path)] = parent.replace('D:P', 'D:AI').replace(';OICI;', ';ID;')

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
        self.argv.append(list(proc['argv'][1:]))
        if proc['argv'][1] == 'host' and self.hang:
            self.hang, proc['hung'] = self.hang - 1, True
            if self.first_marks:
                for path in (proc['argv'][3], proc['argv'][5]):
                    with open(path, 'ab') as f:
                        f.write(b'NE-HOST\n')
                self.write_nothing = True
            return
        if proc['argv'][1] == 'container' and self.tamper:
            Path(proc['argv'][0]).write_bytes(b'changed from inside')
        if proc['argv'][1] == 'host':
            self.ran.append(Path(proc['argv'][0]).read_bytes())
        _, role, link, o, through, own, out_dir = proc['argv']
        said = self.container if role == 'container' else dict.fromkeys(P.CODES, 0)
        for path in (link, o, through, own):
            with open(path, 'rb') as f:
                assert f.read().startswith(P.CONTENT)
        for code, path in ((said['write_link'], link), (said['write_own'], own)):
            if code == 0 and not self.write_nothing:
                with open(path, 'ab') as f:
                    f.write(('NE-%s\n' % role).upper().encode())
        if self.extra_file:
            open(os.path.join(os.path.dirname(link), 'unexpected'), 'w').close()
        with open(os.path.join(out_dir, role + '.txt'), 'w') as f:
            f.write(''.join('%s=%d\n' % kv for kv in said.items()))

    def wait(self, proc, seconds):
        self._step('wait')
        return None if proc.get('hung') else 0

    def terminate(self, proc):
        self._step('terminate')

    def job_pids(self, job):
        return set()

    def close_job(self, job):
        self._step('close_job')
        for proc in self.procs:         # kill on close
            proc['hung'] = proc.get('hung') and self.stuck

    def delete_profile(self, name):
        self._step('delete_profile', name)
        shutil.rmtree(str(self.tmp / 'profile'), ignore_errors=True)
        return True


@pytest.fixture(autouse=True)
def in_ntfs_order(monkeypatch):
    """NTFS lists a folder by name, so the junction comes before the hard link; elsewhere the
    order is any, and the first problem met is the one a check names."""
    listdir = os.listdir
    monkeypatch.setattr(os, 'listdir', lambda *a: sorted(listdir(*a)))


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
    assert rec['priority'] == 'below normal' and rec['checks']['fixtures']['root_name'] == 'fixtures'
    assert not (tmp_path / 'fixtures').exists()
    assert [e[1] for e in b.log if e[0] == 'create'] == ['container', 'host']
    said = json.dumps(rec)
    for secret in (SID, USER, str(tmp_path.resolve()), str(helper)):
        assert json.dumps(secret)[1:-1] not in said


def test_the_control_shares_no_folder_with_the_container(tmp_path, helper):
    b, rec = run(tmp_path, helper)
    (inside, outside) = [p['argv'] for p in b.procs]
    profile = str(tmp_path / 'profile')
    assert inside[0].startswith(profile) and inside[-1].startswith(profile)
    assert not any(a.startswith(profile) for a in outside)
    assert [len(rec['checks']['control']['tries']), len(b.hosts)] == [1, 1]
    assert not b.hosts[0].exists()


def test_a_control_that_does_not_end_is_started_one_more_time(tmp_path, helper):
    b, rec = run(tmp_path, helper, hang=1)
    assert (rec['verdict'], rec['reasons']) == (PASS, [])
    first, second = rec['checks']['control']['tries']
    assert (first['exit'], first['state']['status'], second['exit']) == (None, 'running', 0)
    names = [e[:2] if e[0] == 'create' else e[0] for e in b.log]
    assert names.count(('create', 'container')) == 1
    # the first one was ended before the second started
    starts = [i for i, n in enumerate(names) if n == ('create', 'host')]
    assert 'close_job' in names[starts[0]:starts[1]]
    assert not any(h.exists() for h in b.hosts)


def test_a_control_that_never_ends_is_inconclusive_after_two(tmp_path, helper):
    b, rec = run(tmp_path, helper, hang=9)
    assert rec['verdict'] == INCONCLUSIVE and 'control: the helper ended with None' in rec['reasons']
    assert [e[1] for e in b.log if e[0] == 'create'] == ['container', 'host', 'host']
    assert rec['checks']['leftovers'] == []


def test_only_the_last_control_s_markers_count(tmp_path, helper):
    c = run(tmp_path, helper, hang=1, first_marks=True)[1]
    assert c['verdict'] == INCONCLUSIVE
    c = c['checks']['control']
    assert (c['exit'], c['written'], c['own_written']) == (0, False, False)


def test_the_control_runs_the_named_program_not_the_copy_a_container_can_change(tmp_path, helper):
    b, rec = run(tmp_path, helper, tamper=True)
    assert b.ran == [helper.read_bytes()] and rec['checks']['control']['exit'] == 0


def test_a_control_copy_that_differs_is_never_started(tmp_path, helper, monkeypatch):
    real = shutil.copyfile

    def other(src, dst, **kw):
        real(src, dst, **kw)
        if 'host' in os.path.basename(os.path.dirname(str(dst))):
            Path(dst).write_bytes(b'something else')
    monkeypatch.setattr(shutil, 'copyfile', other)
    b, rec = run(tmp_path, helper)
    assert rec['verdict'] == INCONCLUSIVE and rec['checks']['leftovers'] == []
    assert [e[1] for e in b.log if e[0] == 'create'] == ['container']


def test_a_control_that_cannot_start_is_on_record(tmp_path, helper):
    rec = run(tmp_path, helper, raise_at=('resume', 2))[1]
    (one,) = rec['checks']['control']['tries']
    assert one['exit'] is None and one['printed'].startswith('not read')


def test_no_second_control_beside_one_that_could_not_be_ended(tmp_path, helper):
    b, rec = run(tmp_path, helper, hang=1, stuck=True)
    assert rec['verdict'] == INCONCLUSIVE
    assert [e[1] for e in b.log if e[0] == 'create'] == ['container', 'host']


def test_a_state_that_cannot_be_read_does_not_waste_the_second_start(tmp_path, helper):
    rec = run(tmp_path, helper, hang=1, raise_at=('state_of', 1))[1]
    assert rec['verdict'] == PASS
    assert rec['checks']['control']['tries'][0]['state'] == 'not read: ProbeStepError'


def test_a_folder_of_the_control_left_behind_is_reported(tmp_path, helper, monkeypatch):
    real = shutil.rmtree

    def busy(path, **kw):
        if 'host' in os.path.basename(str(path)):
            raise OSError(32, 'in use')
        real(path, **kw)
    monkeypatch.setattr(shutil, 'rmtree', busy)
    rec = run(tmp_path, helper)[1]
    assert rec['verdict'] == INCONCLUSIVE
    assert rec['checks']['leftovers'] == ['<a folder of the control>']


def test_the_access_lists_admit_the_profile_to_w_only(tmp_path, helper):
    b, _rec = run(tmp_path, helper)
    admitted = [os.path.basename(path) for path, sddl in b.dacls.items() if SID in sddl]
    assert sorted(admitted) == [P.OWN, P.W]         # own.txt by inheritance, nothing outside W
    assert sorted(os.path.basename(p) for p in b.dacls) == [P.O, P.OWN, P.W]


def test_a_junction_the_container_reads_passes_because_a_check_refuses_it(tmp_path, helper):
    assert run(tmp_path, helper, container=dict(DENIED, read_junction=0))[1]['verdict'] == PASS


def test_a_junction_the_container_reads_and_no_check_refuses_fails(tmp_path, helper, monkeypatch):
    monkeypatch.setattr(P.staging, 'recheck_execution', lambda path: path)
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
    ('create_job', 1), ('make_root', 1), ('read_dacl_of', 1), ('user_sid', 1),
    ('make_dir', 1), ('make_dir', 2), ('make_dir', 3), ('make_file', 1), ('make_file', 2),
    ('make_file', 3), ('make_junction', 1), ('read_dacl_of', 2), ('read_dacl_of', 3),
    ('read_dacl_of', 4), ('read_dacl_of', 5), ('read_dacl_of', 6),
    ('create', 1), ('assign', 1), ('identity', 1), ('resume', 1), ('wait', 1),
    ('create', 2), ('assign', 2), ('identity', 2), ('resume', 2), ('make_host_folder', 1),
    ('create_job', 2), ('wait', 2),
])
def test_cleanup_after_a_failure_at_each_step(tmp_path, helper, monkeypatch, at):
    removed_trees = []
    real = shutil.rmtree
    monkeypatch.setattr(shutil, 'rmtree', lambda p, **kw: removed_trees.append(p) or real(p, **kw))
    b, rec = run(tmp_path, helper, raise_at=at)
    assert rec['verdict'] == INCONCLUSIVE, at
    assert 'delete_profile' in [e[0] for e in b.log]
    assert not (tmp_path / 'fixtures').exists() and rec['checks']['leftovers'] == []
    # the fake's own profile folder, and the control's
    assert removed_trees == [str(tmp_path / 'profile')] + [str(h) for h in b.hosts]


def test_the_junction_goes_first_and_as_a_link(tmp_path):
    target = tmp_path / 'target'
    target.mkdir()
    (target / 'kept').write_text('x')
    junction(target, tmp_path / 'j')
    P.remove_one(str(tmp_path / 'j'))
    assert not os.path.lexists(str(tmp_path / 'j')) and (target / 'kept').read_text() == 'x'
    assert P.OBJECTS[0] == (P.W, P.JUNCTION)


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(P, 'REMOVE_WAIT_S', 0)


def test_a_file_held_for_a_moment_is_removed_on_a_later_try(tmp_path, helper, monkeypatch):
    held, real = {'n': 2}, P.remove_one

    def busy(path):
        if path.endswith(P.OWN) and held['n']:
            held['n'] -= 1
            raise OSError(32, 'in use')
        real(path)
    monkeypatch.setattr(P, 'remove_one', busy)
    rec = run(tmp_path, helper)[1]
    assert (rec['verdict'], rec['checks']['leftovers'], held['n']) == (PASS, [], 0)


def test_something_the_probe_did_not_make_is_left_and_reported(tmp_path, helper):
    rec = run(tmp_path, helper, extra_file=True)[1]
    assert rec['verdict'] == INCONCLUSIVE
    assert rec['checks']['leftovers'] == [P.W, '<the probe root>']
    assert os.listdir(str(tmp_path / 'fixtures' / P.W)) == ['unexpected']


# one test for each wrong version of the review

def test_the_helper_gets_exactly_these_paths(tmp_path, helper):
    b, _rec = run(tmp_path, helper)
    root, tmp = tmp_path.resolve() / 'fixtures', tmp_path / 'profile' / 'tmp'
    paths = [str(x) for x in (root / 'w' / 'link.txt', root / 'outside' / 'o.txt',
                              root / 'w' / 'junction' / 'o.txt', root / 'w' / 'own.txt', tmp)]
    assert b.argv == [['container'] + paths, ['host'] + paths[:-1] + [str(b.hosts[0] / 'tmp')]]


def test_the_exact_access_lists():
    assert P.w_sddl('U', 'S') == 'D:P(A;OICI;FA;;;U)(A;OICI;FRFW;;;S)S:(ML;OICI;NW;;;LW)'
    assert P.o_sddl('U') == 'D:P(A;;FA;;;U)'


def test_the_administrator_alias_is_the_user():
    assert P.access('D:PAI(A;;FA;;;LA)', USER) == P.expected('', USER)


WRONG_W = [
    'D:PAI(A;OICI;FA;;;%s)(A;OICI;FA;;;%s)S:AI(ML;OICI;NW;;;LW)' % (USER, SID),     # full access
    'D:PAI(A;OICI;FA;;;%s)(A;;0x12019f;;;%s)S:AI(ML;OICI;NW;;;LW)' % (USER, SID),   # not inheritable
    'D:PAI(A;OICI;FA;;;%s)(A;OICI;0x12019f;;;%s)' % (USER, SID),                    # no label
    'D:AI(A;OICI;FA;;;%s)(A;OICI;0x12019f;;;%s)S:AI(ML;OICI;NW;;;LW)' % (USER, SID),
]


@pytest.mark.parametrize('name, key, sddl', [('w', 'w_acl_ok', s) for s in WRONG_W] + [
    ('own.txt', 'own_acl_ok', 'D:AI(A;ID;FA;;;SY)'),
    ('o.txt', 'o_acl_ok', 'D:AI(A;;FA;;;%s)' % USER),                   # not protected
    ('o.txt', 'o_acl_ok', 'D:PAI(A;;FA;;;%s)(A;;FA;;;WD)' % USER),
    ('o.txt', 'o_acl_ok', 'D:PAI(A;;FR;;;%s)' % USER),
])
def test_a_wrong_list_read_back_is_seen(tmp_path, helper, name, key, sddl):
    rec = run(tmp_path, helper, wrong={name: sddl})[1]
    assert rec['checks']['fixtures'][key] is False and rec['verdict'] == INCONCLUSIVE


def test_a_list_of_o_that_changed_with_the_link_is_seen(tmp_path, helper):
    rec = run(tmp_path, helper, wrong={('o.txt', 5): 'D:PAI(A;;FA;;;WD)'})[1]
    assert rec['checks']['fixtures']['o_acl_ok'] is False


def test_a_write_the_helper_reports_and_the_host_does_not_see(tmp_path, helper):
    rec = run(tmp_path, helper, write_nothing=True,
              container=dict(DENIED, write_link=0))[1]
    main = rec['checks']['main']
    assert (main['written'], main['own_written']) == (False, False)
    assert rec['verdict'] == INCONCLUSIVE


def test_a_changed_root_list_is_seen(tmp_path, helper):
    rec = run(tmp_path, helper, wrong={('fixtures', 6): 'D:AI(A;ID;FA;;;WD)'})[1]
    assert rec['checks']['root_acl_same'] is False and rec['verdict'] == INCONCLUSIVE


def test_the_junction_is_checked_alone(tmp_path, helper, monkeypatch):
    real, seen = P.staging.recheck_execution, []

    def spy(path):
        seen.append((os.path.basename(path), os.path.lexists(os.path.join(path, P.LINK))))
        return real(path)
    monkeypatch.setattr(P.staging, 'recheck_execution', spy)
    run(tmp_path, helper)
    assert seen == [('clean', False), ('w', True), ('w', False)]


@pytest.mark.skipif(os.name != 'nt', reason='drive letters')
def test_a_root_that_is_not_a_drive_path_is_refused(tmp_path, helper, monkeypatch):
    monkeypatch.setattr(P, 'plain_drive', lambda path: False)
    rec = run(tmp_path, helper)[1]
    assert rec['verdict'] == INCONCLUSIVE and rec['checks']['main'] == {}
    assert not (tmp_path / 'fixtures').exists()


def test_plain_drive():
    assert P.plain_drive('C:\\x')
    for path in ('\\\\server\\share', '\\\\?\\C:\\x', '/tmp/x'):
        assert not P.plain_drive(path)


def test_the_helper_asks_what_the_probe_reads():
    source = (Path(P.__file__).parent / 'ne_helper.cs').read_text(encoding='utf-8')
    assert tuple(re.findall(r'Ask\("(\w+)"', source)) == P.CODES


def test_a_volume_type_that_cannot_be_read_does_not_waste_the_run(tmp_path, helper):
    rec = run(tmp_path, helper, raise_at=('volume_type', 1))[1]
    assert rec['verdict'] == PASS and rec['checks']['fixtures']['volume'] == 'error 5'


def test_a_snapshot_that_reads_nothing_is_inconclusive(tmp_path, helper):
    b = Fake(tmp_path)
    b.empty_snapshot = True
    rec = P.run_ne(b, str(helper), sha256_of(helper), {})
    assert rec['verdict'] == INCONCLUSIVE and rec['checks']['snapshot_same'] is True


def test_the_names_are_printed_before_anything_can_crash(tmp_path, helper, capsys):
    rec = run(tmp_path, helper, raise_at=('make_dir', 1))[1]
    out = capsys.readouterr().out
    assert 'profile %s' % rec['profile'] in out and 'folder fixtures' in out


def test_a_priority_that_cannot_be_lowered_does_not_waste_the_run(tmp_path, helper):
    rec = run(tmp_path, helper, raise_at=('lower_priority', 1))[1]
    assert rec['verdict'] == PASS and rec['priority'] == 'not lowered: ProbeStepError'


# --self-check

class Alone(Fake):
    """Fails on anything the self-check may not touch."""
    def _step(self, name, *what):
        assert name in ('make_root', 'user_sid', 'volume_type', 'make_dir', 'make_file',
                        'read_dacl_of'), name
        super()._step(name, *what)

    def snapshot(self):
        raise AssertionError('not part of the self-check')


def self_check(tmp_path, **kw):
    return P.main(['--self-check'], bindings_factory=lambda: Alone(tmp_path, **kw))


@pytest.fixture
def invented_sid(monkeypatch):
    monkeypatch.setattr(P, 'SELF_CHECK_SID', SID)


def test_the_self_check_passes_and_leaves_nothing(tmp_path, invented_sid, capsys, monkeypatch):
    monkeypatch.setattr(P.os, 'link', boom)
    assert self_check(tmp_path) == 0
    out = capsys.readouterr().out
    assert 'self-check: PASS' in out and 'made: outside/o.txt' in out
    assert not (tmp_path / 'fixtures').exists()
    assert USER not in out and str(tmp_path) not in out


def test_the_self_check_prints_what_was_read_back_without_the_user(tmp_path, invented_sid, capsys):
    self_check(tmp_path, wrong={'w': WRONG_W[0]})
    out = capsys.readouterr().out
    assert 'read back w: ' + WRONG_W[0].replace(USER, '<user>') in out
    assert 'read back own: ' in out and 'read back o: ' in out and USER not in out


def test_an_inherited_list_without_the_inherited_mark_is_the_same(tmp_path, helper):
    bare = P.w_sddl(USER, SID).replace('D:P', 'D:AI').replace(';OICI;', ';;')
    rec = run(tmp_path, helper, wrong={'own.txt': bare})[1]
    assert rec['checks']['fixtures']['own_acl_ok'] is True and rec['verdict'] == PASS
    assert 'lists' not in rec['checks']['fixtures'] and USER not in json.dumps(rec)


@pytest.mark.parametrize('kw', [
    {'wrong': {'w': WRONG_W[0]}}, {'wrong': {'own.txt': 'D:AI(A;ID;FA;;;SY)'}},
    {'wrong': {'o.txt': 'D:AI(A;ID;FA;;;SY)'}},          # make_file dropped its list
    {'raise_at': ('volume_type', 1)}, {'raise_at': ('make_dir', 1)},
    {'raise_at': ('make_file', 2)}, {'raise_at': ('read_dacl_of', 2)},
    {'raise_at': ('make_root', 1)}, {'wrong': {('fixtures', 5): 'D:AI(A;ID;FA;;;WD)'}},
])
def test_the_self_check_names_what_failed(tmp_path, invented_sid, capsys, kw):
    assert self_check(tmp_path, **kw) == 2
    out = capsys.readouterr().out
    assert 'failed at: ' in out and 'self-check: FAILED' in out
    assert not (tmp_path / 'fixtures').exists()


def test_the_native_file_calls_pass_their_list_on(monkeypatch, tmp_path):
    """The native table on a fake ctypes library: no Windows call is made."""
    calls = []

    class Function:
        def __init__(self, name):
            self.name = name

        def __call__(self, *args):
            calls.append((self.name,) + args)
            if self.name.startswith('ConvertStringSecurity'):
                args[2]._obj.value = 4242
            return 0 if self.name == 'GetNamedSecurityInfoW' else 1

    class Library:
        def __init__(self, *_a, **_k):
            pass

        def __getattr__(self, name):
            fn = Function(name)
            setattr(self, name, fn)
            return fn

    monkeypatch.setattr(ctypes, 'WinDLL', Library, raising=False)
    monkeypatch.setitem(sys.modules, '_winapi', types.ModuleType('_winapi'))
    monkeypatch.setattr(nb2_probe, 'native_bindings', lambda: object())
    b = P.native_bindings()
    b.make_dir(tmp_path / 'd', 'D:P')
    b.make_dir(tmp_path / 'e', None)
    b.make_file(tmp_path / 'f', 'D:P', b'x')
    b.make_file(tmp_path / 'g', None, b'x')

    def lists(name, at):
        return [None if c[at] is None else c[at]._obj.lpSecurityDescriptor
                for c in calls if c[0] == name]
    assert lists('CreateDirectoryW', 2) == [4242, None]
    assert lists('CreateFileW', 4) == [4242, None]
    assert [c[1] for c in calls if c[0].startswith('ConvertStringSecurity')] == ['D:P', 'D:P']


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
