r"""T-411 hand-mutant pass on archeus/node/mxc.py: tests that fail on wrong code.

Twenty security-relevant conditions in mxc.py were read and judged by hand (the full
list with file:line and verdict is in the T-411 report). Sixteen are COVERED by the
existing suites (test_node_mxc.py, test_node_mxc_gaps.py, test_node_mxc_policy.py,
test_gaps_node_mxc.py, test_gaps2_node_mxc_a/b.py, test_gaps23_mxc_a.py,
test_pv20_mxc_policy_b4.py, test_gaps27_node_mxc_verifier_a.py). Four are UNCOVERED,
meaning an implementation that inverted, removed or loosened that condition would
still pass every existing test that runs; each gets its test here:

1. mxc.py:82 `stat.S_ISLNK(info.st_mode)` (ancestor loop)     The existing ancestor
   cases are a real-symlink test (skips where symlink creation is refused, e.g. an
   unprivileged Windows review run) and a fake-lstat test that only sets
   `st_file_attributes` (test_alias_in_grant_ancestor_refuses). An lstat that reports
   a symlink by MODE only, with no reparse attribute, is pinned by no running test:
   dropping the S_ISLNK leg from the ancestor check survives the whole suite.
2. mxc.py:97 `stat.S_ISLNK(info.st_mode)` (entry walk)         Same leg inside the
   walk. The existing entry cases fake the attribute (test_reparse_point_in_grant_
   refuses_without_following) or use a real symlink (test_an_alias_inside_a_grant_
   is_refused, skip-if-unavailable). Without the S_ISLNK leg a symlink entry falls
   into the `elif not S_ISREG` arm and refuses as 'unsupported grant object' instead
   of 'alias in grant' - a match this test pins; the existing cases cannot see it.
3. mxc.py:265 `except (KeyError, TypeError, ValueError, OSError)`   Every existing
   tamper feeds the try block data that raises ValueError; no test forges a SECTION
   (lifecycle/process/filesystem/ui/telemetry) into a non-container or a grant list
   entry into an unhashable, all of which raise TypeError inside the try. Dropping
   `TypeError` from the wrap lets it escape `validate_policy` past the
   `except MxcUnavailable` callers (the exact T-661#17 class the raising schema
   validator test names for the other seam).
4. mxc.py:333 `self.switches.native_run if self.switches is not None else
   NATIVE_RUN_ENABLED`   No existing NativeMxc.spawn test ever passes `switches`;
   the whole switch side of the gate is dead in the suite. Both halves are pinned:
   closed switches must refuse even with the module flag open, and the reviewed
   all-open bundle must launch even with the module flag closed (pv20_activate
   opens only the switches).

Fakes only: the transport, child and lstat are plain objects, `linkscan.
multi_linked_files` is stubbed at the same seam the existing gaps suites stub it,
and no real symlink, hardlink, process, job, sleep or network call exists - so every
test runs identically on this Linux container and on the Windows review run, none
skips. No source file is edited.
"""

import os
import stat
from types import SimpleNamespace

import pytest

from archeus.node import linkscan, mxc
from archeus.node.pv20_switches import Pv20Switches

def policy(tmp_path, **changes):
    work = tmp_path / 'work'
    work.mkdir(exist_ok=True)
    env = {'SYSTEMROOT': str(tmp_path / 'sysroot'), 'LOCALAPPDATA': str(tmp_path / 'localappdata')}
    args = dict(workspace=str(work), cwd=str(work),
                command_line='agent.exe /d /c echo fixture', env=env, timeout_ms=1000)
    args.update(changes)
    return mxc.compile_policy(**args)


def fake_lstat(monkeypatch, targets):
    """Replace os.lstat answers for the named paths only - the same seam
    test_node_mxc_gaps.py:63 uses - with a mode-only lie: st_file_attributes stays
    0, so only the S_ISLNK leg can see these entries (linkscan skips aliases itself,
    but stub the hardlink scan so this file cannot be affected by it)."""
    real = os.lstat

    def lstat(path, *args, **kwargs):
        spec = targets.get(os.fspath(path))
        if spec is not None:
            return SimpleNamespace(st_mode=spec['st_mode'], st_nlink=1,
                                   st_file_attributes=spec.get('attributes', 0))
        return real(path)

    monkeypatch.setattr(mxc.os, 'lstat', lstat)
    monkeypatch.setattr(linkscan, 'multi_linked_files', lambda root: [])


# --- 1. ancestor alias named only by its mode ---------------------------------


def test_an_ancestor_that_is_only_a_symlink_by_mode_refuses_the_grant(tmp_path, monkeypatch):
    """mxc.py:82 S_ISLNK leg, ancestor loop. tmp_path (the grant's parent) lies as a
    symlink with st_file_attributes 0: a mutant dropping the S_ISLNK conjunct reads
    it as an ordinary directory, walks on and COMPILES the grant - this test fails
    on that code, while every existing ancestor case passes it (the real-symlink
    case skips where symlink creation is refused, and the fake-lstat case sets the
    reparse attribute instead of the mode)."""
    fake_lstat(monkeypatch, {str(tmp_path): {'st_mode': stat.S_IFLNK | 0o777}})
    with pytest.raises(mxc.MxcUnavailable, match='alias in grant ancestor'):
        policy(tmp_path)


