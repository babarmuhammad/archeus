"""PROPOSED-455-5 — `_project_git`'s shared decode is the single point where every
guarded Git call's bytes become text (`archeus/node/local.py:2120`), and its own
docstring promises the text "as written". `errors='replace'` is not as written: an
undecodable byte becomes U+FFFD, so two different filenames become one text while
the module encodes its stdin (`:2086`) and `end_state`'s digest parts (`:1292`)
with `'surrogateescape'` — the inverse of the decode that is wanted. The fix is
`replace`→`surrogateescape` on that one line; the three internal decodes
(`:2092`, `:2103`, `:2115`) keep their reviewed judgement and stay out of scope.

Rows (each a fact about `local._project_git(root, ['status', '--porcelain'])`,
answered entirely in-process):

1  the bytes Git wrote survive the decode — the defect probe, RED on 'replace'
2  two different undecodable names are two texts — the collapse `end_state`'s
   digest pays for, RED on 'replace'
3  the text this module encodes with surrogateescape is the text it wants back —
   the symmetry control, green before and after
4  plain output is still the plain text it was — a valid-UTF-8 answer must not
   move by one character
5  the attributes refusal still happens — the rig really reaches the source's
   judgement at `:2104-2107`
6  no executable means no call and no text — `:2067-2069`

Style copied (never imported) from `test_gaps_node_local_b.py`: the `GIT`/`VERSION`
constants, the `home` fixture, and a `no_real_os_call`-style autouse guard that
answers `proc.which`, booms at `proc.run_capped` and seeds `local._VERSION` so the
version child is never asked for. The single seam this card sits below is
`subprocess.run`, answered with real `CompletedProcess` objects whose stdout/stderr
are bytes. Nothing here starts a process, a Git or a thread; fixtures are bytes
with explicit newlines, paths come from `tmp_path`, and nothing asserts on an
operating system's wording.
"""

import contextlib
import os
import subprocess
from types import SimpleNamespace

import pytest

from archeus.node import local

#: the executable every pin record names: resolved, never started
GIT = r'C:\fake\git\cmd\git.exe' if os.name == 'nt' else os.path.join(os.sep, 'fake', 'git', 'cmd', 'git')
#: the version string a pin record holds where Git is never started
VERSION = 'git version 2.50.0'

#: the command every row asks for; the dispatch below answers the source's two
#: internal reads (`--git-path`, `--get-regexp`) and holds this one for PAYLOAD
REAL_ARGS = ['status', '--porcelain']


# ── the seams, answered in-process ───────────────────────────────────────────

@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """Core's own state, inside the run's temp area: nothing this file touches may
    land in the real `~/.archeus` of the machine reviewing it."""
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    return tmp_path / 'archeus-home'


@pytest.fixture(autouse=True)
def no_real_os_call(monkeypatch):
    """This module's own guard: nothing in it may reach Git or the capped runner.
    `which` resolves the fake executable, `run_capped` booms (no row passes
    *max_bytes*, so nothing should reach it), and the version pin is seeded so the
    version child at `:2092` is never asked for."""
    def boom(*a, **k):
        raise AssertionError('a real OS call was reached: %r %r' % (a[:1], sorted(k)))
    monkeypatch.setattr(local.proc, 'which', lambda name, avoid=None: GIT)
    monkeypatch.setattr(local.proc, 'run_capped', boom)
    local._VERSION.clear()
    local._VERSION[GIT] = VERSION                 # the pin's version: never asked for
    # the Windows configuration freeze opens real files; the rows answer Git in-process, so
    # use the same pass-through conftest gives off Windows
    @contextlib.contextmanager
    def passthrough(root, argv, env, run, empty):
        yield argv
    monkeypatch.setattr(local, '_frozen_config', passthrough)
    yield
    local._VERSION.clear()


