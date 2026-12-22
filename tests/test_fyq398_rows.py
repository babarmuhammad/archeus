"""Triage r55 rows built on the pv20-fyq398 branch: the tool-call hook denies when a
signal arrives (T-9085 F1) and drops its request part when the write is interrupted,
the inspection reads Cargo.toml and go.mod in any letter case (T-9085 F6), and
the rest of the rows listed in the commit body.

Seams: every path is a tmp_path folder or file; signal handlers are read and called
directly with a fake signal number, never sent to a process.
"""

import ctypes
import os
import signal

import pytest

from archeus.core.world import inspection
from archeus.harnesses import hook
from archeus.node import isolation
from claude_sessions import connections
from claude_sessions import status_hook


SIGNALS = [getattr(signal, n) for n in ('SIGTERM', 'SIGHUP', 'SIGINT') if hasattr(signal, n)]


# T-9085 F1: a signalled hook denies, and an interrupted request write leaves no part

def test_signal_handlers_answer_deny_when_fired():
    before = {s: signal.getsignal(s) for s in SIGNALS}
    fired = []

    def fn():
        for s in SIGNALS:
            try:
                signal.getsignal(s)(s, None)
            except SystemExit as e:
                fired.append(e.code)
        return 0

    try:
        assert hook.guarded(fn) == 0
    finally:
        for s, h in before.items():
            signal.signal(s, h)
    assert fired == [hook.DENY_EXIT] * len(SIGNALS)


def test_signal_during_request_write_removes_part(tmp_path, monkeypatch):
    box = str(tmp_path / 'box')

    def interrupted(*args, **kwargs):
        raise SystemExit(hook.DENY_EXIT)

    monkeypatch.setattr(hook.json, 'dump', interrupted)
    with pytest.raises(SystemExit):
        hook._reserve(box, {'a': 1})
    assert not [n for n in os.listdir(box) if n.endswith('.req.part')]


# T-9085 F6: Cargo.toml and go.mod are read in any letter case, as package.json already is

def test_manifest_names_match_in_any_case(tmp_path):
    (tmp_path / 'cargo.toml').write_bytes(b'[dependencies]\nserde = "1.0"\n')
    (tmp_path / 'GO.MOD').write_bytes(b'module example.com/x\n\nrequire github.com/a/b v1.2.3\n')
    deps = inspection._dependencies(str(tmp_path), [], [])
    assert {(d['name'], d['manifest']) for d in deps} == {
        ('serde', 'Cargo.toml'), ('github.com/a/b', 'go.mod')}


# T-9096 3: a drive-less transcript path is not a real path on Windows either

def test_drive_less_transcript_path_falls_back_to_env(tmp_path, monkeypatch):
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'env'))
    assert status_hook._cfgdir({'transcript_path': '\\x\\projects\\s\\abc.jsonl'}) == str(tmp_path / 'env')


# T-9091 8: a file under a repo is attributed to it whatever the letter case of the path

@pytest.mark.skipif(os.name != 'nt', reason='drive-letter case is a Windows rule')
def test_cluster_of_matches_repo_path_in_other_case(tmp_path):
    repo = os.path.join(str(tmp_path), 'Proj')
    upper = repo.upper()
    assert connections._cluster_of(os.path.join(upper, 'app', 'x.py'), str(tmp_path), [repo]) == 'Proj'


# T-9088 F2: an 8.3 alias of a protected directory is the same directory

@pytest.mark.skipif(os.name != 'nt', reason='8.3 short names are a Windows volume feature')
def test_short_name_alias_of_a_protected_dir_is_within_it():
    long_dir = os.environ.get('ProgramFiles', r'C:\Program Files')
    buf = ctypes.create_unicode_buffer(32768)
    if not ctypes.windll.kernel32.GetShortPathNameW(long_dir, buf, 32768):
        pytest.skip('this volume has no 8.3 name for the directory')
    assert isolation._within(buf.value, long_dir) is True