def test_an_ancestor_with_a_clean_lstat_still_passes_the_walk(tmp_path, monkeypatch):
    """Control for the entry above: with the same fake-lstat seam installed but no
    lie, the grant must compile and launch-side validation must stay quiet. A gate
    that refused everything (the opposite mutant) fails here, not only upstream."""
    fake_lstat(monkeypatch, {})
    compiled = policy(tmp_path)
    assert compiled.raw['filesystem']['readwritePaths'] == [str(tmp_path / 'work')]
    assert mxc.spawn(compiled, exe='unused', job=object(),
                     backend=mxc.FakeMxc([mxc.FakeOutcome()])) is not None


# --- 2. entry alias named only by its mode --------------------------------------


def test_a_symlink_entry_without_reparse_attributes_refuses_as_an_alias(tmp_path, monkeypatch):
    """mxc.py:97 S_ISLNK leg, entry walk. `alias` is a real file the walk sees, but
    its lstat lies S_IFLNK with st_file_attributes 0. The real code refuses it as
    'alias in grant'; with the S_ISLNK conjunct removed the entry is neither dir nor
    reg and the walk answers 'unsupported grant object' - the wrong rule, which this
    match rejects, while the attribute-only fake of the existing reparse test passes
    the mutant (it never exercises the mode leg)."""
    work = tmp_path / 'work'
    work.mkdir()
    (work / 'alias').write_text('synthetic')
    fake_lstat(monkeypatch, {str(work / 'alias'): {'st_mode': stat.S_IFLNK | 0o777}})
    with pytest.raises(mxc.MxcUnavailable) as caught:
        policy(tmp_path)
    assert 'alias in grant' in str(caught.value)
    assert 'unsupported grant object' not in str(caught.value)


# --- 3. a TypeError inside the validator must come back as a policy refusal ------


FORGE = {
    'lifecycle-not-a-dict': (('lifecycle',), 5),
    'process-not-a-dict': (('process',), 5),
    'filesystem-not-a-dict': (('filesystem',), 5),
    'ui-not-a-dict': (('ui',), 5),
    'telemetry-not-a-dict': (('telemetry',), 5),
    'unhashable-grant-entry': (('filesystem', 'readwritePaths'), [['inner']]),
}


@pytest.mark.parametrize('label', sorted(FORGE), ids=sorted(FORGE))
def test_a_section_that_raises_typeerror_inside_validation_refuses_as_policy(tmp_path, label):
    """mxc.py:265 the wrap is total, not ValueError-only. Each forgery raises
    TypeError *inside* the validate try (set(5) / set([['inner']]), never reaching
    the isinstance guards); removing `TypeError` from the except tuple would let it
    escape `validate_policy` as a raw TypeError, which every caller here - and the
    isolation seam's `except MxcUnavailable` - walks straight through. The refusal
    must be MxcUnavailable naming the policy, not the Python error."""
    path, value = FORGE[label]
    compiled = policy(tmp_path)
    node = compiled.raw
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    with pytest.raises(mxc.MxcUnavailable, match='invalid MXC policy'):
        mxc.validate_policy(compiled)


# --- 4. the switches side of the native gate ------------------------------------


class Recorder:
    """Plain-object transport: records calls, answers from scripts, owns no kernel."""

    def __init__(self):
        self.events = []
        self.child = SimpleNamespace(
            terminate=lambda: self.events.append('terminate'),
            wait=lambda timeout: self.events.append(('wait', timeout)))

    def stage_policy(self, raw):
        self.events.append('stage')
        return 'unused'

    def create_suspended(self, argv, *, policy):
        self.events.append('create')
        return self.child

    def assign_job(self, job, proc):
        assert proc is self.child
        self.events.append('assign')

    def in_job(self, job, proc):
        assert proc is self.child
        self.events.append('membership')
        return True

    def resume(self, proc):
        assert proc is self.child
        self.events.append('resume')
        return 1


def launcher(tmp_path):
    """An absolute launcher path on every platform (tmp_path is)."""
    return str(tmp_path / 'wxc-exec.exe')


def test_closed_switches_refuse_a_native_launch_even_with_the_module_flag_open(
        tmp_path, monkeypatch):
    """mxc.py:333 switch side, refuse half. No existing test constructs NativeMxc
    with `switches` at all (test_pv20_activate only pins the constructor's type
    gate), so a mutant reading only NATIVE_RUN_ENABLED passes the whole suite: an
    opened flag would launch even under the owner-closed PV-20 bundle. The switches
    must win, and nothing may be staged or created while asking."""
    monkeypatch.setattr(mxc, 'NATIVE_RUN_ENABLED', True)
    transport = Recorder()
    backend = mxc.NativeMxc(transport, lambda raw: True, switches=Pv20Switches())
    with pytest.raises(mxc.MxcUnavailable, match='native MXC execution disabled'):
        backend.spawn(policy(tmp_path), exe=launcher(tmp_path), job=object())
    assert transport.events == []


def test_the_reviewed_open_bundle_launches_even_with_the_module_flag_closed(
        tmp_path, monkeypatch):
    """mxc.py:333 switch side, accept half - the other mutant direction: a gate
    that ignored `switches` (module flag only) would make the PV-20 activation's
    open bundle inert here, and no existing test would notice. The open bundle must
    run the full ordering, and the child that comes back is the transport's."""
    monkeypatch.setattr(mxc, 'NATIVE_RUN_ENABLED', False)
    transport = Recorder()
    opened = Pv20Switches(**{name: True for name in vars(Pv20Switches())})
    backend = mxc.NativeMxc(transport, lambda raw: True, switches=opened)
    child = backend.spawn(policy(tmp_path), exe=launcher(tmp_path), job=object())
    assert child is transport.child
    assert transport.events == ['stage', 'create', 'assign', 'membership', 'resume']
