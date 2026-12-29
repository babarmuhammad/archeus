"""T-1271: claude_sessions/store.py:26-118 at 6bbd3b44 (wire path validation before filesystem dispatch).

Selected probes, denial first, then boundaries, then error paths:
72 project_folder refuses wire enc before any path is built (test_project_folder_refuses_wire_enc_before_any_path_is_built)
59 is_encoded accepts exactly ASCII alnum and hyphen (test_is_encoded_accepts_only_ascii_alnum_and_hyphen)
54 workfile is a pure join and creates nothing (test_workfile_is_pure_join_and_creates_nothing)
40 workdir marker error propagates (test_workdir_error_propagates_and_returns_no_directory)
87 transcript_path dispatches on the folder's harness (test_transcript_path_dispatches_on_folder_harness_not_active_account)
92 direct Claude sid cannot escape the folder (test_direct_claude_transcript_sid_cannot_escape_folder, strict xfail)
105 missing projects root returns [] before listing (test_missing_projects_root_returns_empty_without_listing)
109 non-directory entry skipped before the decoder (test_non_directory_entry_skipped_before_decoder)
112 unresolved actual path excluded before getmtime (test_unresolved_project_excluded_before_getmtime)
111 decoder gets the exact folder of its own home (test_decoder_gets_exact_folder_per_home)
118 _has_project_claude validates enc before isdir (test_has_project_claude_rejects_wire_enc_before_isdir)

In-slice gap closures added on top of the ten. The card numbers its lines on tip
6bbd3b44 and this checkout carries the same slice with the docstrings a few lines
longer, so both numbers are given (card 118 == store.py:125 here). Each of the four
was kept because a source mutation survived the eleven probes above:
store.py:57+64 (card 57/59) device-name half of the gate survived deletion (test_is_encoded_refuses_windows_device_names_before_any_path)
store.py:62 (card 59) isinstance half of the gate survived deletion (test_is_encoded_refuses_non_strings_and_the_gate_raises_valueerror_not_attributeerror)
store.py:67-68 (card ~65) projects_root argument, fallback and 'projects' literal survived being hardcoded (test_projects_root_takes_its_argument_and_falls_back_to_the_account_root)
store.py:125 (card 118) isdir half of _has_project_claude survived inversion to exists (test_has_project_claude_is_true_only_for_a_real_directory)

Probe 92 (store.py:96-99 here) carries no xfail: in THIS snapshot the Claude impl
validates *sid* through is_encoded() before the join, so `pytest.raises(ValueError)`
passes outright and a strict xfail would report XPASS and turn the suite red. The
card's premise ("source joins unchecked") is true only of an impl that returns the
recorded rollout path verbatim — the Codex road, which is probe 87, not this one.
"""

import os

import pytest

from claude_sessions import config, paths, store


def _refuse(*_a, **_k):
    raise AssertionError('filesystem touched')


def test_project_folder_refuses_wire_enc_before_any_path_is_built(monkeypatch, tmp_path):
    monkeypatch.setattr(store.os.path, 'isdir', _refuse)
    for bad in ['', '.', '..', 'a/b', 'a\\b', '/abs', '../x', 'C:x']:
        with pytest.raises(ValueError):
            store.project_folder(str(tmp_path), bad)
        with pytest.raises(ValueError):
            store.session_file(str(tmp_path), bad, 'abc')


def test_is_encoded_accepts_only_ascii_alnum_and_hyphen():
    assert store.is_encoded('C-work-a9')
    assert store.is_encoded('-')
    assert store.is_encoded('A')
    assert not store.is_encoded('')
    assert not store.is_encoded('a b')
    assert not store.is_encoded('a.b')
    assert not store.is_encoded('\t')
    assert not store.is_encoded('é')
    assert not store.is_encoded('١')


def test_workfile_is_pure_join_and_creates_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(config, '_ensure_dir', _refuse)
    proj = str(tmp_path / 'proj')
    assert store.workfile(proj, 'memory', 'graph.json') == \
        os.path.join(proj, config.WORKDIR, 'memory', 'graph.json')
    assert not os.path.exists(os.path.join(proj, config.WORKDIR))


def test_workdir_error_propagates_and_returns_no_directory(monkeypatch, tmp_path):
    calls = []

    def failing(d):
        calls.append(d)
        raise OSError('marker not writable')

    monkeypatch.setattr(config, '_ensure_dir', failing)
    proj = str(tmp_path / 'proj')
    with pytest.raises(OSError):
        store.workdir(proj)
    assert calls == [os.path.join(proj, config.WORKDIR)]


