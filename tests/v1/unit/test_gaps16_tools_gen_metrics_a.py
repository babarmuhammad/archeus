"""T-1533: the number, date and repository facts of tools/gen_metrics.py (lines 75-148).

Each test names the source branch whose removal or inversion it catches. ROOT is
a tmp tree, and git and pytest are faked, so no real git, pytest or user home is
touched and nothing is written under the repository.
"""

import importlib.util
import os
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))


@pytest.fixture
def metrics(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location(
        'gen_metrics_t1533', os.path.join(ROOT, 'tools', 'gen_metrics.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, 'ROOT', str(tmp_path))
    monkeypatch.setattr(mod, '_git', lambda *a: '')

    def no_subprocess(*a, **k):
        raise AssertionError('subprocess.run must be faked in this test')
    monkeypatch.setattr(mod.subprocess, 'run', no_subprocess)
    return mod


def _write(root, rel, text=''):
    path = os.path.join(str(root), rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


@pytest.mark.parametrize('value, shown', [(None, '—'), (0, '0'), (1234, '1,234')])
def test_n_formats_none_zero_and_thousands(metrics, value, shown):
    """Branch gen_metrics.py:77: None is the em-dash, 0 is '0', 1234 gets a separator."""
    assert metrics._n(value) == shown


@pytest.mark.parametrize('stamp, shown', [
    (None, '—'), ('', '—'), ('2026-11-01T10:00:00Z', '2026-11-01')])
def test_day_gives_dash_for_empty_and_the_date_otherwise(metrics, stamp, shown):
    """Branches gen_metrics.py:82-84: an empty stamp is a dash, a timestamp is cut to the day."""
    assert metrics._day(stamp) == shown


@pytest.mark.parametrize('stdout, count', [
    ('1622 tests collected in 2.10s', 1622),
    ('1 test collected in 0.10s', 1),
    ('no tests ran', 0),
], ids=['plural', 'singular', 'no-match'])
def test_collected_tests_parses_the_pytest_summary(metrics, monkeypatch, stdout, count):
    """Regex gen_metrics.py:104-105: `N tests collected` and `1 test collected` give N;
    no match gives 0."""
    monkeypatch.setattr(metrics.subprocess, 'run',
                        lambda *a, **k: types.SimpleNamespace(stdout=stdout))
    assert metrics._collected_tests() == count


def test_collected_tests_returns_zero_when_pytest_cannot_run(metrics, monkeypatch):
    """Except branch gen_metrics.py:102-103: a FileNotFoundError from the fake run
    gives 0, not an exception (the workflow installs nothing but Python)."""
    def missing(*a, **k):
        raise FileNotFoundError('pytest')
    monkeypatch.setattr(metrics.subprocess, 'run', missing)
    assert metrics._collected_tests() == 0


def test_collected_tests_argv_cwd_and_timeout(metrics, monkeypatch):
    """Call gen_metrics.py:99-101: the argv, cwd ROOT and the 600 s timeout."""
    seen = {}

    def record(argv, **kw):
        seen['argv'], seen['kw'] = argv, kw
        return types.SimpleNamespace(stdout='1 test collected')
    monkeypatch.setattr(metrics.subprocess, 'run', record)
    metrics._collected_tests()
    assert seen['argv'] == [sys.executable, '-m', 'pytest', '--collect-only', '-q']
    assert seen['kw']['cwd'] == metrics.ROOT
    assert seen['kw']['timeout'] == 600


def _tree(root):
    _write(root, 'pyproject.toml', 'name = "archeus"\nversion = "1.2.3"\n')
    _write(root, 'conf.py', 'x = 0\n')
    _write(root, os.path.join('claude_sessions', 'a.py'), 'x = 1\ny = 2\n')
    _write(root, os.path.join('tools', 't.py'), 'z = 3\n')
    _write(root, os.path.join('tests', 'test_x.py'),
           'def test_one():\n    pass\n\ndef test_two():\n    pass\n')
    _write(root, os.path.join('tests', 'helper.py'), 'x = 0\n')
    _write(root, os.path.join('tests', '__pycache__', 'test_skip.py'), 'def test_s(): pass\n')
    _write(root, os.path.join('docs', 'a.md'), '# a\n')
    _write(root, os.path.join('docs', 'nested', 'b.md'), '# b\n')
    _write(root, os.path.join('docs', 'test_outside.py'), 'def test_o(): pass\n')


def test_repo_walk_counts_named_roots_only(metrics, monkeypatch, tmp_path):
    """Walk gen_metrics.py:115-126: claude_sessions, tools and tests recurse
    (skipping __pycache__), the top level of ROOT is counted, and docs/ is not walked.
    A non-test .py counts toward py_files and loc but not tests."""
    _tree(tmp_path)
    monkeypatch.setattr(metrics, '_collected_tests', lambda: 0)
    facts = metrics.repo_facts()
    assert facts['py_files'] == 5
    assert facts['loc'] == 2 + 1 + 5 + 1 + 1
    assert facts['tests'] == 2


def test_tests_fall_back_to_definitions_when_pytest_gives_zero(metrics, monkeypatch, tmp_path):
    """Line gen_metrics.py:133: `_collected_tests() or tests`. A 0 from pytest uses the
    `def test_` count; a real collection number wins."""
    _tree(tmp_path)
    monkeypatch.setattr(metrics, '_collected_tests', lambda: 0)
    assert metrics.repo_facts()['tests'] == 2
    monkeypatch.setattr(metrics, '_collected_tests', lambda: 999)
    assert metrics.repo_facts()['tests'] == 999


def test_defs_mode_counts_definitions_and_never_asks_pytest(metrics, monkeypatch, tmp_path):
    """Branch gen_metrics.py:131-135: GEN_METRICS_TESTS=defs (set by metrics.yml) takes the
    `def test_` count even when pytest could collect, so CI has one count source."""
    _tree(tmp_path)
    monkeypatch.setenv('GEN_METRICS_TESTS', 'defs')

    def asked():
        raise AssertionError('pytest must not be asked in defs mode')
    monkeypatch.setattr(metrics, '_collected_tests', asked)
    assert metrics.repo_facts()['tests'] == 2


def test_version_line_is_required(metrics, monkeypatch, tmp_path):
    """Line gen_metrics.py:109: no `version = "..."` line raises AttributeError, by design."""
    _write(tmp_path, 'pyproject.toml', 'name = "archeus"\n')
    monkeypatch.setattr(metrics, '_collected_tests', lambda: 0)
    with pytest.raises(AttributeError):
        metrics.repo_facts()


def test_docs_pages_counts_only_top_level_markdown(metrics, monkeypatch, tmp_path):
    """Line gen_metrics.py:134-135: only *.md directly under docs/ counts, so the
    nested page and the .py file are left out."""
    _tree(tmp_path)
    monkeypatch.setattr(metrics, '_collected_tests', lambda: 0)
    assert metrics.repo_facts()['docs_pages'] == 1


def test_failed_git_gives_no_count_and_dash_date(metrics, monkeypatch, tmp_path):
    """Lines gen_metrics.py:136-138: `_git` returns '' on a non-zero exit, so both
    counts are None (an em-dash, not 0, since 9f804f1a) and last_commit is '—' via _day('')."""
    _tree(tmp_path)
    monkeypatch.setattr(metrics, '_collected_tests', lambda: 0)
    facts = metrics.repo_facts()
    assert (facts['commits'], facts['commits_30d'], facts['last_commit']) == (None, None, '—')


def test_git_values_are_read_into_counts_and_date(metrics, monkeypatch, tmp_path):
    """Lines gen_metrics.py:136-138 on success: the 30-day query is its own call."""
    _tree(tmp_path)
    monkeypatch.setattr(metrics, '_collected_tests', lambda: 0)

    def git(*args):
        if '--since=30 days ago' in args:
            return '7'
        if 'rev-list' in args:
            return '42'
        return '2026-11-01T10:00:00+00:00'
    monkeypatch.setattr(metrics, '_git', git)
    facts = metrics.repo_facts()
    assert (facts['commits'], facts['commits_30d'], facts['last_commit']) == (42, 7, '2026-11-01')
