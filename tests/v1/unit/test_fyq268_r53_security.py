from archeus.core import redact as RD
from archeus.core.execution import canonical as C
from archeus.core.policy import rules as R


def test_glob_of_a_rooted_pattern_never_reaches_the_filesystem(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(C.os, 'walk', lambda *a, **k: seen.append(a) or iter(()))
    actions, unclassified = C.canonicalise('Glob', {'path': '.', 'pattern': '/etc/*.conf'},
                                           {'workdir': str(tmp_path)})
    assert unclassified
    assert seen == []


def test_glob_over_the_entry_cap_is_unclassified_not_truncated(monkeypatch, tmp_path):
    monkeypatch.setattr(C, '_GLOB_STAR_CAP', 3)
    for i in range(5):
        (tmp_path / ('f%d' % i)).write_text('x', encoding='utf-8')
    _actions, unclassified = C.canonicalise('Glob', {'path': '.', 'pattern': '**/*'},
                                            {'workdir': str(tmp_path)})
    assert unclassified


def test_fullwidth_and_en_dash_scoped_password_is_redacted():
    out = RD.redact('docker login –p S3cr3tPass')
    assert 'S3cr3tPass' not in out
    out = RD.redact('mysql　-h　10.0.0.1　-pS3cr3tPass')
    assert 'S3cr3tPass' not in out
