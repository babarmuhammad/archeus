r"""T-3211 · memory._rel() rewrites backslashes unconditionally, collapsing two
distinct POSIX files into one provenance key (QWEN-REVIEW-T-9283 finding 7).

`_rel` is the ONLY key the provenance map, the signature map and the hash map
are indexed by (`prov.get(rel)`, `cur_sigs[rel]`, `done_hashes[rel]` at
memory.py:1122-1126 and memory.py:1190). Its last step was an unconditional
`.replace('\\', '/')`, which is right on Windows (where a backslash is the
separator relpath just produced) and wrong on POSIX (where a backslash is an
ordinary filename character): there `a\b.md` and `a/b.md` are two files on disk
and became ONE key, so a hashed-content lookup can match the wrong file.

The fix translates only the host's own separator, `.replace(os.sep, '/')`, so
Windows keeps publishing forward-slash keys byte-for-byte as before and POSIX
keeps literal filenames as keys.

The red runs on this Linux container, where a literal backslash is a legal
filename character; the Windows arm is covered by substituting the `os` name
`memory` looks up — no global state mutated, no subprocess, every write under
tmp_path, no real home directory touched.
"""

import ntpath
import os
import posixpath
import types

import pytest

from claude_sessions import memory

BS = chr(92)          # a literal backslash, spelled so nothing depends on escaping


def _touch(path):
    """Create `path` (parents included) and return it, so the assertions are
    about files that are really on disk, not about bare strings."""
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('body of ' + os.path.basename(path))
    return path


def _fake_os(monkeypatch, sep=None, relpath=None):
    """Swap the `os` name that `memory` looks up for a stand-in host: `sep` is
    the host separator and `relpath` is what `os.path.relpath` hands back
    (None = raise, the cross-drive case). The matching pure-path module is
    wired in so basename behaves like that host's, not this one's. Nothing
    global is mutated and monkeypatch restores the real module at teardown."""
    real = memory.os
    pathmod = {'\\': ntpath, '/': posixpath}.get(sep, os.path)
    boom = relpath is None

    def _relpath(f, start=os.curdir):
        if boom:
            raise ValueError("relative paths to different locations")
        return relpath

    monkeypatch.setattr(memory, 'os', types.SimpleNamespace(
        sep=real.sep if sep is None else sep,
        path=types.SimpleNamespace(relpath=_relpath,
                                   basename=pathmod.basename)))
    return memory.os


# ── red today: a POSIX filename that contains a backslash keeps it ──────

@pytest.mark.skipif(os.sep != '/', reason="a literal backslash is not a legal "
                                          "filename character on Windows")
def test_backslash_in_posix_filename_is_not_rewritten(tmp_path):
    """`a\\b.md` is ONE file on POSIX and its key must be `a\\b.md`. Red today:
    the trailing replace rewrites the key to `a/b.md`."""
    root = str(tmp_path)
    backslash_file = _touch(os.path.join(root, 'a' + BS + 'b.md'))
    assert os.path.isfile(backslash_file)
    assert memory._rel(root, backslash_file) == 'a' + BS + 'b.md'


@pytest.mark.skipif(os.sep != '/', reason="a literal backslash is not a legal "
                                          "filename character on Windows")
def test_two_distinct_posix_files_do_not_collapse_to_one_key(tmp_path):
    """`a\\b.md` and `a/b.md` are two files, so they must not share a
    provenance key — `prov.get(rel)`, `cur_sigs[rel]` and `done_hashes[rel]`
    all index on this return value. Red today: both come back as `a/b.md`."""
    root = str(tmp_path)
    file_a = _touch(os.path.join(root, 'a' + BS + 'b.md'))
    file_b = _touch(os.path.join(root, 'a', 'b.md'))
    assert os.path.isfile(file_a) and os.path.isfile(file_b)
    assert os.path.abspath(file_a) != os.path.abspath(file_b)
    assert memory._rel(root, file_a) != memory._rel(root, file_b)


# ── controls: green today and green after the fix ───────────────────────

def test_control_ordinary_posix_path_stays_slash_normalised(tmp_path):
    """The everyday case is untouched: a nested path still comes back with
    forward slashes, which is what every existing snapshot key looks like."""
    root = str(tmp_path)
    nested = _touch(os.path.join(root, 'pkg', 'mod.py'))
    assert memory._rel(root, nested) == 'pkg/mod.py'


def test_control_path_outside_the_root_keeps_its_relpath_form(tmp_path):
    """A sibling of the root that relpath can resolve is unaffected by the
    guard: it carries no character but the host's own separator."""
    root = str(tmp_path / 'root')
    os.makedirs(root, exist_ok=True)
    outside = _touch(str(tmp_path / 'outside.txt'))
    assert memory._rel(root, outside) == '../outside.txt'


def test_control_basename_fallback_is_untouched(tmp_path, monkeypatch):
    """The `except` arm still returns the bare basename. That arm is what a
    Windows cross-drive path lands in (relpath raises ValueError there), so it
    is simulated by making relpath raise, on any host, without real drives."""
    root = str(tmp_path)
    target = _touch(os.path.join(root, 'deep', 'dir', 'file.md'))
    _fake_os(monkeypatch)                          # relpath raises
    assert memory._rel(root, target) == 'file.md'


def test_windows_still_publishes_forward_slash_keys(tmp_path, monkeypatch):
    """On a Windows host the key is byte-for-byte what it was before the fix:
    `pkg\\mod.py` from relpath becomes `pkg/mod.py`, so old snapshots keep
    matching. Green before AND after — this is the behaviour the fix must not
    change."""
    fake = _fake_os(monkeypatch, sep='\\', relpath='pkg' + BS + 'mod.py')
    assert fake.sep == '\\'
    assert memory._rel('C:\\repo', 'C:\\repo\\pkg\\mod.py') == 'pkg/mod.py'


def test_windows_basename_fallback_still_bares_the_name(tmp_path, monkeypatch):
    """Same arm, Windows flavour: a cross-drive path (relpath raises) still
    falls back to the plain basename, split the way Windows splits it."""
    _fake_os(monkeypatch, sep='\\')                # relpath raises ValueError
    assert memory._rel('C:\\repo', 'D:\\deep\\dir\\notes.md') == 'notes.md'
