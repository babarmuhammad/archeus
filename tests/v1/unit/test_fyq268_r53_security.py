import ctypes
import itertools
import os
import types

from archeus.core import redact as RD
from archeus.core.execution import canonical as C
from archeus.core.policy import rules as R


def test_glob_of_a_rooted_pattern_never_reaches_the_filesystem(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(C.glob, 'iglob', lambda *a, **k: seen.append(a) or iter(()))
    actions, unclassified = C.canonicalise('Glob', {'path': '.', 'pattern': '/etc/*.conf'},
                                           {'workdir': str(tmp_path)})
    assert unclassified
    assert seen == []


def test_glob_walk_stops_after_the_match_cap(monkeypatch, tmp_path):
    calls = itertools.count()

    def endless(*a, **k):
        for i in itertools.count():
            next(calls)
            yield os.path.join(os.sep, 'elsewhere', 'f%d' % i)
    monkeypatch.setattr(C.glob, 'iglob', endless)
    actions, unclassified = C.canonicalise('Glob', {'path': '.', 'pattern': '**/*'},
                                           {'workdir': str(tmp_path)})
    assert not unclassified
    assert next(calls) <= C._GLOB_CAP + 1
    assert len(actions[0].paths) <= C._GLOB_CAP + 2


def test_short_name_expands_against_the_workdir_not_the_cwd(monkeypatch, tmp_path):
    workdir = tmp_path / 'ws'
    workdir.mkdir()
    (workdir / '.env').write_text('X=1', encoding='utf-8')
    elsewhere = tmp_path / 'cwd'
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    monkeypatch.setattr(os, 'name', 'nt')
    seen = []

    def long_name(path, buf, size):
        seen.append(path)
        buf.value = str(workdir / '.env')
        return 1
    monkeypatch.setattr(ctypes, 'create_unicode_buffer',
                        lambda n: types.SimpleNamespace(value=''), raising=False)
    monkeypatch.setattr(ctypes, 'windll', types.SimpleNamespace(
        kernel32=types.SimpleNamespace(GetLongPathNameW=long_name)), raising=False)
    found = R._long_name('.env', str(workdir))
    assert seen == [os.path.join(str(workdir), '.env')]
    assert found == R._norm(str(workdir / '.env'))


def test_fullwidth_and_en_dash_scoped_password_is_redacted():
    out = RD.redact('docker login –p S3cr3tPass')
    assert 'S3cr3tPass' not in out
    out = RD.redact('mysql　-h　10.0.0.1　-pS3cr3tPass')
    assert 'S3cr3tPass' not in out
