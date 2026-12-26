"""T-3188 — `claude_sessions/config.py:835-882` (the card's slice; in this
snapshot `write_atomic` sits at :883-951, re-located by reading the source):
`write_atomic` creates its temp at a fixed `0o666` even when the file it is
replacing is `0o600`, so every "secret" rewrite opens a window in which the
secret sits world-readable under a `.tmp` name.

The card's contract: the temp is created no wider than the file it is about to
replace, decided BEFORE `os.open`, while the mode the caller asked for still
wins outright. A target that cannot be stat'ed and a brand-new path keep
today's `0o666`.

Probes 1-2 are the red ones: today the temp is created at `0o666 & ~umask`
(`0o644` under the usual umask 022, group/world readable). Probes 3-6 pin the
behaviour that must not move. The created mode is read with `os.fstat` on the
recorded descriptor — what actually landed on disk, which is what a second
local user would see — not the `mode` argument alone.

Every file lives under `tmp_path`; nothing is chmod'ed outside it. The umask
is pinned to 022 so the on-disk bits are deterministic. No subprocess, no
sleeps, no network.
"""

import os

import pytest

from claude_sessions import config as _c

POSIX = os.name == 'posix'


def _recording_open(monkeypatch, opened, created=None):
    """Wrap os.open: record (name, flags, mode, fd) for every O_EXCL create and
    keep the real behaviour.

    Copied from tests/test_gaps7_claude_sessions_config_b.py:59-76 (copied,
    never imported). Extended only by the `created` map this card asks for:
    {fd: os.fstat(fd).st_mode & 0o777}, captured while the descriptor is
    still open, which is the mode that actually landed on disk."""
    real_open = os.open

    def wrapper(path, flags, mode=0o777, *a, **k):
        fd = real_open(path, flags, mode, *a, **k)
        if flags & os.O_EXCL:
            opened.append({'name': path, 'mode': mode, 'fd': fd})
            if created is not None:
                created[fd] = os.fstat(fd).st_mode & 0o777
        return fd

    monkeypatch.setattr(os, 'open', wrapper)


@pytest.fixture
def umask_022():
    """The card reasons under the usual umask 022; pin it so the on-disk
    bits the probes compare against are deterministic either way."""
    old = os.umask(0o022)
    try:
        yield 0o022
    finally:
        os.umask(old)


def _make_secret(tmp_path, name, content=b'{"tokens": "x"}'):
    """Create the target 0o600 the way the token store does, and prove it."""
    p = tmp_path / name
    fd = os.open(str(p), os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        os.write(fd, content)
    finally:
        os.close(fd)
    assert os.stat(p).st_mode & 0o777 == 0o600
    return p


def _temps(d):
    return sorted(f.name for f in d.iterdir() if f.name.endswith('.tmp'))


@pytest.mark.skipif(not POSIX, reason="POSIX mode bits; Windows ignores the 0600 request")
def test_a_rewrite_of_a_0600_file_never_creates_a_world_readable_temp(tmp_path, monkeypatch, umask_022):
    p = _make_secret(tmp_path, 'tokens.json')
    opened, created = [], {}
    _recording_open(monkeypatch, opened, created)
    assert _c.write_atomic(str(p), 'y') is True
    assert len(opened) == 1
    got = created[opened[0]['fd']]
    assert got & ~0o600 == 0, 'temp created world-readable at %s' % oct(got)


@pytest.mark.skipif(not POSIX, reason="POSIX mode bits; Windows ignores the 0600 request")
@pytest.mark.parametrize('target_mode', [0o600, 0o640, 0o604, 0o400])
def test_the_temp_mode_never_exceeds_the_target_for_any_target_mode(
        tmp_path, monkeypatch, umask_022, target_mode):
    p = _make_secret(tmp_path, 'secret.json')
    os.chmod(str(p), target_mode)      # inside tmp_path: pins the exact target mode
    assert os.stat(p).st_mode & 0o777 == target_mode
    opened, created = [], {}
    _recording_open(monkeypatch, opened, created)
    assert _c.write_atomic(str(p), 'y') is True
    assert len(opened) == 1
    got = created[opened[0]['fd']]
    assert got & ~target_mode == 0, 'temp created at %s over a %s target' % (
        oct(got), oct(target_mode))
    assert opened[0]['mode'] == target_mode


@pytest.mark.skipif(not POSIX, reason="POSIX mode bits; Windows ignores the 0600 request")
def test_the_content_is_still_correct_and_the_final_mode_is_preserved(tmp_path, monkeypatch, umask_022):
    p = _make_secret(tmp_path, 'tokens.json')
    opened, created = [], {}
    _recording_open(monkeypatch, opened, created)
    assert _c.write_atomic(str(p), 'y') is True
    assert p.read_text(encoding='utf-8') == 'y'
    assert os.stat(p).st_mode & 0o777 == 0o600
    assert _temps(tmp_path) == []


@pytest.mark.skipif(not POSIX, reason="POSIX mode bits; Windows ignores the 0640 request")
def test_an_explicit_mode_still_wins_over_the_target_mode(tmp_path, monkeypatch, umask_022):
    p = _make_secret(tmp_path, 'secret.json')
    opened, created = [], {}
    _recording_open(monkeypatch, opened, created)
    assert _c.write_atomic(str(p), 'y', mode=0o640) is True
    assert opened[0]['mode'] == 0o640
    assert os.stat(p).st_mode & 0o777 == 0o640


def test_a_brand_new_file_keeps_the_open_mode_at_0666(tmp_path, monkeypatch, umask_022):
    p = tmp_path / 'plain.txt'
    assert not p.exists()
    opened, created = [], {}
    _recording_open(monkeypatch, opened, created)
    assert _c.write_atomic(str(p), 'x') is True
    assert opened[0]['mode'] == 0o666


@pytest.mark.skipif(not POSIX, reason="needs 0600 on the target; Windows keeps 0666")
def test_an_unstatable_target_falls_back_to_0666_and_still_writes(tmp_path, monkeypatch, umask_022):
    p = _make_secret(tmp_path, 'tokens.json')
    real_stat = os.stat

    def fake_stat(path, *a, **k):
        if str(path) == str(p):
            raise OSError('simulated stat failure on the target')
        return real_stat(path, *a, **k)

    monkeypatch.setattr(os, 'stat', fake_stat)
    opened, created = [], {}
    _recording_open(monkeypatch, opened, created)
    assert _c.write_atomic(str(p), 'y') is True
    assert len(opened) == 1
    assert opened[0]['mode'] == 0o666
    assert p.read_text(encoding='utf-8') == 'y'
    assert _temps(tmp_path) == []