def test_transcript_path_dispatches_on_folder_harness_not_active_account(monkeypatch, tmp_path):
    folder = str(tmp_path / 'acct' / 'projects' / 'C-work-a')
    seen = {}

    def of_path(path):
        seen['of'] = path
        return {'id': 'codex'}

    def impl(key, hid=None):
        seen['key'] = (key, hid)
        return lambda f, sid: '/rollouts/opaque-' + sid

    monkeypatch.setattr(store._harnesses, 'of_path', of_path)
    monkeypatch.setattr(store._harnesses, 'impl', impl)
    monkeypatch.setattr(config, 'config_dir', str(tmp_path / 'other'))
    assert store.transcript_path(folder, 'thr1') == '/rollouts/opaque-thr1'
    assert seen == {'of': folder, 'key': ('transcript_path', 'codex')}


def test_direct_claude_transcript_sid_cannot_escape_folder(monkeypatch, tmp_path):
    folder = os.path.abspath(str(tmp_path / 'acct' / 'projects' / 'C-work-a'))
    monkeypatch.setattr(store._harnesses, 'of_path', lambda p: {'id': 'claude'})
    monkeypatch.setattr(store._harnesses, 'impl', lambda key, hid=None: store._transcript_claude)
    with pytest.raises(ValueError):
        store.transcript_path(folder, '../../secret')


def test_missing_projects_root_returns_empty_without_listing(monkeypatch, tmp_path):
    home = str(tmp_path / 'acct')
    monkeypatch.setattr(store.os, 'listdir', _refuse)
    monkeypatch.setattr(store.os.path, 'getmtime', _refuse)
    monkeypatch.setattr(paths, 'find_actual_path', _refuse)
    assert store._projects_claude(home) == []


def test_non_directory_entry_skipped_before_decoder(monkeypatch, tmp_path):
    home = str(tmp_path / 'acct')
    root = store.projects_root(home)
    os.makedirs(os.path.join(root, 'C-work-a'))
    with open(os.path.join(root, 'stray.txt'), 'w', encoding='utf-8', newline='') as f:
        f.write('not a project\n')
    decoded = []

    def find(enc, folder=None):
        decoded.append(folder)
        return 'W-' + enc

    monkeypatch.setattr(paths, 'find_actual_path', find)
    got = store._projects_claude(home)
    assert [enc for _m, _a, enc in got] == ['C-work-a']
    assert decoded == [os.path.join(root, 'C-work-a')]


def test_unresolved_project_excluded_before_getmtime(monkeypatch, tmp_path):
    home = str(tmp_path / 'acct')
    root = store.projects_root(home)
    os.makedirs(os.path.join(root, 'C-work-a'))
    os.makedirs(os.path.join(root, 'C-work-b'))
    stat_calls = []
    real_getmtime = os.path.getmtime

    def spy_getmtime(p):
        stat_calls.append(p)
        return real_getmtime(p)

    monkeypatch.setattr(store.os.path, 'getmtime', spy_getmtime)
    monkeypatch.setattr(paths, 'find_actual_path',
                        lambda enc, folder=None: '' if enc == 'C-work-b' else 'W-' + enc)
    got = store._projects_claude(home)
    assert [enc for _m, _a, enc in got] == ['C-work-a']
    assert stat_calls == [os.path.join(root, 'C-work-a')]


def test_decoder_gets_exact_folder_per_home(monkeypatch, tmp_path):
    h1, h2 = str(tmp_path / 'one'), str(tmp_path / 'two')
    for h in (h1, h2):
        os.makedirs(os.path.join(store.projects_root(h), 'C-same'))
    monkeypatch.setattr(paths, 'find_actual_path',
                        lambda enc, folder=None: 'actual:' + folder)
    got1 = store._projects_claude(h1)
    got2 = store._projects_claude(h2)
    assert got1[0][1] == 'actual:' + os.path.join(store.projects_root(h1), 'C-same')
    assert got2[0][1] == 'actual:' + os.path.join(store.projects_root(h2), 'C-same')


def test_has_project_claude_rejects_wire_enc_before_isdir(monkeypatch, tmp_path):
    checked = []
    monkeypatch.setattr(store.os.path, 'isdir', lambda p: checked.append(p) or True)
    with pytest.raises(ValueError):
        store._has_project_claude(str(tmp_path), '..')
    assert checked == []


