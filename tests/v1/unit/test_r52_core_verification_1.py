"""R52 probes for archeus/core/verification/evidence.py: the path of a diff header (quoted
and octal-escaped names, the tab Git adds after a name, /dev/null), the clip and
path-cut helpers that bound what a report carries, the command split (Windows
backslash paths, unbalanced quotes, empty commands), and the bound parser of a test
file. Pure functions only: no git, no subprocess, no node. Covered already by
test_verification_weakening.py, which names the diff walk, the weakening findings and
the caps; these are the helpers under them.
"""

from types import SimpleNamespace

import pytest

from archeus.core.verification import evidence


@pytest.mark.parametrize('header,want', [
    ('--- a/tests/test_a.py', 'tests/test_a.py'),
    ('+++ b/tests/test_a.py\t2026-11-17', 'tests/test_a.py'),
    ('--- /dev/null', None),
    ('--- "a/tests/caf\\303\\251.py"', 'tests/caf\u00e9.py'),
    ('--- "a/tests/with space.py"', 'tests/with space.py'),
    ('--- tests/no_prefix.py', None),
])
def test_a_diff_header_names_its_file_unquoted_or_not_at_all(header, want):
    assert evidence._path(header) == want


def test_a_quoted_name_with_a_bad_escape_keeps_its_text_rather_than_raising():
    # codecs.escape_decode warns on an unknown escape and keeps the text: the warning is the
    # documented behaviour here, so it is named rather than left to leak out as a test warning
    with pytest.warns((DeprecationWarning, SyntaxWarning)):
        got = evidence._path('--- "a/tests/bad\\q.py"')
    assert got is not None and got.startswith('tests/bad')


@pytest.mark.parametrize('text,want', [
    ('', ''), ('   ', ''), ('short', 'short'),
    ('x' * 80, 'x' * 80), ('y' * 81, 'y' * 77 + '...'),
])
def test_a_clipped_line_is_at_most_eighty_characters_and_marked(text, want):
    assert evidence._clip(text) == want


def test_a_long_path_is_cut_by_bytes_and_says_how_much_it_dropped():
    path = 'tests/' + 'e' * 500
    got = evidence._render_path(path)
    assert got.endswith('bytes omitted]')
    assert len(got.encode('utf-8')) < len(path.encode('utf-8'))
    assert evidence._render_path('tests/short.py') == 'tests/short.py'


def test_a_windows_command_keeps_its_backslash_path_and_its_quoted_argument(monkeypatch):
    monkeypatch.setattr(evidence, 'os', SimpleNamespace(name='nt'))
    assert evidence._split('C:\\tools\\run.exe "a b" c') == ['C:\\tools\\run.exe', 'a b', 'c']


def test_a_posix_command_splits_on_shell_words():
    assert evidence._split("pytest -k 'one two' tests/") == ['pytest', '-k', 'one two',
                                                             'tests/']


def test_an_unbalanced_or_empty_command_has_no_argv():
    assert evidence.argv_of('"unterminated') is None
    assert evidence.argv_of('   ') is None


def test_a_directory_named_program_is_kept_as_written(tmp_path):
    assert evidence.argv_of('./scripts/check.sh --fast', str(tmp_path)) == ['./scripts/check.sh', '--fast']


@pytest.mark.parametrize('line,want', [
    ('timeout=1_000', {'timeout': 1000.0}),
    ('  threshold: 2.5  tolerance(0.1)', {'threshold': 2.5, 'tolerance': 0.1}),
    ('deadline_ms = 30', {'deadline': 30.0}),
    ('nothing here', {}),
])
def test_a_timeout_or_threshold_on_a_line_is_read_as_its_number(line, want):
    assert evidence._bounds(line) == want
