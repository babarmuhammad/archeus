"""Gap tests for versions.py archeus self-version sources and install detection
(_source_version, _running_from_source, _dist, self_installed).

versions.__file__ points at a fake checkout under tmp_path, so the repo-root
lookup lands there. importlib.metadata.distribution is replaced, so no
site-packages is read.
"""
import importlib.metadata
import os
from types import SimpleNamespace

import pytest

from claude_sessions import versions


@pytest.fixture
def checkout(monkeypatch, tmp_path):
    pkg = tmp_path / 'checkout' / 'claude_sessions'
    pkg.mkdir(parents=True)
    fake_file = pkg / 'versions.py'
    monkeypatch.setattr(versions, '__file__', str(fake_file))
    monkeypatch.setattr(versions, '_SELF_VER', None)
    return SimpleNamespace(root=str(tmp_path / 'checkout'), pkg=str(pkg))


def _pyproject(checkout, text):
    with open(os.path.join(checkout.root, 'pyproject.toml'), 'w', encoding='utf-8') as f:
        f.write(text)


class _Dist:
    def __init__(self, location, version='2.8.1'):
        self.version = version
        self._location = location
        self.asked = []

    def locate_file(self, path):
        self.asked.append(path)
        if isinstance(self._location, BaseException):
            raise self._location
        return self._location


def test_source_version_present_missing_absent(checkout):
    assert versions._source_version() == ''
    _pyproject(checkout, '[project]\nname = "archeus"\nversion = "1.2.3"\n')
    assert versions._source_version() == '1.2.3'
    _pyproject(checkout, '[project]\nname = "archeus"\n')
    assert versions._source_version() == ''


@pytest.mark.parametrize('text, expected', [
    ('version = \'2.0.0\'\n', '2.0.0'),
    ('version="4.0.0"\n', '4.0.0'),
    ('[tool.x]\n  version = "9.9.9"\n', ''),
])
def test_source_version_quotes_and_anchor(checkout, text, expected):
    _pyproject(checkout, text)
    assert versions._source_version() == expected


@pytest.mark.xfail(strict=True, reason=(
    'versions.py:236 regex is not table aware: it returns the first unindented '
    'version line, so a [tool.x] version above [project] wins; _source_version '
    'promises the archeus version (versions.py:227-229)'))
def test_source_version_first_match_probe(checkout):
    _pyproject(checkout, '[tool.x]\nversion = "0.0.1"\n\n[project]\nversion = "2.8.1"\n')
    assert versions._source_version() == '2.8.1'


@pytest.mark.parametrize('marker', ['pyproject.toml', 'setup.py', '.git'])
def test_running_from_source_markers(checkout, marker):
    assert versions._running_from_source() is False
    open(os.path.join(checkout.root, marker), 'w').close()
    assert versions._running_from_source() is True


def test_dist_none_when_running_from_source(monkeypatch, checkout):
    monkeypatch.setattr(versions, '_running_from_source', lambda: True)
    calls = []
    monkeypatch.setattr(importlib.metadata, 'distribution',
                        lambda name: calls.append(name))
    assert versions._dist() is None
    assert calls == []


def test_dist_none_when_not_installed(monkeypatch, checkout):
    monkeypatch.setattr(versions, '_running_from_source', lambda: False)

    def missing(name):
        raise importlib.metadata.PackageNotFoundError(name)
    monkeypatch.setattr(importlib.metadata, 'distribution', missing)
    assert versions._dist() is None


def test_dist_location_must_match(monkeypatch, checkout, tmp_path):
    monkeypatch.setattr(versions, '_running_from_source', lambda: False)
    elsewhere = _Dist(str(tmp_path / 'site' / 'claude_sessions'))
    monkeypatch.setattr(importlib.metadata, 'distribution', lambda name: elsewhere)
    assert versions._dist() is None

    same = _Dist(checkout.pkg)
    monkeypatch.setattr(importlib.metadata, 'distribution', lambda name: same)
    assert versions._dist() is same
    assert same.asked == [versions.__package__]


def test_dist_locate_failure_returns_dist(monkeypatch, checkout):
    monkeypatch.setattr(versions, '_running_from_source', lambda: False)
    d = _Dist(OSError('no files'))
    monkeypatch.setattr(importlib.metadata, 'distribution', lambda name: d)
    assert versions._dist() is d


def test_self_installed_memoised(monkeypatch, checkout):
    monkeypatch.setattr(versions, '_running_from_source', lambda: False)
    seen = []
    d = _Dist(checkout.pkg, version='2.8.1')

    def distribution(name):
        seen.append(name)
        return d
    monkeypatch.setattr(importlib.metadata, 'distribution', distribution)
    assert versions.self_installed() == '2.8.1'
    assert versions.self_installed() == '2.8.1'
    assert seen == [versions.SELF_PKG]


def test_source_version_used_for_uninstalled_checkout(monkeypatch, checkout):
    _pyproject(checkout, '[project]\nversion = "9.9.9"\n')
    monkeypatch.setattr(versions, '_dist', lambda: None)
    assert versions.self_installed() == '9.9.9'