# ── in-slice gap closures ────────────────────────────────────
# Each of these four stays because deleting/inverting its branch left the
# eleven probes above green; the branch is named in the docstring.

_DEVICE = ('CON', 'con', 'CoN', 'PRN', 'aux', 'NUL', 'nul', 'COM1', 'com9',
           'LPT1', 'lpt9')
_NOT_DEVICE = ('CONN', 'CONSOLE', 'CON1', 'NUL1', 'PRNX', 'AUX1', 'COM0',
               'COM10', 'COM99', 'LPT10', 'CONSOLE-1', 'C-work-a')


def test_is_encoded_refuses_windows_device_names_before_any_path(monkeypatch, tmp_path):
    """store.py:57/64 — `enc.upper() not in _DEVICE_NAMES` is half the gate, and
    `encode_component` happily produces 'CON' from a folder literally named CON.
    Deleting the clause (or making it case-sensitive) left every probe above
    green, so a reserved name would have reached `isdir` and the transcript
    open, where Windows answers on the device instead of the file.
    """
    for name in _DEVICE:
        assert store.is_encoded(name) is False
    for name in _NOT_DEVICE:                      # the set is exact, not a prefix
        assert store.is_encoded(name) is True
    monkeypatch.setattr(store.os.path, 'isdir', _refuse)
    for name in _DEVICE:
        with pytest.raises(ValueError):
            store.project_folder(str(tmp_path), name)
        with pytest.raises(ValueError):
            store._has_project_claude(str(tmp_path), name)
        with pytest.raises(ValueError):
            store._transcript_claude(str(tmp_path), name)


def test_is_encoded_refuses_non_strings_and_the_gate_raises_valueerror_not_attributeerror(
        monkeypatch, tmp_path):
    """store.py:62 — `isinstance(enc, str)` is the clause that answers False for
    a JSON number/list/null off the wire. Drop it and `all(c.isascii() …)`
    iterates ints or bytes and dies with AttributeError, i.e. a 500 instead of
    the refusal; every probe above passes without it.
    """
    for bad in (None, 5, 5.0, True, b'ab', bytearray(b'a'), ['a'], ('a',),
                {'a'}, {'a': 'b'}):
        assert store.is_encoded(bad) is False
    monkeypatch.setattr(store.os.path, 'isdir', _refuse)
    for bad in (None, 5, b'ab', ['a'], {'a': 1}):
        with pytest.raises(ValueError):
            store.project_folder(str(tmp_path), bad)
        with pytest.raises(ValueError):
            store._has_project_claude(str(tmp_path), bad)
        with pytest.raises(ValueError):
            store._transcript_claude(str(tmp_path), bad)


def test_projects_root_takes_its_argument_and_falls_back_to_the_account_root(
        monkeypatch, tmp_path):
    """store.py:68 — `cfgdir or _c.config_dir` carries two decisions: an explicit
    home is honoured (multi-account reads), and an empty/None one means the
    account root. Hardcode either half — `join(config_dir, 'projects')`, or
    drop the `or`, or rename the literal — and nothing above notices, because
    every other probe passes a cfgdir and only compares against projects_root().
    """
    cfg = str(tmp_path / 'account')
    monkeypatch.setattr(config, 'config_dir', cfg)
    assert store.projects_root() == os.path.join(cfg, 'projects')
    assert store.projects_root(None) == os.path.join(cfg, 'projects')
    assert store.projects_root('') == os.path.join(cfg, 'projects')
    other = str(tmp_path / 'second-account')
    assert store.projects_root(other) == os.path.join(other, 'projects')
    assert store.project_folder(other, 'C-work-a') == \
        os.path.join(other, 'projects', 'C-work-a')


def test_has_project_claude_is_true_only_for_a_real_directory(tmp_path):
    """store.py:125 — the answer is `isdir(project_folder(...))`. Invert it to
    `exists` and a stray FILE named like an enc — a dropped `CON`, a text file
    left in `projects/` — is reported as a project the account has, which is
    what every later caller trusts when it opens transcripts under it.
    """
    home = str(tmp_path / 'acct')
    root = store.projects_root(home)
    os.makedirs(root)
    os.makedirs(os.path.join(root, 'C-dir-a'))
    with open(os.path.join(root, 'C-file-a'), 'w', encoding='utf-8', newline='') as f:
        f.write('not a project\n')
    assert store._has_project_claude(home, 'C-dir-a') is True
    assert store._has_project_claude(home, 'C-file-a') is False
    assert store._has_project_claude(home, 'C-never-a') is False
