"""T-410: the hand-mutant pass on `archeus/node/staging.py` - the tests the twenty
most security-relevant conditions of that module still need.

Each existing test file on this module (tests/v1/unit/test_pv20_runtime_stage.py,
test_gaps_node_staging.py, test_gaps2_node_staging_b.py, test_gaps18_node_staging_g.py,
test_gaps27_staging_a.py, test_pv20_mxc_staging.py, test_pv20_mxc_staging_gaps.py,
test_pv20_mxc_pins.py, test_staging_seed.py, test_gaps20_node_staging_a.py,
test_r52_node_1.py, test_r52_winpaths_3.py, test_r52_t2230_b.py,
test_node_local_staging_gaps.py and the two guards in tests/v1/conftest.py) was read
against the twenty conditions of the T-410 review notes. Sixteen are pinned:
inverting, removing or loosening them breaks a named existing test. Four survive every
existing test, and each gets exactly one test here - the test fails on the mutated
code and passes on the real module:

1. staging.py:54-58 `_present` catches exactly `(FileNotFoundError, NotADirectoryError)`.
   Broadening that to `except OSError: return False` - the usual shape of a "treat an
   unreadable path as absent" bug - is noticed by no existing test: every faked `os.lstat`
   in the suite reports a wrong *mode*, none raises from a source lookup during planning.
   `test_a_source_entry_the_os_cannot_read_is_not_treated_as_absent` below.
2. staging.py:61-62 `_sig` is `(st_ino, st_dev, st_size, st_mtime_ns)`. The mtime arm is
   pinned (test_pv20_runtime_stage.py fakes `st_mtime_ns=1`), but no existing test ever
   drifts `st_ino` or `st_dev` of a source between planning and copying: deleting either
   field from the signature survives the whole suite, because an artifact swapped for a
   different file with the same size and mtime then copies, hashes and publishes cleanly.
   `test_a_source_that_changes_identity_after_planning_is_refused` below.
3. staging.py:66-69 `_sha` folds every 1 MiB chunk. No existing input is larger than
   1 MiB when it reaches `staging._sha` (the 1 MiB fixtures of test_gaps2_node_staging_b.py
   travel through `_write`'s own generator, and a `_sha` truncated to one chunk stays
   self-consistent between manifest, publication and `verify`), so a loop that stops after
   the first chunk is invisible. `test_sha_hashes_every_chunk_of_a_file_beyond_the_first`.
4. staging.py:27/121-123: the optional parts of `FILES` are copied when present. Every
   fixture of every existing test omits `vcruntime140_1.dll`, so dropping that name from
   `FILES` - a silent shrinking of the copied closure, which is what the isolated spawn
   then runs - is noticed by nothing.
   `test_the_second_crt_dll_is_copied_when_present`.

Offline and platform-neutral: no installed runtime is read (the guard in
tests/v1/conftest.py stands), no process, no network, no real link, no sleep. An alias
or a drifted entry is presented through the seams the existing tests use - a faked
`os.lstat` and a wrapped `staging._plan` - never through OS behaviour, so every row means
the same on Windows as on Linux and asserts on state, never on OS error text.
"""

import errno
import hashlib
import os
from types import SimpleNamespace

import pytest

from archeus.infra import paths
from archeus.node import staging

V = (3, 10)

SOURCE = {
    'python.exe': b'MZ a fake interpreter',
    'python3.dll': b'stable abi',
    'python310.dll': b'versioned',
    'vcruntime140.dll': b'crt',
    'Lib/os.py': b'# os',
    'Lib/encodings/__init__.py': b'# encodings',
    'DLLs/_x.pyd': b'pyd',
}

_STAT_FIELDS = ('st_mode', 'st_ino', 'st_dev', 'st_size', 'st_mtime_ns', 'st_nlink')


@pytest.fixture
def rt(tmp_path, archeus_home):
    """A synthetic install, a hook and an ARCHEUS_HOME: plain files only, nothing
    the installed interpreter."""
    src = tmp_path / 'py'
    for rel, data in SOURCE.items():
        p = src / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    hook = tmp_path / 'hooks' / 'hook.py'
    hook.parent.mkdir()
    hook.write_bytes(b'# the hook')
    archeus_home.mkdir()
    return SimpleNamespace(src=str(src), hook=str(hook), home=str(archeus_home), tmp=tmp_path)


def _stage(rt, version=V):
    return staging.stage(rt.src, rt.hook, version=version)


def _files(top):
    out = {}
    for d, _dirs, names in os.walk(top):
        for n in names:
            p = os.path.join(d, n)
            with open(p, 'rb') as f:
                out[os.path.relpath(p, top).replace(os.sep, '/')] = f.read()
    return out


def _published():
    try:
        names = os.listdir(paths.runtime_dir())
    except FileNotFoundError:
        return []
    return [n for n in names if not n.startswith('.tmp-')]


