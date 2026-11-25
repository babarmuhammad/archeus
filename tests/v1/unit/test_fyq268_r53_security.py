import itertools
import os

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


def test_glob_over_the_match_cap_is_unclassified_not_truncated(monkeypatch, tmp_path):
    calls = itertools.count()

    def endless(*a, **k):
        for i in itertools.count():
            next(calls)
            yield os.path.join(os.sep, 'elsewhere', 'f%d' % i)
    monkeypatch.setattr(C.glob, 'iglob', endless)
    _actions, unclassified = C.canonicalise('Glob', {'path': '.', 'pattern': '**/*'},
                                            {'workdir': str(tmp_path)})
    assert unclassified
    assert next(calls) <= C._GLOB_CAP + 2


def test_fullwidth_and_en_dash_scoped_password_is_redacted():
    out = RD.redact('docker login –p S3cr3tPass')
    assert 'S3cr3tPass' not in out
    out = RD.redact('mysql　-h　10.0.0.1　-pS3cr3tPass')
    assert 'S3cr3tPass' not in out
