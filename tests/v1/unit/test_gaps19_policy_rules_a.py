"""T-1614: the edges of `glob` and `inside` in archeus/core/policy/rules.py that
the pins and gap files do not reach: the end anchor of a glob, a `..` that is
only a part of a segment, a `./` prefix on the boundary pattern (fails closed),
an exact pattern against a trailing-slash path, and a wildcard path against a
globstar boundary. Pure functions; no seams.
"""

from archeus.core.policy import rules as R


def test_a_glob_does_not_match_a_value_with_a_trailing_newline():
    assert R.glob('a.py', 'a.py') is True
    assert R.glob('a.py', 'a.py\n') is False
    assert R.glob('src/**', 'src/a.py\n') is False


def test_relative_rejects_parent_segments_only():
    assert R._relative('a/..b') is True
    assert R._relative('a/../b') is False
    assert R._relative('..') is False
    assert R.inside('a/..b', '@workspace/**') is True
    assert R.inside('a/../b', '@workspace/**') is False


def test_dot_slash_pattern_fails_closed():
    assert R.inside('src/x.py', './src/**') is False
    assert R.inside('./src/x.py', 'src/**') is True


def test_exact_pattern_needs_an_equal_path():
    assert R.inside('src/a.py', 'src/a.py') is True
    assert R.inside('src/a.py/', 'src/a.py') is False
    assert R.inside('src/a.py', 'src/a.py/') is False


def test_wildcard_path_is_contained_only_under_its_literal_prefix():
    assert R.inside('src/*', 'src/**') is True
    assert R.inside('src/*.py', 'src/**') is True
    assert R.inside('*', 'src/**') is False
    assert R.inside('srcx/*', 'src/**') is False