def _lie_after_planning(monkeypatch, target, **over):
    """`os.lstat` of *target* reports *over*, from the moment `staging._plan` has
    returned: the entry the planner signed, and the same entry the copy re-checks,
    are the real ones; everything after planning sees the swap."""
    real, want, planned = os.lstat, os.path.normcase(os.path.abspath(target)), []
    real_plan = staging._plan

    def plan(*a, **k):
        got = real_plan(*a, **k)
        planned.append(True)
        return got

    def fake(p, *a, **k):
        st = real(p, *a, **k)
        if not planned or os.path.normcase(os.path.abspath(p)) != want:
            return st
        fields = {n: getattr(st, n, 0) for n in _STAT_FIELDS}
        fields['st_file_attributes'] = getattr(st, 'st_file_attributes', 0)
        fields.update(over)
        return SimpleNamespace(**fields)
    monkeypatch.setattr(staging, '_plan', plan)
    monkeypatch.setattr(os, 'lstat', fake)


# 1. staging.py:54-58: `_present` answers "is this name there?" and may only
#    answer no for the two ways a name is genuinely not there. A wider `except
#    OSError: return False` would let the volume refusing to look at a source
#    file stand in for that file not existing: an optional runtime part the OS
#    could not read would simply vanish from the stage the isolated hook runs.

def test_a_source_entry_the_os_cannot_read_is_not_treated_as_absent(rt, monkeypatch):
    victim = os.path.join(rt.src, 'python3.dll')          # optional: absence would pass
    real, want = os.lstat, os.path.normcase(os.path.abspath(victim))

    def fake(p, *a, **k):
        if os.path.normcase(os.path.abspath(p)) == want:
            raise PermissionError(errno.EACCES, 'fixture: the volume refuses the look')
        return real(p, *a, **k)
    monkeypatch.setattr(os, 'lstat', fake)
    with pytest.raises(OSError) as caught:
        _stage(rt)
    assert not isinstance(caught.value, staging.StageError)   # the refusal, not a lie
    assert caught.value.errno == errno.EACCES             # the refusal travelled out
    assert os.listdir(rt.home) == []                      # nothing was staged behind it


# 2. staging.py:61-62: the signature a copy is checked against is inode, device,
#    size and mtime. A source swapped for a different file with the same size and
#    mtime - the swap a same-user writer makes - is only visible through the
#    identity fields; dropping either from `_sig` publishes that other file's
#    bytes under the planned manifest and name.

@pytest.mark.parametrize('field', ['st_ino', 'st_dev'], ids=['ino', 'dev'])
def test_a_source_that_changes_identity_after_planning_is_refused(rt, monkeypatch, field):
    target = os.path.join(rt.src, 'Lib', 'os.py')
    before = os.lstat(target)
    _lie_after_planning(monkeypatch, target, **{field: getattr(before, field) + 1})
    with pytest.raises(staging.StageError, match='changed after it was planned'):
        _stage(rt)
    assert _published() == []                             # the swap is never published


# 3. staging.py:66-69: the digest every manifest and every pin is compared against
#    must cover the whole file, not just its first 1 MiB.

def test_sha_hashes_every_chunk_of_a_file_beyond_the_first(tmp_path):
    chunk = 1 << 20
    head = bytes(range(256)) * (chunk // 256)             # exactly one read chunk
    a = tmp_path / 'whole-one.bin'
    a.write_bytes(head + b'\x01the tail that matters')
    b = tmp_path / 'whole-two.bin'
    b.write_bytes(head + b'\x02a different tail')         # identical inside chunk one
    ha, hb = staging._sha(str(a)), staging._sha(str(b))
    assert ha == hashlib.sha256(head + b'\x01the tail that matters').hexdigest()
    assert hb == hashlib.sha256(head + b'\x02a different tail').hexdigest()
    assert ha != hb                                       # past-chunk bytes decide it


# 4. staging.py:27/121-123: every optional member of FILES is copied when present;
#    `vcruntime140_1.dll` appears in no other fixture, so nothing else would
#    notice it quietly leaving the copied closure.

def test_the_second_crt_dll_is_copied_when_present(tmp_path, archeus_home):
    extra = dict(SOURCE, **{'vcruntime140_1.dll': b'crt one'})
    src = tmp_path / 'py2'
    for rel, data in extra.items():
        p = src / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    hook = tmp_path / 'hooks2' / 'hook.py'
    hook.parent.mkdir()
    hook.write_bytes(b'# the hook')
    archeus_home.mkdir()
    out = staging.stage(str(src), str(hook), version=V)
    got = _files(out)
    assert got['vcruntime140_1.dll'] == b'crt one'        # copied, not skipped
    assert staging.verify(out) == out                     # and the manifest names it