class Recorder:
    """`subprocess.run` recorded and answered, nothing started.

    Every call is kept as `(argv, kw['input'])`. The dispatch mirrors what the
    source asks before the real command: the `info/attributes` locator answers
    with a path that does not exist under *root* (so the attributes file is read
    as absent unless a row writes it), the driver enumeration exits 1 (so `pins`
    stays empty and no driver is emptied), and anything else — the real command —
    answers `payload`, the bytes this row claims Git wrote."""

    def __init__(self, monkeypatch):
        self.payload = b''
        self.calls = []
        monkeypatch.setattr(subprocess, 'run', self)

    def __call__(self, argv, **kw):
        self.calls.append((list(argv), kw.get('input')))
        if '--git-path' in argv:
            return subprocess.CompletedProcess(argv, 0, b'.git/info/attributes\n', b'')
        if '--get-regexp' in argv:
            return subprocess.CompletedProcess(argv, 1, b'', b'')
        return subprocess.CompletedProcess(argv, 0, self.payload, b'')

    def real_inputs(self):
        """the `input` recorded for the calls that carry the real command."""
        return [i for argv, i in self.calls if 'status' in argv and '--porcelain' in argv]


@pytest.fixture
def rig(monkeypatch, tmp_path):
    """`call(payload, stdin=…)` runs `local._project_git(root, REAL_ARGS)` against
    the recorder; *root* stays a plain empty directory under `tmp_path`."""
    root = tmp_path / 'root'
    rec = Recorder(monkeypatch)

    def call(payload, stdin=None):
        rec.payload = payload
        return local._project_git(str(root), REAL_ARGS, stdin=stdin)
    return SimpleNamespace(root=root, rec=rec, call=call)


# ── the defect: the decode is not the encode's inverse ───────────────────────

# OWNER (T-3338): fixing the decode to surrogateescape breaks three existing pins that assert
# 'replace' (test_gaps5_node_local.py, test_gaps5_node_local_pins.py, test_gaps7_node_local_b.py).
# Strict xfail keeps the defect visible until the owner re-specs those pins.
OWNER_XFAIL = pytest.mark.xfail(strict=True, reason='OWNER T-3338: errors=replace is pinned by three tests')


@OWNER_XFAIL
def test_the_bytes_git_wrote_survive_the_decode(rig):
    # é written as Latin-1, and two bytes that are not valid UTF-8 at all:
    # "decoded as written" means they come back as exactly the bytes that arrived.
    payload = b'fil\xe9.txt\nraw\xff\xfe tail\n'
    r = rig.call(payload)
    assert r.returncode == 0
    assert r.stdout.encode('utf-8', 'surrogateescape') == payload


@OWNER_XFAIL
def test_two_different_undecodable_names_are_two_texts(rig):
    # b'name\xff.txt' and b'name\xef\xbf\xbd.txt' are two different files on disk —
    # the second is the UTF-8 encoding of U+FFFD itself — and `end_state` hashes
    # the text this decode produces. A rewrite to U+FFFD collapses them to one
    # state, and the progress guard stops seeing one of them.
    text_a = rig.call(b'name\xff.txt\n').stdout
    text_b = rig.call(b'name\xef\xbf\xbd.txt\n').stdout
    assert text_a != text_b


def test_the_text_this_module_encodes_with_surrogateescape_is_the_text_it_wants_back(rig):
    # the symmetry control, green before and after: :2086 already encodes stdin
    # with 'surrogateescape', so it already demands a surrogateescape-shaped
    # text — this is why the fix is the decode, never "encode with replace
    # instead".
    text = b'\xff\xfe\n'.decode('utf-8', 'surrogateescape')
    r = rig.call(b'ok\n', stdin=text)
    assert r.returncode == 0
    assert rig.rec.real_inputs() and all(i == b'\xff\xfe\n' for i in rig.rec.real_inputs())


# ── the controls: nothing else about the answer may move ──────────────────────

def test_plain_output_is_still_the_plain_text_it_was(rig):
    # a valid-UTF-8 answer must not move by one character
    r = rig.call(b'ready\nnothing to commit\n')
    assert r.returncode == 0
    assert r.stdout == 'ready\nnothing to commit\n'
    assert r.stderr == ''


def test_the_attributes_refusal_still_happens(rig):
    # the rig really reaches the source's judgement at :2104-2107: a repository
    # whose info/attributes sets attributes is refused, before the command runs
    attrs = rig.root / '.git' / 'info' / 'attributes'
    attrs.parent.mkdir(parents=True)
    attrs.write_bytes(b'* filter=tar\n')
    assert rig.call(b'ready\n') is None
    assert not rig.rec.real_inputs()


def test_no_executable_means_no_call_and_no_text(rig, monkeypatch):
    # :2067-2069: no executable, no child, None — and nothing recorded
    monkeypatch.setattr(local.proc, 'which', lambda name, avoid=None: None)
    assert rig.call(b'ready\n') is None
    assert rig.rec.calls == []
